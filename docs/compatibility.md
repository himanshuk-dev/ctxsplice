# Provisional compatibility and validation gate

| Component | Evidence | Status |
| --- | --- | --- |
| ChatGPT array/mapping parser | Invented fixtures only | Provisional |
| Project association via `project_id` or `conversation_template_id` with `g-p-` prefix | Export metadata inspected locally; synthetic regression tests | Provisional |
| Open WebUI v0.13.4 titles, user/assistant text, redaction, alternative branches | User-reported synthetic imports on a disposable instance | Confirmed for those tests; broader compatibility provisional |
| Open WebUI v0.13.4 manual folder assignment and persistence | User-reported assignment and Docker restart test | Confirmed for those tests |
| Open WebUI v0.13.4 automatic mapped-folder assignment | User confirmed request and response folder IDs, and membership after refreshing sidebar | Confirmed for synthetic file-import tests |
| Connected authentication, discovery, planning | Actual browser/API validation on disposable v0.13.4 | Confirmed |
| Connected folder creation, associated conversation import, read-back verification | User-completed live run corroborated by saved verified result: two mapped folders and two verified chats, matching the synthetic fixtures | Live-verified on v0.13.4 |
| Connected rerun duplicate prevention, resume, post-restart persistence | Synthetic HTTP mock integration tests; no live rerun/restart evidence supplied | Implemented; live acceptance remains unverified |
| Open WebUI v0.13.4 native envelope and explicit folder-ID forwarding | Local regressions plus actual pinned-source and served-build frontend functions with captured API | Source-contract validated; not live target acceptance |
| Markdown/canonical local outputs | Automated local tests | Implemented |
| User isolation, shared-folder permissions, other installed versions | Not tested | Unverified |

The v0.13.4 evidence is scoped to the synthetic capabilities listed above. The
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
validated with synthetic fixtures, not that user's private content. Mixed layouts,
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
