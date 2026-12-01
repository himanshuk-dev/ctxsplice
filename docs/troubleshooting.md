# Troubleshooting and safe recovery

Start with [connected migration](connected-migration.md) and the Studio Field guide.
Keep the original archive and private checkpoint. A new checkpoint is not a retry
mechanism: losing tracked state can create duplicates.

| Symptom | Safe action |
| --- | --- |
| Duplicate project/folder names | Choose the actual writable destination folder ID for each project; inspect both name and ID. Alternatively change the source map and preview again. CtxSplice never silently merges namesakes or renames target folders. |
| Source project numbers instead of names | Supply an explicit source-ID/project-name map. Exported references alone may not contain names. |
| Unknown chat with a destination ID | Generate a new plan with the same data/configuration/checkpoint. Readback must verify that ID and marker before `recover`; no automatic reimport occurs. |
| Unknown import without an ID | The planner streams the account export for its saved marker. Exactly one matching, verified record can recover; zero/multiple matches require review. |
| NUL-character mismatch on v0.13.4 | Only exact removal of U+0000 from supported message content is accepted and recorded as lossy `verified_with_transformations`. Canonical text and payload fingerprints remain original. Other differences still block. |
| Field-level mismatch | Inspect title, source/destination IDs, field path, types, hashes and lengths. Keep private reports private. Do not strip arbitrary content or reset state to make verification pass. |
| Interrupted migration or local restart | Confirm the old worker is stopped. Reconnect to the same account, restore the original archive, map, privacy settings and selection, then review the new skip/recover/import counts. The prior report is restored from the checkpoint on connection. |
| Stale lock | Confirm that no executor is active before removing only its stale sidecar lock. Never delete the checkpoint. No automatic lock clearing is performed. |
| Audit stopped at marker scan | Graph verification and marker clearance are separate. Check permissions/network and export limits; an incomplete scan does not establish zero duplicates. Download the audit report. |
| Unicode line separators in content | The supported export reader frames NDJSON with byte LF; U+0085/U+2028/U+2029 remain within content. No text sanitization is applied to make JSON framing work. |
| Export over a budget | Limits are 512 MiB total, 32 MiB per NDJSON object and 100,000 records. Do not blindly raise limits or reimport. Review destination export access/size and use controlled manual investigation. Selection does not reduce the account-wide export route's size. |
| HTTP 401/403 | Check the Open WebUI key, importing account permissions, endpoint restrictions and user-status feature. A connection test establishes read access, not write authorization. Never paste keys into issues. |
| Port already occupied | Stop the known existing Studio in its terminal or choose `ctxsplice-ui --port 8770`. Bind failures preserve the original socket error. |
| Git pull succeeds but UI is old | Reinstall using the same environment's `python -m pip install .`, then restart Studio and hard-refresh. An installed wheel does not automatically track the checkout. |

## Final acceptance

A migration report alone is not the independent marker audit. Run the read-only
audit against the same processed selection, download its report, and inspect both.
Check verified/unresolved counts, folder assignments, all transformation records,
marker completeness and uniqueness. A zero-import read-only rerun provides another
checkpoint consistency check but does not prove universal exactly-once behavior.

Do not describe a transformed or role-limited migration as completely lossless.
Historical row dates were omitted by earlier migrations. Attachment bytes, project
instructions, knowledge and memory settings are outside the current target contract.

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
