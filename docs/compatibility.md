# Provisional compatibility and validation gate

| Component | Evidence | Status |
| --- | --- | --- |
| ChatGPT array/mapping parser | Invented fixtures only | Provisional |
| Project association via `project_id` or `conversation_template_id` with `g-p-` prefix | Export metadata inspected locally; synthetic regression tests | Provisional |
| Open WebUI history candidate | Invented fixture contract only | Experimental |
| Markdown/canonical local outputs | Automated local tests | Implemented |
| Installed target import, persistence, permissions | Not performed | Unvalidated |

There is no claim of compatibility with any installed Open WebUI version. The
candidate retains user/assistant parent/children/current-node history. Structural
and other-role nodes are omitted from candidates, with surviving nodes reconnected
through their ancestors; canonical JSON and Markdown retain the complete graph.
Names are included in metadata and an external project index. Optional explicit
folder IDs refer to existing, writable destination folders; no folder creation is
performed. The canonical sidecar remains the authoritative provenance record.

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

These are future validation steps, not actions performed by this package.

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
batch assignment. This behavior was checked against documentation; import,
persistence, and user isolation have not been tested on an installed target.

https://docs.openwebui.com/features/chat-conversations/data-controls/import-export/
