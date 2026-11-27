"""Local CLI: dry run is default; writing requires --write and a new directory."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from .adapters.chatgpt import ChatGPTSource
from .adapters.openwebui import OpenWebUICandidate
from .ingestion import load_json_bytes, read_export, MAX_BYTES
from .models import BridgeError
from .pipeline import process
from .privacy import PrivacyPolicy
from .exports import select_archive, render_files


def _config(path):
    if path is None:
        return {}
    with path.open("rb") as stream:
        return load_json_bytes(stream.read(MAX_BYTES + 1))


def _write(output, files):
    if output.exists() or output.is_symlink():
        raise BridgeError("Output must be a new directory")
    if not output.parent.is_dir():
        raise BridgeError("Output parent must exist")
    staging = Path(tempfile.mkdtemp(prefix=".ctxsplice-", dir=output.parent))
    try:
        for name, text in files.items():
            path = staging / name
            parent = staging
            for part in Path(name).parent.parts:
                parent = parent / part
                parent.mkdir(exist_ok=True, mode=0o700)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(text)
        # Reserve destination to prevent overwriting an existing directory.
        output.mkdir(mode=0o700)
        try:
            for path in staging.iterdir():
                path.rename(output / path.name)
        except BaseException:
            shutil.rmtree(output)
            raise
    finally:
        shutil.rmtree(staging)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == 'migrate':
        from .migration.cli import main as migrate_main
        return migrate_main(argv[1:])
    parser = argparse.ArgumentParser(description="Offline CtxSplice (provisional formats)",
                                     epilog="Connected migration: ctxsplice migrate --help")
    parser.add_argument("input", type=Path)
    parser.add_argument("--project-map", type=Path)
    parser.add_argument("--privacy-policy", type=Path)
    parser.add_argument("--destination", choices=["markdown", "openwebui-candidate"], default="markdown")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--dry-run", action="store_true", help="Default; writes nothing")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--project-linked-only", action="store_true", help="Export only conversations with an exported source project link")
    parser.add_argument("--openwebui-folder-map", type=Path, help="JSON mapping of project IDs to existing Open WebUI folder IDs")
    args = parser.parse_args(argv)
    try:
        if args.write and args.output is None:
            raise BridgeError("--write requires --output")
        data, sha = read_export(args.input)
        archive, warnings = ChatGPTSource().parse(data, sha)
        policy = PrivacyPolicy.from_dict(_config(args.privacy_policy))
        archive, report = process(archive, policy, _config(args.project_map))
        if args.project_linked_only:
            ids = [c.id for c in archive.conversations if c.source_project_id is not None]
            selected = select_archive(archive, ids)
            report['not_selected'] = len(archive.conversations) - len(selected.conversations)
            archive = selected
            report['output_conversations'] = len(archive.conversations)
            report['unmapped'] = sum(c.project_id is None for c in archive.conversations)
            report['project_linked_conversations'] = len(archive.conversations)
            report['without_exported_project_link'] = 0
            report['processing_counts_scope'] = 'Redaction, exclusion and deduplication counts cover input before selection'
        folders = _config(args.openwebui_folder_map) if args.openwebui_folder_map else None
        if folders is not None and args.destination != 'openwebui-candidate':
            raise BridgeError("--openwebui-folder-map requires --destination openwebui-candidate")
        if folders is not None:
            OpenWebUICandidate(folders)
        report.update({"dry_run": not args.write, "compatibility": "provisional-synthetic-only",
                       "warnings": sorted(set(warnings + [
                           "Open WebUI v0.13.4 API connection, named folder creation, and conversation transfer verified with synthetic data. This preview has not been migrated or destination-verified. ChatGPT export compatibility remains provisional.",
                           "Privacy filters are incomplete; review all artifacts before sharing",
                           "Opaque IDs and provenance are retained and may be sensitive"]))})
        if args.write:
            files = render_files(archive, report, args.destination == "openwebui-candidate", folders)
            _write(args.output, files)
        print(json.dumps(report, sort_keys=True, indent=2))
        return 0
    except BridgeError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except (OSError, TypeError, KeyError, OverflowError, RecursionError, ValueError):
        print("error: Input, configuration or output operation failed", file=sys.stderr)
        return 2
