# Draft release notes: recovery and integrity auditing

Unreleased; version and publication require maintainer approval.

CtxSplice now makes recovery diagnostics and independent integrity auditing part
of its supported local workflow. Production validation covered 252 selected
conversations and 15 mapped folders, including safe recovery without reimporting
an existing chat, followed by a zero-import rerun and marker audit. The final supported-workflow
disposable v0.13.4 regression also passed for two synthetic projects, including
NUL loss, Unicode framing, unknown-state recovery and independent auditing.

## Changes

- Report exact verification field paths with content-free hashes/types/lengths.
- Explicitly report v0.13.4 NUL removal as `verified_with_transformations` and lossy,
  preserving original canonical source and payload identity.
- Stream NDJSON with LF framing, preserving Unicode line separators inside content;
  bound total bytes, individual records and record count.
- Use the same reader for uncertain-import reconciliation and independent audits.
- Add Studio audit controls and downloads, plus `ctxsplice migrate --audit`.
- Improve namesake folder choices, skip/recovery counts, failure summaries and
  restart/recovery guidance; restore the last migration report on reconnect.
- Fix the secondary cleanup error when Studio's port is already occupied.

## Compatibility and preservation

The connected profile remains Open WebUI v0.13.4 only. This is not a completely
lossless import: the validated production case removed three NUL characters in
one message. Future imports now preserve available conversation-level row dates
in integer seconds, with strict readback and exact legacy-checkpoint compatibility.
Earlier imports retain their original import-time row dates. Unsupported roles,
attachment bytes, instructions, knowledge and memories remain outside the target
contract. Canonical JSON retains the accepted source graph and provenance.

Preserve the same private migration checkpoint and source/map/privacy/selection
when resuming. No manifest reset, automatic deletion, blind POST retries or global
exactly-once guarantee is introduced. A passed marker audit covers tracked account
records, not unrelated copies with altered or missing metadata. Audits that fail
permissions, network, parsing or budget checks do not establish duplicate clearance.

See [compatibility](compatibility.md), [connected migration](connected-migration.md),
[troubleshooting](troubleshooting.md) and [release readiness](release-readiness.md).
