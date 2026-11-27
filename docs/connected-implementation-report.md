# Connected migration implementation report

Date: November 27, 2026.

## Delivery and validation status

The optional connected workflow is implemented in the existing CtxSplice CLI and
loopback studio. **136 automated tests passed; one live disposable acceptance test
was skipped** because its explicit live flag/credential was not provided. The final
source distribution and wheel build, installed CLI smoke checks, JavaScript syntax,
HTML ID uniqueness, package-content checks, and `git diff --check` passed.

Live connected creation/import has now succeeded: the user completed the run,
and its saved manifest records two mapped folders and two verified conversations
matching the provided synthetic selection/export fingerprint.
Live rerun duplicate prevention and container-restart persistence remain **unverified**. Prior user-run v0.13.4 synthetic tests already
confirmed the existing candidate's import/branches/redaction/folder assignment;
those tests do not substitute for validating the new executor. No personal history
was imported and no production HomeAI environment was accessed or changed.

Implementation and live planning were initially performed without Git publication.
A subsequent user request separately authorized committing and pushing the reviewed
implementation; this does not approve live migration writes. An explicitly
local development studio was started for credential entry/testing; it makes no
automatic destination connection or import.

## Architecture decisions

- Keep source parsing, canonical graph, processing, selection, and offline exports.
- Expose the existing Open WebUI adapter's native envelope builder as `chats()`;
  reuse it without changing the established wire shape or adding database fields.
- Add a structural connector interface and an exact v0.13.4 standard-library client.
  Transport owns authentication, timeouts, response bounds, error sanitization,
  TLS policy, redirect rejection, GET retries, and NDJSON reconciliation.
- Keep planning/execution independent of the UI. Plans contain hashes, identifiers,
  verified names, operations, counts, and conflicts, not message bodies or secrets.
- Require exact-plan approval, immutable selected data, account identity, and
  unchanged state before writes. Explicit reimports need separate confirmation.
- Record pending folder/chat operations before POSTs. Atomic private manifests and
  exclusive locks preserve recovery information. POSTs are never blindly retried.
- Verify by authenticated API reads rather than trusting status codes or sidebars.
- Extend the existing browser interface with one optional panel; use a background
  worker/request threads for progress, while protecting mutating session actions.

## New files

| File | Responsibility |
| --- | --- |
| `src/ctxsplice/connectors/__init__.py` | Optional connector package |
| `src/ctxsplice/connectors/base.py` | Structural migration client contract |
| `src/ctxsplice/connectors/openwebui.py` | Version-scoped authenticated HTTP client |
| `src/ctxsplice/migration/__init__.py` | UI-independent migration package |
| `src/ctxsplice/migration/manifest.py` | Private atomic state, identity validation, locks |
| `src/ctxsplice/migration/engine.py` | Read-only planning, execution, reconciliation, verification |
| `src/ctxsplice/migration/cli.py` | Connected CLI options and exact-plan approval |
| `src/ctxsplice/migration/studio.py` | Backend credential/session ownership and local routes |
| `examples/connected-synthetic.json` | Two invented branch-preserving conversations |
| `examples/connected-project-map.json` | Invented project names/mappings for the sample |
| `tests/test_migration.py` | Client, planner, execution, safety/recovery mock HTTP tests |
| `tests/test_migration_ui.py` | Existing studio plus mocked remote API integration |
| `tests/test_openwebui_live.py` | Explicitly gated disposable acceptance test |
| `docs/connected-migration.md` | Authentication, user workflows, CLI, recovery, limits |
| `docs/connected-implementation-report.md` | This handoff report |

The working tree also retains the earlier uncommitted v0.13.4 investigation,
fixtures, and importer-contract tests. They were preserved and included in the full
regression run; they were not silently discarded or committed.

## Modified files

- `src/ctxsplice/adapters/openwebui.py`: public envelope builder and updated generated
  guidance reflecting confirmed folder assignments and the separate connected mode.
- `src/ctxsplice/cli.py`: dispatch `migrate`, keep original invocation and validation.
- `src/ctxsplice/ui.py`: optional session/routes, threaded loopback server, archive
  mutation guards, source fingerprint capture, same-origin credential form policy.
- `src/ctxsplice/web/index.html`, `app.css`, `app.js`: connection form, project/folder
  review, explicit approvals, progress, reports, backup controls, responsive styles.
- `tests/test_web_controls.py`: no-auto-connect, credential nonreading, review and
  selection-invalidation controls in a Node-based fake DOM.
- `.github/workflows/ci.yml`: connected CLI help smoke check; no publishing workflow.
- `README.md`, `SECURITY.md`, `docs/architecture.md`, `docs/compatibility.md`,
  `docs/openwebui-import.md`, `docs/openwebui-v0.13.4-investigation.md`: connected/offline
  distinction, latest user-reported evidence, contracts, security, and recovery.

Canonical models, source ingestion, the processing pipeline, license, and
contribution guidelines were not replaced. No runtime dependencies were added.
The local workspace virtual environment was refreshed to an editable installation
because it previously contained an older installed package copy.

## Destination APIs

All requests are scoped to the explicitly configured destination/base path.

| Method and route | Contract |
| --- | --- |
| `GET /api/version` | Exact supported version `0.13.4` |
| `GET /api/v1/auths/` | Authenticated account ID, retained only for identity/ownership |
| `GET /api/v1/folders/` | Existing owned folder discovery |
| `POST /api/v1/folders/` | Approved root creation using `{name}` only |
| `GET /api/v1/folders/{id}` | Read-back ID, name, write access |
| `POST /api/v1/chats/import` | Controlled batches of existing native chat envelopes |
| `GET /api/v1/chats/{id}` | Owner, folder, text/timestamp/branch/current-node verification |
| `GET /api/v1/chats/all` | Bounded NDJSON export for uncertain-marker recovery |

The public version-pinned folder forms, routers, chat import implementation, and
bearer/API-key restrictions were inspected. Links are in `docs/compatibility.md`.

The local backend adds `POST /api/migration/connect` (native same-origin form with
body CSRF), JSON POST `plan`, `execute`, `disconnect`, and authenticated GET
`status`, `report`, `manifest`. Report/state endpoints never return the credential.

## CLI and UI

Use `ctxsplice migrate --help`. Preview with `--dry-run`, an explicit destination
URL, project map, and private manifest. Execute only with
`--execute --approve <reviewed-plan-id>`. Optional selection, project-linked-only,
folder choices, creation controls, batch size, explicit reimport, and private
report output are documented in the usage guide. Noninteractive secrets use
`CTXSPLICE_OPENWEBUI_TOKEN`; interactive entry uses a non-echoing protected prompt.

In the existing studio: preview → select → connect → preview plan → choose/resolve
folders → approve → execute → verify. URL/credential entry never auto-connects.
Separate confirmation guards reimports. Credentials submit directly to Python;
frontend JavaScript clears but never reads the password value. No browser storage
or cloud analytics was added.

## Tests and results

The final complete suite ran on Python 3.14 with both optional pinned-source and
actual served-bundle importer-function tests enabled:

```text
136 passed, 1 skipped
```

The skipped test is the explicit **live connected** acceptance test. No live
credentials or endpoint are hardcoded. All executed destination HTTP tests used
ephemeral loopback mock servers and synthetic data. Test coverage includes:

- Missing/unknown project names, duplicate names, ambiguous folders, explicit
  differently named destination choices, and unassigned-chat handling.
- Deterministic plans, no destination POSTs during dry run, exact-plan approval,
  changed selected data/state, locks, identity checks, and private permissions.
- Folder creation/reuse, mapped import, current branch and alternate reply links,
  timestamps, redaction, and canonical nonmutation.
- Lost folder/import responses, timeout sanitization, bounded GET retries,
  non-retried POSTs, partial-batch recovery, marker reconciliation, and reruns.
- Reversed API result order, wrong owner, wrong folder, malformed history, changed
  branch/timestamps/privacy output, deleted folders, and explicit reimport consent.
- Native credential form/CSRF, connection/disconnect, async local progress,
  report/manifest sanitization, and blocking archive changes while running.
- Existing offline CLI/UI/export behavior and the prior importer-contract fixtures.

Wheel/sdist build and content checks passed. The installed entry points expose the
new CLI and state-dir option. Node syntax and HTML ID checks passed. Actual visual
browser QA and full live connected/restart testing remain separate validation
steps; fake-DOM/HTTP tests are not represented as those tests.

## Security considerations and limits

Credentials stay in backend memory. TLS is verified; redirects/proxy discovery are
disabled. Private HTTP requires explicit warned opt-in. Raw server errors and
transport exception strings are not exposed. Only GETs retry; POSTs checkpoint
pending intent first. Response data is capped at 64 MiB, state at 16 MiB. The local
server remains a single-user loopback tool with CSRF, Host/Origin, and CSP checks.
State/report identifiers are still sensitive metadata and need protected storage.

Tracking prevents duplicate import of verified unchanged records within the same
preserved manifest. There is no globally guaranteed exactly-once delivery. Lost
state, outside imports, changed source graphs, metadata edits, destination resets,
or separate state files can require manual reconciliation or create duplicates.
No automatic destination deletion, renaming, rollback, instructions/knowledge/memory
restoration, or attachment migration is implemented. Candidate roles remain
user/assistant only; canonical exports keep all accepted nodes.

Folder discovery starts with the account's owned folder list. Explicit writable
shared-folder IDs can be verified and reused, but global shared-folder discovery
and cross-user isolation have not been live-tested. Only root folder creation is
implemented. Permissions are checked on reads and again by the target on writes;
a successful connection does not promise every operation is permitted.

## Disposable manual acceptance and next steps

1. Use the two provided synthetic files in the local studio, or run the optional
   test with an explicit disposable URL/key and `CTXSPLICE_LIVE_DISPOSABLE=1`.
2. Inspect the actual plan, approve two missing synthetic folder creations/imports,
   then check the verified report and destination API folder IDs/branch state.
3. Preview the same selection with the same checkpoint: expect no new imports or
   duplicate folders. Verify again rather than relying only on the sidebar.
4. Manually restart the disposable container. Run the same live test with the same
   `CTXSPLICE_LIVE_STATE` path to verify persistence and duplicate prevention.
5. Record the live results before broadening compatibility claims or versions.

Do not send API keys through chat, commit state/exports, or run this test against
production. Live acceptance is the remaining gate; no release/push is recommended
until that result is recorded and the local changes have been reviewed.

## Live acceptance session — November 27, 2026

Incremental acceptance is now in progress, separate from the earlier automated
suite and importer investigation. No regression suite or UUID troubleshooting was
repeated as part of this session.

- Confirmed the existing local Studio was already listening on loopback port 8770.
- Confirmed the designated disposable server reports Open WebUI version 0.13.4.
- Actual native Chrome UI control is working despite extension discovery reporting
  an unavailable browser host. Opened a dedicated acceptance tab in the Studio.
- Loaded `examples/connected-synthetic.json` and, through the actual file-picker
  control, `examples/connected-project-map.json`.
- Browser preview shows two source projects, two selected conversations, three
  supported messages and two leaf branches per conversation, two redactions,
  no exclusions, no source duplicates, and no unmapped conversations.
- Validated the visible connected panel, destination URL field, masked credential
  field, explicit HTTP-testing warning/checkbox, Test connection control, and
  disabled report/state controls before connection.
- Credential entry is handed to the user directly in the local form. A connected
  destination plan, write approval, execution, duplicate checks and post-restart
  persistence remain pending. No destination writes have been performed by the agent.

Observed startup defect: attempting to start another Studio on an occupied port
raises `AttributeError` during `server_close` because `migration` has not yet been
initialized, masking the normal address-in-use error. The existing Studio remained
available and was used; no application feature changes were introduced during
acceptance. This defect is recorded for a focused follow-up fix, not silently fixed
or treated as a migration failure.

### Native credential-form defect found during actual browser acceptance

The first real Chrome submission returned HTTP 403 from the local Studio before
any destination call. A second credential-free reproduction inspected only request
headers and confirmed `Origin: null`, `Sec-Fetch-Site: same-origin`, and the page's
`Referrer-Policy: no-referrer`. Chromium's native POST-navigation behavior under
that policy conflicted with the intentionally strict Origin check.

Focused correction: the root Studio document now uses `Referrer-Policy: same-origin`;
API/static responses retain `no-referrer`. Cross-origin referrers remain suppressed.
The Origin allowlist and body CSRF checks were not relaxed. Three targeted tests
passed, covering the document/API policy split, rejection of null/foreign origins,
valid same-origin native forms, and existing token/Origin protections. The full
previous regression suite was not repeated.

The Studio was restarted on the same loopback port with the same private state
directory; the two synthetic fixtures were restored through the browser UI. An
actual credential-free form submission now reaches the expected non-empty credential
validation instead of the Origin rejection. The user is re-entering the credential;
no destination write approval or import has occurred at this stage.

### API-key identity-route defect found during live connection

The corrected native form reached the destination but connection returned HTTP 403.
The user's settings screenshot showed API keys enabled and endpoint restrictions
disabled. Inspection limited to the new authentication failure found that v0.13.4
`GET /api/v1/auths/` uses `get_human_user`, which rejects API-key authentication even
when global keys are enabled. The original synthetic mock had incorrectly accepted
API keys on that browser-session-only route.

Focused correction: account identity now comes from authenticated
`GET /api/v1/users/user/status`, whose dependency is `get_verified_user` and accepts
API keys. This read requires the target's user-status feature; if unavailable,
connection fails rather than changing server permissions. The mock now rejects API
keys on `/auths/` so this contract mismatch cannot be hidden again. Two targeted
checks passed for the corrected identity route and native credential connection.
No destination settings, folder records, or chat records were changed. The Studio
was restarted with the same private state directory and existing synthetic fixtures,
and the user was asked to enter the credential again securely. Live connection and
migration-plan approval are still pending at this stage.

### Live authenticated plan generated; paused before destination writes

The user entered the API key directly into the corrected local native form.
Connection succeeded against Open WebUI v0.13.4. The actual browser connected panel
and plan preview were exercised, with the credential value never inspected or
printed. The read-only plan calculated:

| Planned item | Count |
| --- | --- |
| Selected projects / conversations | 2 / 2 |
| Missing folders to create | 2 |
| Existing folders to reuse | 0 |
| New chat imports | 2 |
| Already migrated / conflicts / unassigned / unsupported | 0 / 0 / 0 / 0 |

The proposed names are `CtxSplice synthetic garden` and
`CtxSplice synthetic workshop`, each receiving its matching selected synthetic
conversation. The approval checkbox is unchecked and the execute button is disabled.
The user has been shown these calculated operations and asked to approve this
concrete plan. Destination writes, read-back verification, rerun duplicate checks,
and container-restart persistence remain pending that approval.

## Pre-push validation after publication authorization

The user separately authorized committing and pushing the implementation. The
README was reconciled with connected behavior and the actual live acceptance
boundary: authentication, discovery, and the two-project read-only plan succeeded;
destination execution, rerun checks, and container-restart persistence still await
approval. Git publication does not grant that migration approval.

Pre-push complete suite: **138 passed, 1 skipped**. The skipped test performs live
destination writes and remains explicitly gated. Both optional upstream-source and
served-bundle importer checks were enabled. Package build, installed CLI help,
JavaScript syntax, and whitespace checks passed. Personal exports, credentials,
private mappings, and local migration state are excluded from the commits.

## Subsequent user-completed live acceptance and guided UI follow-up

The user reported successfully running the connected migration while the agent
was unavailable. This was corroborated by the saved local migration manifest,
without printing credentials, account identifiers, project names from private
inputs, or conversation text:

- Last report status: `verified`.
- Two mapped folders and two verified conversations.
- No unknown, importing, or uncertain records.
- Canonical conversation IDs and export fingerprint match the existing two-project
  synthetic acceptance fixtures, rather than a personal history import.

The executor marks a conversation verified only after authenticated read-back
checks of owner, folder ID, title, supported message text/timestamps, current node,
branch links, and project metadata. The saved result therefore corroborates those
checks for this run. No separate rerun/duplicate-count or post-restart evidence
was supplied, so those acceptance items remain unverified; no additional destination
writes or container restarts were performed for this documentation/UI follow-up.

README and compatibility documentation now explicitly state live connected folder
creation and associated conversation import are validated on v0.13.4. The existing
UI gained a five-step connected checklist and a detailed field guide covering
archive/map loading, exact selection, offline versus connected mode, API keys,
planning/conflicts, explicit approval, verification, reports/state, resume, and
troubleshooting. This follow-up changes guidance and help navigation, not migration
execution behavior. Credentials and private migration evidence remain outside Git.

Follow-up verification: existing frontend control tests and a local HTTP asset/
security-header check passed (7 tests). The frontend test was then extended to
exercise both new field-guide navigation buttons and assert that help navigation
makes no connection/migration request; all six frontend cases passed. JavaScript
syntax, guide content/HTML ID/label checks, documentation links, whitespace checks,
and package build passed. No migration logic was changed. Browser capture was
attempted but blocked by a macOS capture error and an unavailable extension host,
so fresh visual inspection of the revised guide is not claimed. The implementation
commits' GitHub Actions run completed successfully before this follow-up push.
