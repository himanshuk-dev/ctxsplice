# Provisional compatibility and validation gate

| Component | Evidence | Status |
| --- | --- | --- |
| ChatGPT array/mapping parser | Invented fixtures only | Provisional |
| Project association via `project_id` or `conversation_template_id` with `g-p-` prefix | Export metadata inspected locally; synthetic regression tests | Provisional |
| Open WebUI history candidate | Invented fixture contract only | Experimental |
| Markdown/canonical local outputs | Automated local tests | Implemented |
| Installed target import, persistence, permissions | Not performed | Unvalidated |

There is no claim of compatibility with any installed Open WebUI version. The
candidate retains parent/children/current-node history, but deliberately does not
invent account IDs, model assignments, folder APIs or project semantics. Structural
roles and null timestamps may be rejected by a target. The canonical sidecar is
the authoritative graph and provenance record; candidate artifacts omit project
routing and provenance and may require a version-specific transformation.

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
