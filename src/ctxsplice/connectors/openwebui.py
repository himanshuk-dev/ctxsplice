"""Version-scoped Open WebUI HTTP client. No secrets in repr, errors, or artifacts."""
from http.client import HTTPException
import ipaddress
import json
import math
import ssl
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from ..models import BridgeError, digest

MAX_RESPONSE = 64 * 1024 * 1024
SUPPORTED_VERSIONS = {'0.13.4'}


class ConnectorError(BridgeError):
    def __init__(self, code, message, status=None):
        super().__init__(message)
        self.code = code
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None  # Never forward an Authorization header to a redirect target.


def normalize_url(value, allow_http=False):
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except (TypeError, ValueError):
        raise ConnectorError('url', 'Invalid destination URL') from None
    if (parsed.scheme not in {'https', 'http'} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or any(ord(c) < 33 for c in value)):
        raise ConnectorError('url', 'Use an HTTP(S) destination URL without credentials, query, or fragment')
    if parsed.scheme == 'http':
        if not allow_http:
            raise ConnectorError('tls', 'HTTPS is required; HTTP testing sends credentials unencrypted and requires explicit opt-in')
        # HTTP is only an explicit local/disposable testing exception.
        try:
            addresses = socket.getaddrinfo(parsed.hostname, port or 80, type=socket.SOCK_STREAM)
            if not addresses or any(
                    not (ipaddress.ip_address(a[4][0]).is_private or ipaddress.ip_address(a[4][0]).is_loopback)
                    or ipaddress.ip_address(a[4][0]).is_link_local
                    or ipaddress.ip_address(a[4][0]).is_multicast
                    or ipaddress.ip_address(a[4][0]).is_unspecified for a in addresses):
                raise ValueError()
        except (OSError, ValueError):
            raise ConnectorError('tls', 'HTTP testing is limited to resolvable private or loopback destinations') from None
    host = parsed.hostname.lower()
    if ':' in host:
        host = '[' + host + ']'
    default = 443 if parsed.scheme == 'https' else 80
    netloc = host + (f':{port}' if port and port != default else '')
    path = parsed.path.rstrip('/')
    if '%' in path or any(part in {'.', '..'} for part in path.split('/')):
        raise ConnectorError('url', 'Destination URL path must be a plain base path')
    return urlunsplit((parsed.scheme, netloc, path, '', ''))


class OpenWebUIClient:
    """Bearer API key preferred. Disabled keys/endpoint restrictions yield 403.

    GET alone is retried (bounded); POST is sent once. urllib's TLS verification
    remains enabled. Proxies and redirects are disabled to keep target identity
    explicit. Tokens stay in this short-lived client object only.
    """
    def __init__(self, base_url, token, *, allow_http=False, timeout=15, retries=2):
        self.base_url = normalize_url(base_url, allow_http)
        if not isinstance(token, str) or not token or any(ord(c) < 33 or ord(c) > 126 for c in token):
            raise ConnectorError('authentication', 'Supply a non-empty API credential without whitespace')
        if not 0 < timeout <= 120 or not 0 <= retries <= 3:
            raise ConnectorError('configuration', 'Invalid timeout or retry bound')
        self._token = token
        self.timeout, self.retries = timeout, retries
        self._opener = build_opener(ProxyHandler({}), NoRedirect())
        self.user_id = self.version = self.identity = None

    def __repr__(self):
        return '<OpenWebUIClient credential=hidden>'

    def close(self):
        self._token = ''

    def request(self, method, path, payload=None, *, ndjson=False):
        raw = None if payload is None else json.dumps(payload, allow_nan=False).encode()
        for attempt in range(1 + (self.retries if method == 'GET' else 0)):
            request = Request(self.base_url + path, data=raw, method=method,
                              headers={'Authorization': 'Bearer ' + self._token,
                                       'Accept': 'application/json', 'Content-Type': 'application/json'})
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    body = response.read(MAX_RESPONSE + 1)
                if len(body) > MAX_RESPONSE:
                    raise ConnectorError('response', 'Destination response exceeds the safety limit')
                try:
                    if ndjson:
                        # The v0.13.4 /chats/all endpoint streams NDJSON.
                        text = body.decode('utf-8')
                        if text.lstrip().startswith('['):
                            return json.loads(text)
                        return [json.loads(line) for line in text.split('\n') if line.strip()]
                    return json.loads(body)
                except (ValueError, UnicodeError, RecursionError):
                    raise ConnectorError('response', 'Destination returned invalid JSON') from None
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get('Retry-After', '0')
                error.close()
                if method == 'GET' and status in {429, 502, 503, 504} and attempt < self.retries:
                    try:
                        delay = float(retry_after)
                        delay = min(max(delay, 0.1), 2) if math.isfinite(delay) else 0.1
                    except ValueError:
                        delay = 0.1
                    time.sleep(delay)
                    continue
                code = {401: 'authentication', 403: 'permission', 429: 'rate_limit'}.get(status, 'http')
                message = {401: 'Destination authentication failed',
                           403: 'Destination denied access; check user permissions, API keys, and allowed endpoints',
                           429: 'Destination rate limit reached; writes are not retried'}.get(status, 'Destination request failed')
                raise ConnectorError(code, message + f' (HTTP {status})', status) from None
            except URLError as error:
                if isinstance(error.reason, ssl.SSLCertVerificationError):
                    raise ConnectorError('tls', 'Destination TLS certificate could not be verified; configure a trusted certificate') from None
                if attempt < self.retries and method == 'GET':
                    time.sleep(0.1)
                    continue
                raise ConnectorError('network', 'Destination connection failed or timed out; a write may have succeeded') from None
            except (TimeoutError, OSError, HTTPException):
                if method == 'GET' and attempt < self.retries:
                    time.sleep(0.1)
                    continue
                raise ConnectorError('network', 'Destination connection failed or timed out; a write may have succeeded') from None

    @staticmethod
    def _record(value, required):
        if not isinstance(value, dict) or any(not isinstance(value.get(k), str) or not value[k] for k in required):
            raise ConnectorError('response', 'Destination response does not match the v0.13.4 contract')
        return value

    def connect(self):
        info = self.request('GET', '/api/version')
        version = info.get('version') if isinstance(info, dict) else None
        if version not in SUPPORTED_VERSIONS:
            raise ConnectorError('version', 'Connected migration currently supports Open WebUI 0.13.4 only')
        # /auths/ is human-session-only in 0.13.4 (get_human_user).
        # The authenticated self-status read accepts API keys via get_verified_user.
        user = self._record(self.request('GET', '/api/v1/users/user/status'), ['id'])
        self.version, self.user_id = version, user['id']
        self.identity = digest({'url': self.base_url, 'user': self.user_id})
        return {'version': version, 'identity': self.identity}

    def folders(self):
        values = self.request('GET', '/api/v1/folders/')
        if not isinstance(values, list):
            raise ConnectorError('response', 'Expected a destination folder list')
        result = [self._record(v, ['id', 'name']) for v in values]
        if len({v['id'] for v in result}) != len(result):
            raise ConnectorError('response', 'Destination returned duplicate folder IDs')
        return result

    def folder(self, folder_id):
        return self._record(self.request('GET', '/api/v1/folders/' + quote(folder_id, safe='')), ['id', 'name'])

    def create_folder(self, name):
        return self._record(self.request('POST', '/api/v1/folders/', {'name': name}), ['id', 'name'])

    def import_chats(self, chats):
        records = self.request('POST', '/api/v1/chats/import', {'chats': chats})
        if not isinstance(records, list):
            raise ConnectorError('response', 'Expected destination chat import results')
        return [self._record(c, ['id', 'user_id']) for c in records]

    def chat(self, chat_id):
        return self._record(self.request('GET', '/api/v1/chats/' + quote(chat_id, safe='')), ['id', 'user_id'])

    def iter_chat_export(self):
        # Do not retry after yielding records: partial retries could double counts.
        from .ndjson import iter_records
        self.last_export_stats = {}
        request = Request(self.base_url + '/api/v1/chats/all', method='GET',
                          headers={'Authorization': 'Bearer ' + self._token, 'Accept': 'application/x-ndjson'})
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                yield from iter_records(response, self.last_export_stats)
        except HTTPError as error:
            status = error.code
            error.close()
            raise ConnectorError('permission' if status in {401, 403} else 'http',
                                 'Destination export request denied or failed', status) from None
        except (URLError, TimeoutError, OSError, HTTPException):
            raise ConnectorError('network', 'Destination export interrupted; audit is incomplete') from None

    def find_marker(self, marker):
        matches = []
        for record in self.iter_chat_export():
            tracking = record.get('meta')
            tracking = tracking.get('ctxsplice_migration') if isinstance(tracking, dict) else None
            if (isinstance(tracking, dict) and tracking.get('marker') == marker
                    and record.get('user_id') == self.user_id):
                matches.append(record)
                if len(matches) == 2:
                    break  # Already ambiguous; never retain an unbounded match list.
        return matches
