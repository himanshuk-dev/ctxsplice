"""Connected CLI, with exact-plan approval and private resumable state."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys

from ..adapters.chatgpt import ChatGPTSource
from ..connectors.openwebui import OpenWebUIClient
from ..exports import select_archive
from ..ingestion import read_export
from ..models import BridgeError
from ..pipeline import process
from ..privacy import PrivacyPolicy
from .engine import build_plan, execute_plan
from .manifest import ManifestStore, revision
from .audit import audit_archive


def main(argv=None):
    from ..cli import _config
    parser = argparse.ArgumentParser(description='Review and execute an optional Open WebUI migration')
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--destination', choices=['openwebui'], default='openwebui')
    parser.add_argument('--destination-url', required=True)
    parser.add_argument('--project-map', type=Path)
    parser.add_argument('--privacy-policy', type=Path)
    parser.add_argument('--folder-choices', type=Path, help='Canonical project ID -> existing folder ID or "create"')
    parser.add_argument('--selection', type=Path, help='JSON array of selected canonical conversation IDs')
    parser.add_argument('--project-linked-only', action='store_true')
    parser.add_argument('--manifest', type=Path, required=True, help='Private resumable JSON state; keep this file')
    parser.add_argument('--report', type=Path, help='Write report to a new private file')
    parser.add_argument('--allow-http-testing', action='store_true', help='WARNING: send credential unencrypted to a private/loopback disposable target')
    parser.add_argument('--allow-unmapped', action='store_true', help='Explicitly allow source-linked but unmapped chats to remain unassigned')
    parser.add_argument('--no-create-folders', action='store_true')
    parser.add_argument('--reimport', type=Path, help='JSON array of canonical IDs to explicitly import again')
    parser.add_argument('--confirm-reimport', action='store_true')
    parser.add_argument('--batch-size', type=int, default=1)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='Default: destination reads only')
    mode.add_argument('--execute', action='store_true')
    mode.add_argument('--audit', action='store_true', help='Independent read-only graph/folder/marker audit; does not initialize or update checkpoints')
    parser.add_argument('--approve', help='Exact plan_id from the reviewed dry run; required for execution')
    args = parser.parse_args(argv)
    client = None
    try:
        if args.report and (args.report.exists() or args.report.is_symlink()
                            or not args.report.parent.is_dir() or args.report.resolve() == args.manifest.resolve()):
            raise BridgeError('Report must be a new file with an existing parent, separate from the manifest')
        token = os.environ.get('CTXSPLICE_OPENWEBUI_TOKEN')
        if not token and sys.stdin.isatty():
            token = getpass.getpass('Open WebUI API credential (hidden): ')
        if not token:
            raise BridgeError('Set CTXSPLICE_OPENWEBUI_TOKEN or use the protected interactive prompt')
        client = OpenWebUIClient(args.destination_url, token, allow_http=args.allow_http_testing)
        client.connect()
        raw, sha = read_export(args.input)
        archive, _ = ChatGPTSource().parse(raw, sha)
        archive, _ = process(archive, PrivacyPolicy.from_dict(_config(args.privacy_policy)), _config(args.project_map))
        if args.project_linked_only:
            archive = select_archive(archive, [c.id for c in archive.conversations if c.source_project_id is not None])
        if args.selection:
            archive = select_archive(archive, _config(args.selection))
        store = ManifestStore(args.manifest)
        # Initialize local checkpoint state even in dry-run, never destination state.
        # This keeps plan IDs stable across a separate review/execute invocation.
        if args.audit:
            if not store.path.exists():
                raise BridgeError('Audit requires the existing migration checkpoint')
            manifest = store.load(client.identity, sha)
        else:
            with store.locked():
                manifest = store.load(client.identity, sha)
                if not store.path.exists():
                    store.save(manifest)
        if args.audit:
            result = audit_archive(client, archive, manifest, sha)
            if revision(store.load(client.identity, sha)) != revision(manifest):
                raise BridgeError('Checkpoint changed during audit; rerun the read-only audit')
        else:
            plan = build_plan(client, archive, manifest, sha,
                          folder_choices=_config(args.folder_choices), create_missing=not args.no_create_folders,
                          allow_unmapped=args.allow_unmapped, reimport=_config(args.reimport) if args.reimport else [])
        if args.execute:
            result, _ = execute_plan(client, archive, plan, manifest, store,
                                     approved_plan_id=args.approve, confirm_reimport=args.confirm_reimport,
                                     batch_size=args.batch_size)
        elif not args.audit:
            result = plan
        if args.report:
            fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(result, stream, sort_keys=True, indent=2); stream.write('\n')
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0 if result.get('ready', result.get('status') in {'verified', 'verified_with_transformations', 'completed_with_omissions', 'passed'}) else 2
    except BridgeError as error:
        print(f'error: {error}', file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError):
        print('error: Migration input, state, or report operation failed', file=sys.stderr)
        return 2
    finally:
        if client:
            client.close()
