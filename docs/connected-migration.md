# Connected migration to Open WebUI

Connected migration is optional. Offline JSON/Markdown exports require no network
or destination credentials and keep their original CLI and studio controls.
The first connected API profile targets **Open WebUI 0.13.4 only**; other versions
are rejected pending a source-contract review and regression tests.

## What it does

Preview an export, load your explicit project-name map, select conversations,
connect, review a plan, and approve its destination changes. CtxSplice discovers
folders, creates approved missing folders, captures their real IDs, imports the
selected user/assistant graphs, reads back the imported records, and saves private
resumable state. It never restores project instructions, attachments, knowledge
bases, or memory settings. Full accepted canonical graphs remain available in the
unchanged offline JSON/Markdown outputs; connected mode sends only supported text.

The existing candidate envelope is reused. No speculative native database-row
fields are added. The executor adds a `meta.ctxsplice_migration` marker to support
reconciliation; this marker contains hashes, not credentials or message text.

## Authentication and connection

Use a credential from the destination **Open WebUI account**, not an OpenAI model
provider key. Find API keys under **Settings → Account → API Keys**. An administrator
may need to enable API Keys and the account's API-key permission. Endpoint
restrictions must allow the routes listed below. Do not enable access on production
just to run tests. See [Open WebUI's API-key guide](https://docs.openwebui.com/features/authentication-access/api-keys/).

The client sends `Authorization: Bearer ...`. API keys are preferred; an existing
supported bearer session token can also authenticate, subject to its expiration
and server permissions. CtxSplice never creates or changes credentials or account
permissions. A successful read test does not guarantee create/import permission;
those permissions can still fail at execution and are reported. The API-key-safe
identity read uses `/api/v1/users/user/status`, which requires the destination
user-status feature to be enabled. If that feature is disabled, connection must
stop for review; CtxSplice does not enable it or change server permissions.

HTTPS with certificate validation is the default. Redirects and environment proxies
are disabled to prevent accidental credential forwarding or destination changes.
HTTP requires the explicit **Allow HTTP testing** checkbox / `--allow-http-testing`
and a private/loopback destination. It sends the key and chats unencrypted; use it
only for disposable testing on a network you trust. Public HTTP, link-local metadata
addresses, credentials in URLs, queries, and fragments are rejected. The local
studio remains bound to `127.0.0.1`.

Credentials live in the backend client object and are cleared on disconnect. They
are not written to manifests, reports, logs, or browser storage. The UI password
form submits natively to Python with a CSRF token; JavaScript does not retrieve the
password value. The credential input is cleared after submission. Browser extensions,
password managers, browser internals, and other processes under your local OS
account remain part of the trusted environment. Python cannot promise physical
zeroing of immutable secret strings in RAM.

## Studio workflow

1. Launch `ctxsplice-ui` and preview a ZIP/JSON export as before.
2. Load a project map with verified display names; select exactly the chats to send.
3. In **Optional · Connected migration**, enter the Open WebUI URL and credential,
   then click **Test connection**. Alternatively, start the backend with
   `CTXSPLICE_OPENWEBUI_TOKEN` supplied through your own protected environment.
4. Choose whether to create missing folders. Source-linked chats without a mapped
   name are conflicts unless you explicitly allow them to remain unassigned.
   Chats with no source association and no explicit mapping stay unassigned.
5. Click **Preview migration plan**. This performs destination reads only. Review
   counts, project/folder rows, proposed creations, reuse, omissions, and conflicts.
6. Resolve ambiguous folders by choosing actual destination IDs and preview again.
   If you need different project names, edit the source project map and preview
   the archive again. CtxSplice does not rename existing destination folders.
7. Check **I reviewed the plan...**, then **Create folders & migrate selection**.
   Reimports additionally require a separate explicit confirmation.
8. Watch folder creation, folder mapping, import attempts, and verification checks.
   Download the report and back up resumable state when the operation stops.

Changing selections or settings invalidates the visible approval. The server also
requires the exact reviewed plan ID and unchanged canonical data/checkpoint state.
While an execution is running, it rejects preview/reset/reconnect changes. The
backend worker allows progress polling without blocking the local server.

Studio checkpoints default to `$XDG_STATE_HOME/ctxsplice/migrations`, or
`~/.local/state/ctxsplice/migrations` when XDG_STATE_HOME is absent. Override with:

```sh
ctxsplice-ui --migration-state-dir /path/to/private/migration-state
```

Each destination URL/account identity has a separate hashed filename. Reconnect
and preview the same selection to resume. These files are created during connected
execution, not offline preview. No CtxSplice database or cloud account is required.
Manifest/report downloads contain opaque source/destination IDs and hashes; protect
them even though they do not contain conversation text or authentication secrets.

## Project and folder resolution

The four identities are distinct:

| Identity | Example | Meaning |
| --- | --- | --- |
| Source project ID | `source-garden` | Observed source association |
| Canonical project ID | `garden` | Your explicit mapping key |
| Verified display name | `Example Garden` | Name supplied by your project map |
| Destination folder ID | `actual-target-folder-id` | Returned by Open WebUI |

An explicit existing-folder choice or trusted recorded mapping takes precedence.
Otherwise a single same-name folder is proposed for reuse; approving the plan
explicitly authorizes that reuse. Several same-name destination folders are a
conflict. Several canonical projects sharing a display name also require explicit
choices or distinct names; they are never automatically merged just by name.
An explicit choice can intentionally use a differently named writable folder; the
plan shows that actual destination ID/name, without renaming it.

Missing folders with verified names are proposed for creation when enabled. The
executor checks discovery again immediately before creating to catch races. If a
folder creation's response is lost, no chat imports start, and its state becomes
unknown. Discover it, choose the correct folder explicitly, preview, and approve
again. CtxSplice does not blindly create a second folder or assume a new same-name
folder belongs to this migration.

## CLI

The original offline command remains available:

```sh
ctxsplice /path/to/export.zip --dry-run
```

The connected command prompts for the credential without echoing if run in an
interactive terminal. For automation, inject `CTXSPLICE_OPENWEBUI_TOKEN` through a
protected environment; never put it in the URL or command-line arguments.

Preview (destination reads only; initializes a local private manifest):

```sh
ctxsplice migrate \
  --input /path/to/export.zip \
  --destination openwebui \
  --destination-url https://openwebui.example \
  --project-map /path/to/project-map.json \
  --manifest /path/to/private/migration.json \
  --dry-run
```

Review the JSON plan and copy its actual `plan_id`. Execute the same request with:

```sh
ctxsplice migrate \
  --input /path/to/export.zip \
  --destination-url https://openwebui.example \
  --project-map /path/to/project-map.json \
  --manifest /path/to/private/migration.json \
  --execute --approve PLAN_ID_FROM_REVIEW \
  --report /path/to/private/new-report.json
```

A changed plan or state requires a new dry run and approval. Reports must be new
files; existing reports are not overwritten. The manifest is updated atomically.
Exit code 0 means a ready plan or verified execution (possibly explicitly reported
unsupported-role omissions); 2 means a conflict, handled failure, or needs-review
execution. Always inspect the structured status and omissions, not the exit code
alone. HTTP 200 alone never establishes verified migration success.

Additional controls:

- `--selection ids.json`: JSON array of selected canonical conversation IDs.
- `--project-linked-only`: restrict to chats with observed source project links.
- `--privacy-policy policy.json`: reuse existing exclusion/redaction rules.
- `--folder-choices choices.json`: canonical project IDs → actual folder IDs, or
  `"create"` for a reviewed missing folder. Only selected project keys are accepted.
- `--no-create-folders`: make missing folders conflicts.
- `--allow-unmapped`: explicitly leave source-linked unmapped chats unassigned.
- `--batch-size N`: controlled batches, 1–20, default 1 to isolate failures.
- `--reimport ids.json --confirm-reimport`: explicit reimport of tracked canonical
  IDs, still requiring a reviewed plan and `--approve`. May create duplicates.

Do not confuse offline `--openwebui-folder-map` with connected `--folder-choices`:
the former only prepares files; the latter selects existing destinations while the
connected executor can also create missing folders and capture their actual IDs.

## Verification, duplicate prevention, and recovery

The private manifest records schema version, source platform/export fingerprints,
destination URL/account identity hash, canonical project-to-folder IDs, canonical
conversation IDs, processed graph/payload fingerprints, migration markers, attempts,
destination chat IDs, status, errors as fixed codes, and timestamps. It contains no
message bodies or credentials. POSIX files are mode 0600 and state directories are
created with mode 0700; Windows relies additionally on the user's directory ACLs.
State uses atomic replacement and flushes before any non-idempotent request.
An exclusive sidecar lock prevents two executors sharing one state file.

Every imported chat is retrieved with authenticated GET and checked for owner,
folder ID, title, exact supported message IDs/text/roles/timestamps, parent/children
links, current node, and canonical project metadata. Expected folders are also read
back with write-access verification. Browser sidebar refresh state is not used as
the authority; refresh Open WebUI if its sidebar has not updated yet.

On rerun, recorded destination IDs are read and checked before being skipped.
Changed text/privacy policy, moved/deleted chats, or inaccessible folders become
conflicts. Prior successful results stay recorded. No existing data is deleted.
For an uncertain import without a returned ID, CtxSplice reads the account's NDJSON
chat export and looks for its saved marker. One verified match is recovered without
another POST. Zero or multiple matches remain conflicts. If this reconciliation
endpoint is denied or exceeds the 64 MiB response budget, use manual destination
review rather than blind reimport. It may read other chats in that account for
reconciliation but never persists or logs their text.

To resume: keep the **same manifest**, same destination/account, and reconstruct the
processed selection; preview again. Review conflicts before executing a new plan.
If a hard crash leaves `.lock`, ensure no executor is still active before removing
that local lock. The durable pending marker is the recovery record. Do not discard
state to bypass a conflict. Stop/interruption or local disk failure may leave an
uncertain request outcome; the persisted pre-request state prevents blind retries.

Duplicate prevention is scoped to a trusted preserved manifest plus matching
server records/markers. No global exactly-once guarantee exists: Open WebUI offers
no idempotency key here. A lost/deleted manifest, copied/edited marker metadata,
external imports, account/database replacement at the same URL, or concurrent
executors using different state files can create duplicates or need review. A
source chat that changes gets a new canonical identity and may be a new import.
Only a separately approved explicit reimport can bypass an uncertain tracked row.
Older destination IDs remain in attempt history; no automatic rollback is attempted.

## API profile and testing

Version-pinned contracts are documented in [compatibility.md](compatibility.md).
The standard-library client implements:

| Method | Route | Use |
| --- | --- | --- |
| GET | `/api/version` | Exact supported version detection |
| GET | `/api/v1/users/user/status` | Authenticated importing-account identity |
| GET | `/api/v1/folders/` | Folder discovery |
| POST | `/api/v1/folders/` | Create `{ "name": "..." }` after approval |
| GET | `/api/v1/folders/{id}` | Folder identity/name/write-access verification |
| POST | `/api/v1/chats/import` | `{ "chats": [native envelopes] }` |
| GET | `/api/v1/chats/{id}` | Imported-record verification |
| GET | `/api/v1/chats/all` | Bounded NDJSON marker reconciliation |

Only safe GET requests have bounded retries (up to two by default), including
rate-limit handling. POST requests are never automatically retried. Redirects are
errors. TLS validation stays enabled. Authentication/permission errors are fixed,
content-free diagnostics; raw server error bodies are not logged or reported.
Destination reads are GET-only in dry run. Open WebUI's own folder-list GET may
perform housekeeping internally; CtxSplice does not submit mutation requests.

Automated tests use invented fixtures and loopback mock HTTP APIs. They cover
planning, folder conflicts/reuse/creation, permissions, timeouts and lost responses,
partial failures, exact-plan approval, owner/folder/content/branch verification,
manifest locks, reruns, and native-form credential handling. A subsequent live
v0.13.4 run created two named folders and imported their associated conversations;
the saved result verified both by API read-back. Live rerun duplicate prevention
and post-restart persistence remain unverified.

### Explicit disposable live acceptance

No host or key is hardcoded. The optional live test is skipped unless you set:

```sh
export CTXSPLICE_LIVE_DISPOSABLE=1
export CTXSPLICE_LIVE_URL=https://disposable-openwebui.example
export CTXSPLICE_LIVE_STATE=/path/to/private/disposable-state.json
# Supply CTXSPLICE_OPENWEBUI_TOKEN through your protected environment.
python -m pytest -q tests/test_openwebui_live.py
```

For deliberately unencrypted private-network testing, additionally set
`CTXSPLICE_LIVE_ALLOW_HTTP=1` and use that disposable HTTP URL. This is explicit
permission for the test to create two uniquely named synthetic folders/chats.
It never imports personal ChatGPT data and never deletes target records.

The test creates two synthetic projects, migrates, reads back and verifies both,
runs again, and checks that neither folders nor marker-tracked chats duplicated.
Restart the **disposable container yourself**, then run the same command with the
**same CTXSPLICE_LIVE_STATE path** to validate persistence. The test does not restart
or administer servers, and must not point at production. Keep the test records and
private manifest for inspection; delete disposable resources yourself if desired.
