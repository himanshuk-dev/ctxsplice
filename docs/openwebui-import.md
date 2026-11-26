# Import selected projects into Open WebUI

## Prepare the selection

1. Preview the ChatGPT export with your project-name map loaded.
2. Click **Select project-linked only**, or clear the selection and add individual
   projects using the source project filter and **Add filtered conversations**.
3. Check or uncheck individual conversations. The selection applies across pages;
   changing filters alone does not change the download scope.
4. Enable **Open WebUI candidate**. Review the selected count before downloading.

The downloaded canonical JSON, Markdown, and candidate files contain only selected
conversations. Project metadata is pruned to selected mapped projects. The report
separates selection counts from the aggregate counts of the full preview.

## Preserve project names

Chat JSON imports do not create folders. Creating a folder with the same *name*
is not enough to route chats automatically: target assignment uses its actual ID.
ChatGPT project IDs cannot be reused as Open WebUI folder IDs.

Choose one approach:

- **Manual batch assignment:** create a named destination folder for each project
  in `openwebui/project-index.json`. Import that project's JSON file, then move its
  imported batch into the matching folder using the controls supported by your
  installed version. Two projects may share a name but have different source IDs;
  keep them separate unless you explicitly want to merge them.
- **Existing folder-ID mapping:** create the destination folders first, then obtain
  their real IDs from your installed target's folder metadata. Supply a JSON map
  from canonical project IDs to those destination IDs in advanced export settings.
  Confirm that the signed-in importing user can write to each folder. Folder IDs
  not used by the selected chats are ignored; they never create folders.

Example using invented IDs:

```json
{
  "canonical-garden-project": "existing-target-folder-uuid"
}
```

The same mapping is supported by the CLI:

```sh
ctxsplice /path/to/export.zip \
  --project-map /path/to/project-map.json \
  --project-linked-only \
  --destination openwebui-candidate \
  --openwebui-folder-map /path/to/folder-map.json \
  --write --output ./selected-projects
```

## Validate before using real conversations

Candidate compatibility remains provisional. In a disposable instance running the
same version as your intended target, manually test a synthetic conversation with
alternative branches, one named folder, and the folder-ID map. Check the displayed
name, membership, branch navigation, persistence, and user isolation. Back up the
target and review redacted outputs before any separately authorized real import.
No imports or target folder creation are performed by CtxSplice.

Import either `openwebui-candidate.json` or the separate project chat files, never
both. Do not import the ZIP, canonical archive, or project index as chat JSON.
Repeated imports create duplicates. Separate project files omit selected chats
without mapped destination projects; those still appear in the combined candidate.
Candidates contain user/assistant text only. Structural/system/tool messages and
attachments are not imported; complete graph nodes remain in canonical JSON and
Markdown. No project instructions, knowledge bases, or memory settings are restored.

Reference: [Open WebUI import/export documentation](https://docs.openwebui.com/features/chat-conversations/data-controls/import-export/).
