"""Optional backend-owned connected workflow for the existing loopback studio."""
from copy import deepcopy
import hmac
import os
from pathlib import Path
from threading import RLock, Thread
from urllib.parse import parse_qs

from ..connectors.openwebui import OpenWebUIClient
from ..exports import select_archive
from ..ingestion import load_json_bytes
from ..models import BridgeError, stable_json
from .engine import build_plan, execute_plan
from .manifest import ManifestStore


class MigrationSession:
    def __init__(self, server, state_dir=None):
        self.server = server
        self.state_dir = Path(state_dir) if state_dir else Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'ctxsplice/migrations'
        self.lock = RLock()
        self.client = self.store = self.manifest = self.plan = self.archive = None
        self.running = False
        self.events = []
        self.totals = {}
        self.report = None
        self.connection_error = None

    def invalidate(self):
        self.plan = self.archive = None

    def close(self):
        if self.client:
            self.client.close()
        self.client = None
        self.invalidate()

    def status(self):
        with self.lock:
            return {'connected': self.client is not None, 'running': self.running,
                    'version': self.client.version if self.client else None,
                    'identity': self.client.identity if self.client else None,
                    'error': self.connection_error, 'events': deepcopy(self.events), 'totals': dict(self.totals), 'report': self.report}

    def event(self, value):
        with self.lock:
            stage = value['stage']
            self.totals[stage] = self.totals.get(stage, 0) + value.get('count', 1)
            self.events.append(value)
            self.events = self.events[-200:]

    def run(self, plan_id, reimport, batch_size):
        try:
            report, state = execute_plan(self.client, self.archive, self.plan, self.manifest,
                                         self.store, approved_plan_id=plan_id, confirm_reimport=reimport,
                                         batch_size=batch_size, progress=self.event)
            with self.lock:
                self.report, self.manifest = report, state
        except BridgeError as error:
            with self.lock:
                self.report = {'status': 'needs_review', 'error': str(error)}
        except Exception:
            # Never serialize arbitrary exception strings from transports/config.
            with self.lock:
                self.report = {'status': 'needs_review', 'error': 'Migration interrupted; preserve state and generate a new plan'}
        finally:
            with self.lock:
                self.running = False
                self.invalidate()


def _read(handler, limit=4 * 1024 * 1024):
    try:
        length = int(handler.headers.get('Content-Length', '0'))
    except ValueError:
        raise BridgeError('Invalid request size') from None
    if handler.headers.get('Transfer-Encoding') or not 0 < length <= limit:
        raise BridgeError('Invalid request size')
    handler.connection.settimeout(60)
    raw = handler.rfile.read(length)
    if len(raw) != length:
        raise BridgeError('Request interrupted')
    return raw


def handle_get(handler, path):
    session = handler.server.migration
    if path == '/api/migration/status':
        handler._send(200, stable_json(session.status()))
    elif path == '/api/migration/report':
        handler._send(200, stable_json(session.report or {'status': 'not_started'}))
    elif path == '/api/migration/manifest':
        with session.lock:
            if session.running:
                handler._send(409, '{"error":"Wait for migration to stop before backing up its state"}')
            else:
                handler._send(200, stable_json(session.manifest or {}))
    else:
        handler._send(404, '{"error":"Not found"}')


def handle_post(handler, path):
    session = handler.server.migration
    try:
        with session.lock:
            if session.running:
                raise BridgeError('Migration is running; wait for its report before changing the session')
            if path == '/api/migration/connect':
                # Native form submission keeps the credential out of JS variables,
                # API responses, URLs, browser storage, manifests and reports.
                values = parse_qs(_read(handler, 32768).decode('utf-8'), max_num_fields=8)
                if not hmac.compare_digest(values.get('_csrf', [''])[0].encode(), handler.server.token.encode()):
                    raise BridgeError('Session expired; reload this page')
                if set(values) - {'_csrf', 'url', 'credential', 'allow_http'}:
                    raise BridgeError('Invalid connection fields')
                session.close()
                token = values.get('credential', [''])[0] or os.environ.get('CTXSPLICE_OPENWEBUI_TOKEN', '')
                client = OpenWebUIClient(values.get('url', [''])[0], token,
                                        allow_http=values.get('allow_http', [''])[0] == 'yes')
                try:
                    client.connect()
                    client.folders()  # Verify folder discovery permission, not write permission.
                    store = ManifestStore(session.state_dir / (client.identity + '.json'))
                    state = store.load(client.identity, handler.server.preview_sha or 'no-preview')
                except Exception:
                    client.close()
                    raise
                session.client, session.store, session.manifest = client, store, state
                session.connection_error = None
                handler._send(200, 'Connected. Return to the migration panel.', 'text/plain')
                return
            config = load_json_bytes(_read(handler))
            if not isinstance(config, dict):
                raise BridgeError('Expected a migration request object')
            if path == '/api/migration/disconnect':
                session.close()
                handler._send(200, '{"ok":true}')
                return
            if not session.client:
                raise BridgeError('Connect a destination first')
            if path == '/api/migration/plan':
                session.invalidate()
                if set(config) - {'conversation_ids', 'folder_choices', 'create_missing', 'allow_unmapped', 'reimport'}:
                    raise BridgeError('Invalid migration plan fields')
                for key in ['create_missing', 'allow_unmapped']:
                    if key in config and not isinstance(config[key], bool):
                        raise BridgeError('Invalid migration option')
                if handler.server.preview_archive is None:
                    raise BridgeError('Preview and select conversations first')
                selected = select_archive(handler.server.preview_archive, config.get('conversation_ids'))
                session.manifest = session.store.load(session.client.identity, handler.server.preview_sha)
                session.plan = build_plan(session.client, selected, session.manifest, handler.server.preview_sha,
                    folder_choices=config.get('folder_choices'), create_missing=config.get('create_missing', True),
                    allow_unmapped=config.get('allow_unmapped', False), reimport=config.get('reimport'))
                session.archive = selected
                handler._send(200, stable_json({'plan': session.plan,
                    'available_folders': [{'id': f['id'], 'name': f['name']} for f in session.client.folders()]}))
            elif path == '/api/migration/execute':
                if set(config) - {'plan_id', 'confirm_reimport', 'batch_size'}:
                    raise BridgeError('Invalid migration approval')
                if not session.plan or config.get('plan_id') != session.plan['plan_id'] or not session.plan['ready']:
                    raise BridgeError('Review a ready migration plan before approving execution')
                batch_size = config.get('batch_size', 1)
                if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 20:
                    raise BridgeError('Batch size must be between 1 and 20')
                if not isinstance(config.get('confirm_reimport', False), bool):
                    raise BridgeError('Invalid reimport confirmation')
                if session.plan['counts']['reimports'] and not config.get('confirm_reimport'):
                    raise BridgeError('Reimport requires separate confirmation')
                session.events, session.report, session.totals = [], None, {}
                session.running = True
                Thread(target=session.run, args=(config['plan_id'], config.get('confirm_reimport', False),
                       config.get('batch_size', 1)), daemon=True).start()
                handler._send(202, '{"started":true}')
            else:
                handler._send(404, '{"error":"Not found"}')
    except BridgeError as error:
        if path == '/api/migration/connect':
            session.connection_error = str(error)
        handler._send(400, stable_json({'error': str(error)}))
    except (OSError, ValueError, TypeError, KeyError):
        if path == '/api/migration/connect':
            session.connection_error = 'Connection failed; check destination configuration'
        handler._send(400, '{"error":"Migration request failed; check configuration and preserve state"}')
