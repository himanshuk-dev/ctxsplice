"""Single-user loopback UI with optional explicitly approved connected migration."""
import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from io import BytesIO
import json
from pathlib import Path
import secrets
import tempfile
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

from .adapters.chatgpt import ChatGPTSource
from .adapters.markdown import MarkdownDestination
from .adapters.openwebui import OpenWebUICandidate
from .ingestion import MAX_BYTES, MAX_ZIP_BYTES, load_json_bytes, read_export
from .models import BridgeError, stable_json
from .pipeline import process
from .privacy import PrivacyPolicy
from .exports import select_archive, selection_report, render_files
from .migration.studio import MigrationSession, handle_get, handle_post


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=8765, state_dir=None):
        super().__init__(("127.0.0.1", port), StudioHandler)
        self.token = secrets.token_urlsafe(32)
        self.bundle = None
        self.preview_archive = None
        self.preview_report = None
        self.preview_sha = None
        self.migration = MigrationSession(self, state_dir)

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server_port}"

    def server_close(self):
        migration = getattr(self, 'migration', None)
        if migration is not None and not migration.running:
            migration.close()
        self.bundle = None
        self.preview_archive = None
        self.preview_report = None
        super().server_close()


class StudioHandler(BaseHTTPRequestHandler):
    server_version = "CtxSplice"

    def log_message(self, *_):
        pass  # Never log file names, query strings, or conversation data.

    def _send(self, status, body, content_type="application/json"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Chromium sends Origin: null for native POST navigations under
        # no-referrer. Preserve the origin for our same-origin credential form
        # without permitting cross-origin referrers or relaxing Origin checks.
        referrer_policy = "same-origin" if urlsplit(self.path).path == "/" else "no-referrer"
        self.send_header("Referrer-Policy", referrer_policy)
        frame_ancestors = "'self'" if urlsplit(self.path).path == '/api/migration/connect' else "'none'"
        self.send_header("Content-Security-Policy", f"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors {frame_ancestors}; form-action 'self'")
        if content_type == "application/zip":
            self.send_header("Content-Disposition", 'attachment; filename="ctxsplice-export.zip"')
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self, api=False):
        # Host checking also prevents DNS rebinding against the loopback service.
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self._send(403, '{"error":"Use the local address printed by CtxSplice"}')
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin != self.server.origin:
            self._send(403, '{"error":"Cross-origin requests are not allowed"}')
            return False
        if api and self.headers.get("Sec-Fetch-Site") == "cross-site":
            self._send(403, '{"error":"Cross-site requests are not allowed"}')
            return False
        if api and not hmac.compare_digest(self.headers.get("X-CtxSplice-Token", "").encode("utf-8"), self.server.token.encode("utf-8")):
            self._send(403, '{"error":"Session expired; reload this page"}')
            return False
        return True

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self._allowed(api=path.startswith("/api/")):
            return
        if path.startswith("/api/migration/"):
            handle_get(self, path)
            return
        if path == "/api/download":
            if self.server.bundle is None:
                self._send(409, '{"error":"Preview an archive first"}')
            else:
                self._send(200, self.server.bundle, "application/zip")
            return
        resources = {"/": ("index.html", "text/html; charset=utf-8"),
                     "/app.css": ("app.css", "text/css; charset=utf-8"),
                     "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                     "/demo.json": ("demo.json", "application/json")}
        if path not in resources:
            self._send(404, '{"error":"Not found"}')
            return
        name, kind = resources[path]
        body = files("ctxsplice").joinpath("web", name).read_text(encoding="utf-8")
        if path == "/":
            body = body.replace("__SESSION_TOKEN__", self.server.token)
        self._send(200, body, kind)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path.startswith('/api/migration/'):
            # Native credential form uses a body CSRF token rather than exposing
            # the destination credential to frontend JavaScript.
            if self._allowed(api=path != '/api/migration/connect'):
                handle_post(self, path)
            return
        with self.server.migration.lock:
            if self.server.migration.running:
                self._send(409, '{"error":"Migration is running; wait before changing the archive"}')
                return
            self._offline_POST()

    def _offline_POST(self):
        if not self._allowed(api=True):
            return
        path = urlsplit(self.path).path
        if path == "/api/reset":
            self.server.migration.invalidate()
            self.server.preview_sha = None
            self.server.bundle = None
            self.server.preview_archive = None
            self.server.preview_report = None
            self._send(200, '{"ok":true}')
            return
        if path == "/api/export":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Transfer-Encoding") or not 0 < length <= 4 * 1024 * 1024:
                    raise BridgeError("Invalid export selection size")
                self.connection.settimeout(60)
                config = load_json_bytes(self.rfile.read(length))
                if not isinstance(config, dict) or set(config) - {'conversation_ids','candidate','folder_map'}:
                    raise BridgeError("Invalid export selection")
                if not isinstance(config.get('candidate',False),bool):
                    raise BridgeError("Invalid destination selection")
                if self.server.preview_archive is None:
                    raise BridgeError("Preview an archive before selecting an export")
                selected = select_archive(self.server.preview_archive, config.get('conversation_ids'))
                report = selection_report(self.server.preview_archive, selected, self.server.preview_report)
                folders = config.get('folder_map')
                if folders is not None and not config.get('candidate',False):
                    raise BridgeError("Folder mapping requires Open WebUI candidate output")
                rendered = render_files(selected, report, config.get('candidate',False), folders)
                buffer = BytesIO()
                with ZipFile(buffer,'w',compression=ZIP_DEFLATED) as output:
                    for name, body in sorted(rendered.items()):
                        output.writestr(name,body)
                self._send(200,buffer.getvalue(),"application/zip")
            except BridgeError as error:
                self._send(400,stable_json({'error':str(error)}))
            except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
                self._send(400,'{"error":"Could not prepare selected export"}')
            return
        if path != "/api/preview":
            self._send(404, '{"error":"Not found"}')
            return
        self.server.migration.invalidate()
        self.server.preview_sha = None
        self.server.bundle = None
        self.server.preview_archive = None
        self.server.preview_report = None
        try:
            extension = self.headers.get("X-CtxSplice-Format")
            limit = {"json": MAX_BYTES, "zip": MAX_ZIP_BYTES}.get(extension)
            if limit is None:
                raise BridgeError("Choose a JSON or ZIP export")
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get("Transfer-Encoding") or not 0 < length <= limit:
                raise BridgeError("File is empty or exceeds the supported size limit")
            config_raw = unquote(self.headers.get("X-CtxSplice-Config", "{}"))
            if len(config_raw) > 16000:
                raise BridgeError("Configuration exceeds size limit")
            config = load_json_bytes(config_raw.encode())
            if not isinstance(config, dict) or set(config) - {"privacy", "mapping", "candidate"}:
                raise BridgeError("Invalid configuration")
            if not isinstance(config.get("candidate", False), bool):
                raise BridgeError("Invalid destination selection")
            policy = PrivacyPolicy.from_dict(config.get("privacy", {}))
            # The original upload exists only in a private temporary file during parsing.
            self.connection.settimeout(60)
            with tempfile.TemporaryDirectory(prefix="ctxsplice-upload-") as directory:
                upload = Path(directory) / f"export.{extension}"
                with upload.open("wb") as stream:
                    remaining = length
                    while remaining:
                        chunk = self.rfile.read(min(65536, remaining))
                        if not chunk:
                            raise BridgeError("Upload was interrupted")
                        stream.write(chunk)
                        remaining -= len(chunk)
                data, sha = read_export(upload)
            archive, warnings = ChatGPTSource().parse(data, sha)
            archive, report = process(archive, policy, config.get("mapping", {}))
            report.update({"dry_run": True, "compatibility": "provisional-synthetic-only",
                           "warnings": sorted(set(warnings + [
                               "Open WebUI v0.13.4 API connection, named folder creation, and conversation transfer verified with synthetic data. This preview has not been migrated or destination-verified. ChatGPT export compatibility remains provisional.",
                               "Privacy filters are incomplete; review artifacts before sharing",
                               "Source identifiers and provenance are retained"]))})
            rendered = MarkdownDestination().render(archive)
            rendered["canonical.json"] = stable_json(archive.to_dict()) + "\n"
            rendered["report.json"] = stable_json(report) + "\n"
            if config.get("candidate", False):
                rendered.update(OpenWebUICandidate().render(archive))
            buffer = BytesIO()
            with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as output:
                for name, body in sorted(rendered.items()):
                    output.writestr(name, body)
            self.server.bundle = buffer.getvalue()
            self.server.preview_archive = archive
            self.server.preview_report = report
            self.server.preview_sha = sha
            summaries = [{"id": c.id, "title": c.title, "messages": sum(not m.structural for m in c.messages),
                          "branches": len({m.id for m in c.messages} - {m.parent_id for m in c.messages}),
                          "project": c.project_id, "source_project": c.source_project_id}
                         for c in archive.conversations]
            source_ids = sorted({c.source_project_id for c in archive.conversations if c.source_project_id is not None})
            project_names = {p.id: p.name for p in archive.projects}
            source_projects = []
            for index, pid in enumerate(source_ids):
                linked = [c for c in archive.conversations if c.source_project_id == pid]
                targets = {c.project_id for c in linked}
                # A source group may be explicitly split across multiple destinations.
                # Only label it with a mapped name when the whole group agrees.
                name = project_names.get(next(iter(targets))) if len(targets) == 1 else None
                source_projects.append({"id": pid, "label": f"Source project {index + 1:02}",
                                        "name": name, "count": len(linked)})
            self._send(200, stable_json({"report": report, "conversations": summaries,
                                       "source_projects": source_projects,
                                       "projects": [{"id": p.id, "name": p.name} for p in archive.projects],
                                       "files": len(rendered), "download_bytes": len(self.server.bundle)}))
        except BridgeError as error:
            self._send(400, stable_json({"error": str(error)}))
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            self._send(400, '{"error":"Could not process this export. Check the file and configuration."}')


def main(argv=None):
    parser = argparse.ArgumentParser(description="Launch the local CtxSplice studio")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument('--migration-state-dir', type=Path, help='Private checkpoint directory for optional connected migrations')
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535")
    try:
        with StudioServer(args.port, args.migration_state_dir) as server:
            print(f"CtxSplice studio: {server.origin}", flush=True)
            print("Local only. Press Ctrl+C to stop and discard the session.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except OSError:
        print("Could not start studio. Try a different --port.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
