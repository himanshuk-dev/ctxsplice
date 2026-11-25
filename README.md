# CtxSplice

A standalone, offline Python CLI for preparing AI conversation migrations.
Repository: [himanshuk-dev/ctxsplice](https://github.com/himanshuk-dev/ctxsplice).
Name screening is preliminary; trademark clearance has not been established.
Pre-alpha: **ChatGPT and Open WebUI compatibility is provisional and tested only
with synthetic data. No real export or installed target has been validated.**

This package has no dependency on HomeAI, no network client, no live import command,
and no automatic publication or commit behavior. It does not access accounts.

## Install and try

Requires Python 3.11 or later. From this directory:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
ctxsplice tests/fixtures/chatgpt-synthetic.json --dry-run
# Explicitly opt in to local artifact creation; output must not already exist.
ctxsplice tests/fixtures/chatgpt-synthetic.json \
  --project-map examples/project-map.json --write --output ./output
python -m pytest
python -m build
```

Without installation, `PYTHONPATH=src python3 -m ctxsplice ...` also works.
Dry run is the default, writes nothing (even with `--output`), and prints aggregate
counts and fixed warnings. Exit codes: 0 success, 2 validation or I/O error.
No source text, titles, paths, or raw identifiers appear in reports or errors.

## Outputs

* `canonical.json`: versioned canonical archive containing all graph nodes,
  structural roots, alternate branches, active node, timestamps and provenance.
* `markdown/*.md`: one document per conversation with every node and parent link.
* `report.json`: counts of duplicates, exclusions, redactions and unmapped chats.
* With `--destination openwebui-candidate`: `openwebui-candidate.json`, an
  **experimental candidate artifact**, not a supported import format. Markdown and
  canonical files still accompany it; project mappings remain canonical only.

New files use private permissions (0600) and directories 0700 on POSIX systems.
The CLI stages output, refuses existing destinations, and cleans failed writes.
An interrupted process may leave a staging directory or partial output; do not
use a shared or untrusted output parent. Outputs may contain sensitive data.

## Project mapping

No inferred project classification. Supply `--project-map examples/project-map.json`.
`projects` maps local project IDs to names. `source_projects` maps source project
IDs to local IDs. `conversations` overrides routing for individual source chat IDs.
An explicit JSON `null` leaves a chat unmapped, including when a source-project
mapping exists. Unknown target IDs fail validation. Unmapped chats are retained
and counted; no projects or folders are created in a target platform.
Source `project_id` parsing is provisional; absent fields remain unknown.

## Privacy

Default rules redact email-like strings, `sk-` tokens and simple password/API key/
token assignments in titles, message text and project names. Use `--privacy-policy`
to configure rules and exclusions; supplying `patterns` **replaces** defaults.
Exclusions match source conversation IDs or source project IDs before deduplication.
Regex rules are trusted local configuration: poorly designed patterns can be slow.

This is pattern redaction, not a complete privacy boundary. **Opaque source IDs,
project IDs, roles, timestamps, branch IDs and provenance are retained**, and may
identify people. Input hashes can link records to original data. Unsupported
metadata is not copied. Attachments are not migrated; their textual references
may remain. Keep original exports protected. Inspect every output before sharing
or moving it to another system. The included examples and fixtures are invented.

## Safety and scope

JSON reads are bounded at 32 MiB. ZIP files are never extracted: the reader selects
exactly one `conversations.json`, checks member paths, duplicates, symlinks,
encryption, compression ratio, member count and declared expansion size. Limits
are intentionally conservative. Duplicate JSON keys, non-finite numbers, dangling
parents and cycles fail closed. Unknown fields are ignored, not losslessly archived.
Keep an untouched original export separately; this tool is not a backup replacement.

Deduplication is deliberately conservative: identical node IDs, topology, text,
roles, timestamps, structural flags, active node, source project and target mapping
are required. Titles and source chat IDs do not define identity. Provenance is
merged at conversation and message level. Different node IDs are not considered
duplicates. Deduplication happens before redaction to avoid merging distinct
conversations whose sensitive text redacts to the same value. Output IDs are
SHA-256 digests of this pre-redaction identity, making repeated runs deterministic.
Deduplication covers one input bundle per run, not previous destination state.

See [architecture](docs/architecture.md), [compatibility](docs/compatibility.md),
[contributing](CONTRIBUTING.md) and [security](SECURITY.md). MIT licensed.
