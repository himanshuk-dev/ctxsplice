# Compatibility, evidence and limitations

| Component | Evidence | Status |
| --- | --- | --- |
| ChatGPT array/mapping parser | Synthetic regressions and one real-world archive migration | Validated for the observed archive shapes; broader compatibility provisional |
| Project association via `project_id` or `conversation_template_id` with `g-p-` prefix | Export metadata inspected locally; synthetic regression tests | Provisional |
| Open WebUI v0.13.4 titles, user/assistant text, redaction, alternative branches | User-reported synthetic imports on a disposable instance | Confirmed for those tests; broader compatibility provisional |
| Open WebUI v0.13.4 manual folder assignment and persistence | User-reported assignment and Docker restart test | Confirmed for those tests |
| Open WebUI v0.13.4 automatic mapped-folder assignment | User confirmed request and response folder IDs, and membership after refreshing sidebar | Confirmed for synthetic file-import tests |
| Connected authentication, discovery, planning | Actual browser/API validation on disposable v0.13.4 | Confirmed |
| Connected folder creation, associated conversation import, read-back verification | User-completed live run corroborated by saved verified result: two mapped folders and two verified chats, matching the synthetic fixtures | Live-verified on v0.13.4 |
| Connected recovery and rerun duplicate prevention | Production recovery preserved 95 previously verified chats, reconciled one existing unknown chat, and imported only 156 remaining; independent audit found 252 unique markers and rerun proposed zero imports | Verified for that account/checkpoint; not an exactly-once guarantee |
| NUL-character sanitization | Production field-level comparison confirmed exactly three U+0000 removals; disposable and automated regression validation | Explicit lossy v0.13.4 transformation; canonical source retained |
| Unicode NDJSON export and independent audit | Production export contained 61 Unicode line separators; supported-workflow disposable test verified two synthetic graphs, folders and unique markers | Validated for those cases; bounded scanner is regression tested |
| Connected container-restart persistence | Durable checkpoint reload and local Studio restart tested; no connected target-container restart acceptance | Target-container restart remains unverified |
| Open WebUI v0.13.4 native envelope and explicit folder-ID forwarding | Local regressions plus actual pinned-source and served-build frontend functions with captured API | Source-contract validated; not live target acceptance |
| Markdown/canonical local outputs | Automated local tests | Implemented |
| User isolation, shared-folder permissions, other installed versions | Not tested | Unverified |

The v0.13.4 evidence includes synthetic and the specific production validation listed above. It does not establish universal lossless migration. The
candidate retains user/assistant parent/children/current-node history. Structural
and other-role nodes are omitted from candidates, with surviving nodes reconnected
through their ancestors; canonical JSON and Markdown retain the complete graph.
Names are included in metadata and an external project index. Optional explicit
folder IDs in offline files refer to existing, writable destination folders.
Connected mode can create missing named folders only after plan approval. The canonical sidecar remains the authoritative provenance record.

Before using real data:

1. Obtain consent and inspect a real export locally. Verify schema, timestamps,
   role variants, attachment shapes, structural roots, branches and project fields.
2. Derive a fully anonymized minimal fixture manually; never commit real exports.
3. Record the installed target version and inspect a synthetic chat exported from
   that exact version, including regenerated branches and folder behavior.
4. Adjust a version-scoped adapter and document every loss and required field.
5. In a disposable, backed-up target environment, manually validate synthetic
   imports, branch navigation, timestamps, retrieval, user isolation and persistence.
6. Review a dry run and every redacted artifact before any separately authorized
   real import. Keep the original archive and a rollback plan outside this tool.

These are validation gates, not actions performed by this package. Some v0.13.4
synthetic steps have been completed by the user as recorded above; offline file export still performs no live imports. The separate optional connected
workflow requires explicit authentication, a reviewed plan, and approval.

## Numbered ChatGPT conversation files

ZIP ingestion accepts `conversations.json` or a consecutive series of
`conversations-NNN.json` arrays beginning at 000 in one directory. Numbered layouts
have been observed in a user-provided directory screenshot; automated behavior is
covered by synthetic fixtures and the observed real-world archive migration; private content is not part of the repository. Mixed layouts,
repeated numeric indices, and gaps are rejected. The tool does not interpret
`export_manifest.json` or `conversation_summaries.json`; it cannot verify the final
part count. JSON content compatibility remains provisional.

## Project references

Some inspected exports store source project references in `conversation_template_id`
with a `g-p-` prefix and custom GPT references with a `g-` prefix. The adapter
preserves the former as `source_project_id`; it does not classify custom GPTs as
projects or infer membership from memory scope. Explicit `project_id` is supported,
with conflicting references rejected. Project names are not inferred from titles,
message text, file names, or project IDs. The studio displays numbered source labels
when names are unavailable; explicit mappings supply destination project names.
No private exports or identifiers are included in the repository or tests.

## Open WebUI folder behavior

The official import documentation states that chat imports do not create folders
or restore folder settings. Folder IDs are kept only when the target folder exists
and is writable. Separate project candidate files and a named index support manual
batch assignment. The v0.13.4 Settings importer preserves outer-envelope folder
IDs; sidebar background imports replace them with null. User-run tests confirmed
manual membership persistence and correct automatic API folder assignment after
refresh. Cross-user isolation has not been live-tested. See the
[v0.13.4 investigation](openwebui-v0.13.4-investigation.md).

https://docs.openwebui.com/features/chat-conversations/data-controls/import-export/

## Connected API profile: 0.13.4

See [connected migration](connected-migration.md) for exact routes and request
contracts. Contracts were reviewed against the pinned public source:

- [Folder router](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/routers/folders.py)
- [Folder forms](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/models/folders.py)
- [Chat import model and persistence](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/models/chats.py)
- [Chat router](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/routers/chats.py)
- [Bearer/API-key authentication and restrictions](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/utils/auth.py)

Folder creation accepts name/data/meta/parent_id; CtxSplice submits only a verified
name and creates root folders. Folder detail responses expose write_access. Chat
imports accept native envelopes; full user chat export is NDJSON and used only for
uncertain-marker reconciliation. Other versions fail closed. Supporting a new
version requires a source/API review, an explicit client profile update, synthetic
contract tests, and disposable acceptance; do not simply widen the version gate.

Source transformations still omit attachments, unsupported roles in candidates,
project instructions, knowledge, and memory. User-run previous file-import tests
do not by themselves validate connected restart recovery. A subsequent live
connected run completed folder creation and associated imports with verified
read-back results; rerun/restart persistence still needs its own acceptance check.


## Independent integrity audit

Studio and `ctxsplice migrate --audit` share the same read-only audit engine.
A passed audit requires selected payload fingerprints, authenticated graph/folder
readback, unique destination IDs and exactly one account-owned export marker per
tracked conversation. Unknown records, mismatched fields, missing/duplicate markers,
export denial, malformed NDJSON or exceeded budgets prevent a pass. A failed or
partial scan never reports zero duplicates as established fact.

Regular API responses are capped at 64 MiB. The export iterator streams at most
512 MiB, 100,000 records and 32 MiB per record. Parsed-record memory adds overhead;
large graphs and normal export rendering still occupy memory. Only LF bytes delimit
NDJSON records; U+0085, U+2028 and U+2029 in strings are preserved. No stream retry
occurs after partial output, preventing duplicate counts on replay.

The current serializer preserves message timestamps at integer-second precision;
available conversation creation/update dates are now carried into native rows for future imports.
NUL acceptance applies only to message content and only on v0.13.4. Other string
changes, including surrogate removal, still fail strict verification. IDs, roles,
parents, children, active node and expected assistant completion flags remain strict.

### Conversation dates and folder ordering (future imports)

New imports preserve ChatGPT conversation `create_time` and `update_time` as
optional canonical `created_at` and `updated_at`, with source-field provenance
and the conversation's artifact/member/record provenance. Fractional seconds are
truncated to integer Unix seconds. Missing/null values remain absent from the
Open WebUI envelope; invalid, non-positive or out-of-range values fail validation.
The v0.13.4 import API accepts these fields at envelope level. Folder ordering
uses the row `updated_at`; unread chats can be prioritized ahead of read chats.
Message dates alone do not determine folder order.

Existing graph IDs and deduplication fingerprints are unchanged: row dates are
metadata, not graph identity. New payload fingerprints include supplied row dates.
For a tracked legacy import, only an exact match of its previous envelope with
row dates omitted retains the legacy contract. Its saved fingerprint, marker and
destination ID are not rewritten. Missing legacy dates are not fabricated or
backfilled. Independent auditing and unknown recovery use the same contract.
When row dates were supplied at import, readback checks them strictly; a changed
destination date blocks reconciliation instead of overwriting newer activity.

This change does not reorder the completed production migration. New-activity
conflicts require review; do not reimport to resolve them. Automated HTTP tests
cover ordering inputs, recovery and checkpoint compatibility. The opt-in live
historical-ordering test requires a disposable v0.13.4 target. Authenticated live
validation of this timestamp extension is pending; earlier production validation
does not establish historical row-date preservation.
