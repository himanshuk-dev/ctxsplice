# Release-readiness review: migration recovery and independent auditing

Status: automated and supported-workflow disposable validation passed; maintainer approved repository integration. Version bump, tagging, package publication and a public release remain unauthorized.
The project remains pre-alpha. This is not a claim of completely lossless migration.

## Scope and architecture review

- Supported `migration/verification.py` performs strict field-level readback checks.
  Only the exact v0.13.4 removal of U+0000 in message content is accepted as a
  documented lossy transformation. Canonical data and outbound fingerprints remain
  unchanged. Other content, role, timestamp, ID, branch and metadata differences fail.
- `connectors/ndjson.py` streams UTF-8 NDJSON with byte-LF framing. Unicode line
  separators inside strings do not delimit records. Explicit byte/record/count
  budgets fail closed. Partial exports are not replayed automatically.
- `migration/audit.py` independently verifies selected supported graphs and folders,
  scans the account's markers once, cross-checks destination IDs and reports missing,
  duplicate or incomplete results. It never creates/imports/updates destination data
  or checkpoints. CLI and Studio share this implementation.
- Studio presents skip/recovery counts, explicit namesake folder IDs, loss details,
  independent audit controls and separate report downloads. Reconnect restores the
  last migration report from durable state. Execution still stops on unresolved
  errors; continue-on-error migration is outside this change.
- Startup now preserves the original port-bind error instead of failing again
  during cleanup of an uninitialized migration session.

## Evidence and validation

| Check | Result |
| --- | --- |
| Real-world recovery and independent audit | 252 selected conversations verified across 15 preserved folders; no missing/duplicate markers or unresolved records; rerun proposed zero imports/folders |
| Loss reporting | One production message lost exactly three NUL characters in destination storage; original canonical text retained |
| Prior disposable recovery acceptance | Three-NUL transformation, current/alternate branches, durable checkpoint reload, existing-ID recovery and zero-additional-write rerun passed |
| Local complete automated suite | 168 passed, 4 gated tests skipped by default after final-review regressions; enabling the cached upstream/frontend contracts yields 170 passed and only 2 live-write skips; Python 3.14 locally |
| Package build | Wheel and source distribution built successfully |
| Static website/documentation build | Seven HTML pages generated; local links, fragments, IDs and metadata checked |
| Frontend checks | JavaScript syntax, synthetic control tests, local HTTP routes and HTML ID checks passed |
| Final supported-workflow disposable acceptance | Passed on separate v0.13.4: two synthetic projects/chats, explicit NUL loss, Unicode framing, unknown-chat recovery, durable reload, independent graph/marker audit and zero-import rerun |
| Fresh visual browser QA | Unavailable: browser access host could not connect; no visual pass is claimed |
| Remote CI matrix | Monitored after the approved main-branch push; see GitHub Actions for the integrated commit result |

The production audit read a roughly 35 MiB account export containing 61 Unicode
line separators. The failed buffered parser used Unicode `splitlines()` inside
NDJSON strings; the LF-framed scan passed. Production data is not a regression
fixture: tests use invented content, IDs, projects and credentials.

## Temporary utility review

The incident used private local helpers for credential entry, source/payload
comparison, checkpoint backup, approved execution and audit orchestration. None is
part of the package or repository. Their NUL verification and export parsing logic
now resides in supported modules with regressions. The new disposable credential
page is only a local launcher for the repository's explicitly gated live test; it
is not a required product workflow. Supported users authenticate in Studio or the
CLI's hidden prompt/protected environment, not through incident scripts.

Existing backups and reports remain outside the repository and are not deleted.
No production credentials, chat bodies, real source/destination IDs, account URLs,
private reports or checkpoint files are included as project artifacts.

## Security and privacy review

- Credential input remains a native same-origin form with CSRF checks. Frontend
  JavaScript does not retrieve the API key; reports/manifests do not contain it.
  Disconnect clears backend credentials and connected in-memory reports/state.
- HTTPS verification, redirect/proxy rejection, exact target profile, loopback
  binding, Origin/Host/token checks and request logging suppression remain intact.
  The explicit private-network HTTP exception is unencrypted, not equivalent to TLS.
- Reports intentionally contain titles, opaque IDs and hashes for diagnosis, but
  no message bodies. They are sensitive user artifacts. CLI report files are new
  files with private permissions; Studio downloads depend on browser/OS settings.
- Audit reports bind source export, canonical selection and checkpoint revision.
  A changed checkpoint invalidates the audit. Selection changes invalidate visible
  approval and prompt a fresh audit; historic reports retain their recorded scope.
- Streaming may inspect other account records for markers; it discards their
  bodies. It does not promise a total resident-memory ceiling: parsed records,
  source canonical graphs and offline rendering still require memory.

## Remaining limitations and release gates

1. Maintainer approved the logical commit/push integration. A version bump, tag, package publication or public release still requires separate authorization. The final supported-workflow disposable test passed.
2. Fresh visual/accessibility browser review remains recommended before release.
3. Connected target-container restart persistence and cross-user/shared-folder
   permissions remain unverified. Local Studio restart and durable reload are tested.
4. Broad ChatGPT export compatibility and other Open WebUI versions remain limited;
   the connector accepts only v0.13.4.
5. Message timestamps use integer seconds in candidates. Future imports preserve available conversation-row dates; the completed
   production migration retains its import-time row dates. Attachments, project
   instructions, knowledge and memories are not migrated. Unsupported roles remain only in canonical/Markdown outputs.
6. Marker auditing is scoped to a trusted preserved checkpoint and importing
   account. Altered/removed markers, external manual copies, lost checkpoints and
   separate concurrent state files prevent a global exactly-once guarantee.
7. The version has not been bumped, and no release or publication action was taken.

## Approved logical commit plan

1. `fix(migration): report strict readback diagnostics and lossy NUL normalization`
2. `fix(connector): stream LF-framed exports with bounded reconciliation`
3. `feat(migration): add independent read-only CLI and Studio integrity audits`
4. `fix(studio): clarify namesake folders, interrupted recovery and bind errors`
5. `docs: record scoped production evidence, audit guidance and release limits`

Related synthetic regressions accompany each implementation area. Private incident artifacts remain outside the repository. Release publication and version changes are separate from the approved integration.


## Final maintainer code review

The final review checked the complete diff, including schema-v1 checkpoints without
new verification/audit fields. Existing IDs, fingerprints, markers and attempt
history remain authoritative; new diagnostics are additive. Previously generated
approval plans must be regenerated because the plan shape/hash gains diagnostics.
No checkpoint rewrite or reset is required. The conversation-level `verified`
checkpoint state remains compatible; lossy status is an explicit report detail.

Two additional defects were corrected during review: a post-plan verification
failure on a previously verified row now becomes unresolved rather than retaining
stale verified reporting; streaming records now use the strict UTF-8 decoder,
rejecting duplicate keys, non-finite numbers and alternative encodings. Regression
coverage accompanies both changes. These tighten verification and parsing rather
than tolerate unexplained differences. No broader continue-on-error architecture
was introduced.

### The four default gated tests

- `test_disposable_two_projects_migrate_verify_rerun_and_persist`: live target
  writes require explicit disposable configuration and a protected credential.
- `test_disposable_nul_unicode_recovery_and_supported_audit`: the new supported
  NUL/Unicode/recovery/audit live regression has the same explicit write gate.
- `test_actual_v0134_settings_and_sidebar_importers_with_synthetic_formats`:
  requires locally supplied pinned public frontend source and Node.js.
- `test_actual_disposable_v0134_served_settings_bundle`: requires a locally supplied
  public installed Settings bundle and Node.js.

The last two were explicitly enabled and passed during final review without any
network or target writes. The supported live regression passed in the disposable
acceptance run; the older two-project flow also has prior live acceptance evidence.
Default skips prevent accidental credential use, downloads or destination writes.
They are not a bypass of ordinary correctness/security tests. Remaining browser,
container-restart and cross-account permission coverage is tracked below and must
not be represented as validated or as a complete security audit.

### Tracked remaining work

- [Visual and accessibility QA](https://github.com/himanshuk-dev/ctxsplice/issues/1)
- [Connected target-container restart persistence](https://github.com/himanshuk-dev/ctxsplice/issues/2)
- [Cross-user and shared-folder permission validation](https://github.com/himanshuk-dev/ctxsplice/issues/3)
- [Broader ChatGPT export compatibility](https://github.com/himanshuk-dev/ctxsplice/issues/4)
- [Additional Open WebUI compatibility profiles](https://github.com/himanshuk-dev/ctxsplice/issues/5)
- [Future opt-in safe continue-on-error design](https://github.com/himanshuk-dev/ctxsplice/issues/6)
