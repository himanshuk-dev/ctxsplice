# CtxSplice

**Migrate ChatGPT conversations and mapped projects to Open WebUI, or export Markdown and JSON.**

[Project website](https://himanshuk-dev.github.io/ctxsplice/) · [Technical walkthrough](https://himanshuk-dev.github.io/ctxsplice/technical-walkthrough.html)

CtxSplice is a local migration app with a browser Studio and Python CLI.
Load a ChatGPT ZIP or JSON export, select conversations, and transfer them into
named Open WebUI folders using an explicit project map. You can also export
portable Markdown and canonical JSON files. Preserve conversation branches and
provenance, remove duplicates, apply privacy filters, and organize conversations with explicit project
mappings. Offline processing stays on your machine; connected migration sends
only the selected processed conversations to your approved destination.

![CtxSplice migration studio](docs/images/studio-desktop.jpg)

## Features

- Read JSON exports or ZIP archives without extracting files to disk.
- Preserve alternative replies, parent links, structural nodes, and the active branch.
- Keep source identifiers and provenance alongside normalized conversations.
- Deduplicate conversations deterministically before applying privacy filters.
- Redact matching text and exclude selected conversations or projects.
- Preview migration counts with a dry run before writing local files.
- Export Markdown and a platform-independent JSON archive.
- Plan and approve Open WebUI folder creation and selected-conversation imports.
- Verify destination records and resume tracked migrations without blind retries.
- Run an independent read-only graph, folder and duplicate-marker audit from Studio or CLI.
- Report field-level verification failures and documented lossy destination transformations.

## Compatibility

CtxSplice is **pre-alpha**. Open WebUI **v0.13.4** has real-world validation:
252 selected conversations were migrated and independently checked across 15
project folders, with no missing or duplicate migration markers. A read-only
rerun proposed no new imports or folders. Existing destination IDs and attempt
history were preserved during recovery. One message lost three NUL characters
because Open WebUI sanitizes them; this is explicitly reported as
**verified with transformations**, not lossless migration.

This is evidence for one archive/account and the supported user/assistant graph
contract, not universal ChatGPT compatibility. Other Open WebUI versions are
rejected. Container-restart persistence of the connected workflow, cross-user
isolation and shared-folder behavior remain unverified.

Markdown and canonical JSON are the primary outputs. Open WebUI output is a
candidate format scoped to the tested user/assistant history contract; broader
role, attachment, and version compatibility remains provisional.
See the [compatibility guide](docs/compatibility.md) for supported shapes and limits.

## Installation

Requires **Python 3.11 or later**. Install from source:

```sh
git clone https://github.com/himanshuk-dev/ctxsplice.git
cd ctxsplice
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell.

## Local UI

Launch the migration studio in your browser:

```sh
ctxsplice-ui
```

Open **http://127.0.0.1:8765** on the same computer. Choose a ZIP or JSON export,
configure privacy and project mapping, preview the results, and download a ZIP
containing Markdown, canonical JSON, and a report. Try the included synthetic
sample to explore the workflow without using your own data.

The responsive UI uses bundled assets, requires no CtxSplice account, and has no
telemetry. Offline export makes no destination connection; connected migration is
a separate explicit action.
Uploads are processed through a private temporary file that is removed after
parsing. The prepared output ZIP stays in server memory until you remove the file,
preview another archive, or stop the server with Ctrl+C. It is saved only when you
choose Download; your browser controls the save location. UI reports use
`dry_run: true` because previews do not write an output directory.

For large archives, the CLI reads the ZIP in place without making an upload copy:

```sh
ctxsplice "/path/to/large-chatgpt-export.zip" --dry-run
```

The UI streams the upload to a temporary file, so allow free disk space at least
equal to the ZIP size, plus room for downloads. Parsing and processing the selected
JSON still use memory; the JSON limit is not a total RAM cap.

Use `ctxsplice-ui --port 8766` if the default port is occupied. This is a
single-user local studio: use one active tab and do not expose or proxy it to a
network. Refreshing the browser does not clear server memory; remove the selected
file or stop the server to discard its preview. Saved migration checkpoints are
separate persistent files; disconnect clears the destination credential from the
backend session.

## Choose what to export

After previewing an archive, each conversation has an **Include** checkbox. Use:

- **Select project-linked only** to replace the selection with conversations that
  have an exported source project link, leaving other conversations out.
- **Clear all**, then choose a source project and **Add filtered conversations** to
  select a whole project. Repeat for additional projects.
- Individual checkboxes to include or exclude specific conversations.
- **Remove filtered conversations** to deselect every match, across all pages.

Project and title filters only change the view; they do not change the download
selection. The selected count and download button show what will be included.
Selection persists across pagination and filters, and resets after a new preview.
An empty selection cannot be downloaded. Preparing a selected ZIP reuses the local
preview without uploading your original ZIP again.

The CLI supports `--project-linked-only` for the same source-project-only scope:

```sh
ctxsplice /path/to/export.zip --project-map /path/to/project-map.json \
  --project-linked-only --write --output ./project-output
```

## Optional automatic migration

CtxSplice can connect to **Open WebUI 0.13.4**, discover existing folders, plan
missing project-folder creation, import selected chats after approval, and verify
folder membership and branches. Existing offline exports remain available.

In the studio, preview your export and load its project-name map, select chats,
then use **Optional · Connected migration**. Enter the destination URL and an
Open WebUI API key from **Settings → Account → API Keys**. API keys must be enabled
for the account; endpoint restrictions must permit the documented routes. The
v0.13.4 identity probe also requires its user-status feature to be enabled.
Test the connection, preview the plan, resolve folder conflicts, and approve the calculated operations. There are no
connections or destination writes on page load. Keep the private migration state
so later runs can verify and skip already migrated chats. The in-app **Field guide**
explains the full workflow, credential setup, conflict handling, and recovery.
Connected creation and associated-chat import have succeeded in live v0.13.4 testing.

CLI preview (prompts securely for an Open WebUI credential in a terminal):

```sh
ctxsplice migrate --input /path/to/export.zip \
  --destination-url https://openwebui.example \
  --project-map /path/to/project-map.json \
  --manifest /path/to/private/migration.json --dry-run
```

Execute the same arguments with `--execute --approve PLAN_ID_FROM_REVIEW` after
reviewing the actual plan. Noninteractive credentials use
`CTXSPLICE_OPENWEBUI_TOKEN`; never put credentials in a URL or report.

HTTPS is required by default. Unencrypted private-network testing requires an
explicit opt-in. Timeouts do not trigger automatic POST retries. Unknown outcomes
must be reconciled or explicitly reviewed; no global exactly-once guarantee is
claimed. No existing destination data is automatically deleted or renamed.

After a completed migration, keep the same source, mapping, privacy settings,
selection and checkpoint, then click **Run read-only integrity audit** in Studio.
Download both the migration report and integrity audit. An interrupted marker
scan is not a passed audit. For the CLI:

```sh
ctxsplice migrate --input /path/to/export.zip \
  --destination-url https://openwebui.example \
  --project-map /path/to/project-map.json \
  --manifest /path/to/private/migration.json \
  --audit --report /path/to/private/new-audit.json
```

The audit performs destination GETs only and does not initialize or modify the
checkpoint. It verifies the selected tracked graphs and scans account export
markers in bounded LF-framed NDJSON, preserving Unicode line separators inside
message text. Marker uniqueness is not a global semantic deduplication guarantee.

See [troubleshooting and safe recovery](docs/troubleshooting.md).

See the [connected migration guide](docs/connected-migration.md) for authentication,
CLI options, conflict resolution, recovery, manifests, and opt-in live tests.
Try [two invented conversations](examples/connected-synthetic.json) with their
[project map](examples/connected-project-map.json) before any real data.

## Offline Open WebUI files and project names

Enable **Open WebUI candidate** in the preview's export settings to include a
combined chat JSON, separate JSON files per mapped project, a project index with
names, and an import guide. These artifacts remain experimental until checked
against your installed target.

**Importing chat JSON files does not create Open WebUI folders.** For offline
imports, create the named folders first. The optional connected workflow above
can create approved missing folders through the API. To route offline imports
automatically, supply a separate map of canonical project IDs to existing, writable Open WebUI folder IDs in the advanced export settings
(or `--openwebui-folder-map` on the CLI). ChatGPT project IDs are not destination
folder IDs. A folder ID that is absent or inaccessible may be discarded by the
target, leaving chats outside folders.

For offline file imports on v0.13.4, use **Settings → Data Controls → Import
Chats**. Sidebar background import replaces the file's folder ID with no folder.
API responses and subsequent chat reads are authoritative; refresh the sidebar if
it has not yet displayed a correct assignment. See the
[v0.13.4 investigation and follow-up](docs/openwebui-v0.13.4-investigation.md).

Without a folder map, import one project JSON at a time and move that batch into
the matching named folder. Import the combined candidate **or** the separate files,
not both, because re-importing creates duplicates. Canonical project names and
metadata alone do not guarantee visible folders. Candidate chat history contains
user/assistant text only; omitted structural and other-role nodes remain intact in
the canonical archive and Markdown.

See [the import checklist](docs/openwebui-import.md) and
[Open WebUI's import documentation](https://docs.openwebui.com/features/chat-conversations/data-controls/import-export/).

## Quick start

Try the included synthetic example:

```sh
ctxsplice tests/fixtures/chatgpt-synthetic.json --dry-run
```

Create local artifacts using the example project mapping:

```sh
ctxsplice tests/fixtures/chatgpt-synthetic.json \
  --project-map examples/project-map.json \
  --write --output ./output
```

The output directory must be new and its parent must already exist. Existing
output directories are never overwritten.

For your own local export, preview it first:

```sh
ctxsplice /path/to/conversations.json --dry-run
# ZIP input is also accepted:
ctxsplice /path/to/export.zip --dry-run
```

For the offline command, dry run is the default. It writes nothing, even when
`--output` is supplied, and
prints aggregate counts for duplicates, exclusions, redactions, and unmapped chats.
Reports and errors omit source text, titles, paths, and raw identifiers.
Use `ctxsplice --help` for all options. Exit codes are `0` for success and `2` for
validation or I/O errors. Connected `migrate --dry-run` performs destination reads
only but initializes a private local manifest; it is documented separately above.

## Output files

| File | Contents |
| --- | --- |
| `canonical.json` | Versioned archive with every graph node, branch links, active node, timestamps, projects, and provenance |
| `markdown/*.md` | One document per conversation, including alternative branches and parent links |
| `report.json` | Migration counts, warnings, and compatibility status |
| `openwebui-candidate.json` | Experimental combined chat output |
| `openwebui/projects/*.json` | Experimental separate files for each mapped project |
| `openwebui/project-index.json` | Project names, corresponding files, and optional destination folder IDs |
| `openwebui/IMPORT-GUIDE.md` | Import instructions and compatibility limits |
| `openwebui/candidate-report.json` | Counts of omitted nodes/chats and explicit folder assignments |

The experimental destination also writes the canonical archive, Markdown, and
report. Provenance remains in the canonical archive. Project names are included in the
candidate metadata and project index; existing target folder IDs are included only
when an explicit folder map is supplied.

## Project mapping

Use `--project-map` to choose how conversations are organized. CtxSplice does not
infer project membership.

```json
{
  "projects": {
    "garden": "Example Garden"
  },
  "source_projects": {
    "source-garden": "garden"
  },
  "conversations": {
    "synthetic-chat-1": "garden"
  }
}
```

`projects` defines local project IDs and names. `source_projects` maps source
project IDs to those local IDs. `conversations` overrides routing for individual
source conversation IDs. An explicit `null` override leaves a conversation
unmapped. Unknown destination IDs fail validation.

Unmapped conversations are retained and counted. Mapping records organization in
the canonical archive; a project map alone does not create destination folders.
Connected migration uses those verified names to plan folder creation after approval.
Source associations are read from `project_id`, or from `conversation_template_id`
when it starts with `g-p-`. Custom GPT references beginning with `g-` are not
classified as projects. Conflicting project references fail validation. This field
handling remains provisional; missing associations stay unknown.

The studio groups conversations by exported source project reference and supports
project filtering, title search, and pagination. It does not limit the preview to
the first 100 conversations. When project names are absent, numbered labels such
as “Source project 01” are used rather than inferred names. Select a source project
to see its exported ID for explicit mapping. In advanced settings, **Load project
map** reads a local JSON mapping file; preview again to apply it. Mapped names
appear in both the project selector and conversation table. A source group split
across different destinations keeps its numbered selector label to avoid implying
one destination name. Mapping supplies destination names;
unmapped source associations remain preserved in `canonical.json`.

“No exported project association” means no link was found in the supported fields;
it does not establish that a chat was never associated with a project. Migration
reports distinguish source-linked conversations from destination-unmapped ones.

## Privacy controls

Default rules redact email-like strings, `sk-` tokens, and simple password, API key,
and token assignments in titles, message text, and project names.

Customize filtering with the [example policy](examples/privacy-policy.json):

```sh
ctxsplice /path/to/conversations.json \
  --privacy-policy examples/privacy-policy.json --dry-run
```

- `patterns` supplies regular expressions and **replaces the default patterns**.
- `exclude_conversations` excludes whole conversations by source ID.
- `exclude_projects` excludes whole source projects by source project ID.

Exclusions run before deduplication. Use trusted local regex configuration;
poorly designed expressions can be slow.

**Redaction does not guarantee anonymization.** Source and project IDs, roles,
timestamps, branch IDs, and provenance are retained and may identify people.
Input hashes can link records to original data. Review every output before sharing
or transferring it. Attachments are not migrated, although textual references may
remain. All bundled examples and fixtures are synthetic.

## Input handling and limits

ZIP archives up to **8 GiB** are accepted, including attachment-heavy ChatGPT
exports. Both layouts are accepted:

- A single `conversations.json`.
- Numbered files such as `conversations-000.json`, `conversations-001.json`, and so
  on. All parts must share a directory and form a consecutive sequence from 000.

Select the original ZIP to process all numbered parts together. A standalone JSON
selection processes only that file. Mixed single-file/numbered layouts, repeated
part numbers, multiple source directories, and gaps are rejected. The reader seeks
directly to conversation files; attachment members are never opened or decompressed.
The **combined** uncompressed conversation JSON (or standalone JSON input) is
limited to **256 MiB**. Up to 100,000 ZIP members are allowed. Member paths,
duplicates, symlinks, and encryption are checked throughout the archive; size and
compression-ratio checks apply to each selected JSON part. Numbered parts are read
in numeric order and deduplicated together. Provenance retains each part’s name,
SHA-256 hash, and record index within that part. Export manifests are not yet
validated, so the tool cannot detect a missing final part or establish that an
archive contains your complete history.
Duplicate JSON keys, non-finite numbers, dangling parent links, and cycles are rejected.

Unknown metadata and non-text content are not preserved. Keep an untouched original
export separately. Offline mode prepares local artifacts without connecting to
platform accounts. Connected mode requires authentication, a reviewed plan, and
explicit approval before destination writes.

On POSIX systems, new output files use permissions `0600` and directories `0700`.
Use a private output location. Interrupted writes may leave staging files or partial
output; see [security guidance](SECURITY.md).

## Deduplication

Deduplication is conservative and applies within one input bundle. Conversations
must agree on node IDs, graph structure, text, roles, timestamps, structural flags,
active node, source project, and target mapping. Titles and source conversation IDs
do not define identity; provenance is merged for duplicates.

Filtering runs after deduplication so different conversations are not merged when
redaction produces identical text. Output IDs derive from pre-redaction identity.
The same input and configuration produce deterministic artifacts. Existing target
history is not globally deduplicated. Connected migration separately verifies
records tracked in its preserved manifest and reconciles uncertain imports using
migration markers. Imports made outside CtxSplice or without that manifest are not
automatically detected; no global exactly-once guarantee is claimed.

## Development

```sh
python -m pip install -e '.[dev]'
python -m pytest
python -m build
```

CI checks Python 3.11–3.14, tests, package builds, and the CLI dry run.
See [Contributing](CONTRIBUTING.md) and the [architecture guide](docs/architecture.md)
for adapter contracts and development guidance. The [technical walkthrough](docs/technical-walkthrough.md) explains the code, data flow, connected migration, and recovery with synthetic examples and code excerpts.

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

## License

[MIT](LICENSE).
