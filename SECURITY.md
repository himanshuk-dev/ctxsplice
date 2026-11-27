# Security

This pre-alpha tool processes untrusted exports locally. Do not upload private
exports to issues or public services. Offline mode requires no network access or platform credentials. Connected mode
is a separate explicit workflow described below. Use a private working directory and keep original exports protected.

Limits reduce archive and parsing risks but do not make arbitrary files harmless.
JSON nesting, total memory overhead, trusted regex configuration and filesystem
races are residual considerations. Avoid shared output parents and use OS resource
limits for adversarial workloads. There is no attachment extraction or execution.
Text privacy filtering cannot establish anonymization or remove every secret.

No public security contact is configured yet. Before publishing, maintainers must
configure a private disclosure channel. Do not file an issue containing exploit
payloads with private data, credentials or personal information.

## Local studio

`ctxsplice-ui` binds exclusively to IPv4 loopback (`127.0.0.1`). It validates the
Host and Origin headers and requires a random per-launch token for API access.
Static assets are bundled locally; a content security policy blocks external
scripts and connections; only the native credential-form result may be framed
by the same local origin. Request logs are disabled. Treat this as a
single-user local tool, not a hosted or multi-user service. Do not reverse-proxy
or expose it to other devices. Other processes under your OS account are trusted.

Uploads temporarily occupy a private temporary directory during parsing. Output
ZIPs, the processed canonical archive, and summaries are held in process memory; removing the file, making a
new preview, or stopping the server discards the previous prepared ZIP. Browser
memory and downloaded files follow normal browser/OS behavior. API uploads enforce
the same JSON and ZIP limits as the CLI. Large archives can still consume substantial
memory; custom regex rules are trusted local configuration.

Selected downloads use the cached processed archive. The export endpoint checks
that every requested conversation belongs to the active preview and rejects empty,
unknown, or duplicate selections. Files and project metadata are pruned to that
selection. The nested preview report contains only aggregate full-preview counts
and fixed warnings, not unselected conversation text. This does not establish
anonymization. Offline folder mappings grant no target access; connected mode
requires a separate authenticated backend connection and approved plan.

## Optional connected migration

Offline use still requires no network or credentials. Connected migration makes
only explicitly requested destination connections; reads precede a reviewed plan,
and an exact plan approval is required before any POST mutation. The studio stays
on loopback. Credential forms submit directly to the Python backend with a CSRF
token; frontend JS does not read the password value or put it in web storage.
Credentials remain in memory until disconnect/exit and are never included in
canonical models, manifests, reports, or logs. Memory zeroing is not guaranteed by
Python/browser runtimes. Local processes, extensions, and the OS account are trusted.

HTTPS verification is enabled, proxy discovery is disabled, and HTTP redirects do
not forward credentials. HTTP is an explicit unencrypted private/loopback test
exception, not the default. Requests and response bodies are bounded. Only GETs
have bounded retries. POSTs are never automatically retried, even on 429 or timeout.
Raw target error bodies and transport exception text are not exposed in reports.

Private checkpoints use atomic replacement, pre-request flushes, and exclusive
executor locks. Back them up: losing a manifest removes the cross-run tracking
boundary. Identifiers and hashes remain sensitive metadata even without text.
Do not resume from an untrusted or publicly writable manifest directory. Mode 0600
protects POSIX files; Windows users must also protect the parent directory's ACLs.
A crash or disk failure can leave pending outcomes or a stale lock. Confirm no
executor is active before clearing a local lock and reconcile uncertain server
state rather than discarding tracking records or blindly retrying imports.

The backend verifies importing account ownership, folder IDs, supported messages,
timestamps, and branch links through authenticated reads. This is not globally
exactly-once delivery or a rollback service. No existing destination folders/chats
are deleted or renamed. Separate executors with separate state files are not
coordinated. Reconciliation may read account chats through a bounded NDJSON export;
those unrelated message bodies are not persisted or logged.

The native credential-form result is the only same-origin embeddable response;
other pages retain frame-ancestors none. Forms and network resources are restricted
to the local origin. The backend, not frontend JS, makes destination requests.
See [connected-migration.md](docs/connected-migration.md) for operational limits.
