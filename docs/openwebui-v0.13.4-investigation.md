# Open WebUI v0.13.4 folder import investigation

## Follow-up: folder assignment confirmed

The user subsequently confirmed that the Settings request forwards the correct
folder ID, the backend returns it, and refreshing Open WebUI reveals the assigned
chat in its intended folder. The existing candidate format is correct; no native
bookkeeping-field rewrite is needed. Earlier unresolved statements below are a
historical record, superseded by this follow-up.

The separate [connected migration workflow](connected-migration.md) now adds
folder discovery, approved creation, import, manifests, and API verification.
It has synthetic mock-server coverage; its full live connected/restart acceptance
is separate from the user's completed offline-file import validation.


## Finding and current acceptance status

**No missing required JSON field has been demonstrated.** CtxSplice's original
native-style wrapper already contains `chat` and an outer `folder_id`. Executing
the published v0.13.4 Settings import function with the supplied synthetic candidate
and native export preserves the identical mapped folder ID in both cases.

Consequently, adding native bookkeeping fields is not an evidence-based fix for
the reported Settings-import discrepancy. The serialized adapter format has been
left intact. Automatic folder assignment on the user's disposable installed build
is **not yet accepted**; its observed behavior differs from the pinned public
source function. The disposable server was subsequently reached with curl, its
`/api/version` endpoint confirmed 0.13.4, and its served Settings JavaScript was
also executed against the invented regression files: it forwards both envelope
folder IDs. This document must not be read as a claim of successful live
folder assignment after a code fix.

The user confirmed both file imports used Settings → Data Controls → Import Chats.
A separate, proven sidebar issue therefore does **not** explain that observation.
The actual served frontend Settings handler matches the pinned source behavior.
The authenticated request/response and backend folder access check still need to
be examined on the disposable instance to establish the remaining cause.
No production HomeAI systems or personal conversation exports were accessed.

## Structural comparison

The two user-supplied test files were compared locally; their account identifiers
and content were not copied into this repository. The comparison found:

- Equal outer `folder_id` values and equal nested chat titles.
- Both have `chat.history.messages`, alternate replies, and a valid `currentId`.
- CtxSplice has `id`, `chat`, `folder_id`, and `meta` at the outer level.
- Native export additionally has `title`, `user_id`, `created_at`, `updated_at`,
  `share_id`, `archived`, `pinned`, `variables`, `tasks`, `summary`,
  `current_message_id`, and `context_usage`.
- Native messages include user attribution fields added by Open WebUI. The backend
  supplies importing-user attribution when it is absent; these fields are not a
  folder-routing requirement and must not be copied from another user's export.

Native and candidate history objects are not byte-identical because native export
adds attribution. Both retain the three node IDs and user/assistant branches.
The local actual-Settings-function check forwarded each file's own history intact.

## Version-pinned importer trace

All references are to the `v0.13.4` tag, not the moving default branch:

1. [`getImportOrigin`, src/lib/utils/index.ts](https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/utils/index.ts#L807)
   detects ChatGPT input by a `mapping` key. Neither native envelope has that key.
2. [`importChatsHandler`, Settings/DataControls.svelte](https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/components/chat/Settings/DataControls.svelte#L58)
   checks for `chat.chat`. For native envelopes it forwards `chat.chat`, metadata,
   variables, flags, outer `folder_id`, and optional timestamps. It does not require
   outer `title`, `user_id`, or a complete native database-row export. For a legacy
   bare chat, it sets the import form's folder ID to null.
3. [`importChatHandler`, layout/Sidebar.svelte](https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/components/layout/Sidebar.svelte#L646)
   replaces the file's folder ID with its `folderId` argument (null by default).
   Native bookkeeping fields cannot prevent this replacement.
4. [`importChats`, APIs/chats/index.ts](https://github.com/open-webui/open-webui/blob/v0.13.4/src/lib/apis/chats/index.ts#L171)
   posts `{chats: [...]}` to the backend import endpoint.
5. [`ChatImportForm`, models/chats.py](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/models/chats.py#L330)
   accepts `chat`, optional `folder_id`, metadata, flags, variables, current message,
   and timestamps. It does not require the extra native response fields.
6. [`Chats.import_chats`, models/chats.py](https://github.com/open-webui/open-webui/blob/v0.13.4/backend/open_webui/models/chats.py#L827)
   checks `has_folder_write_access` for supplied folder IDs and clears those that
   fail. `_chat_import_form_to_chat_model` generates a new chat UUID, carries the
   approved folder ID, and takes the title from nested `chat.title`.

The minimal required **shape** for this route is a native `chat` envelope with
`folder_id` at the outer level and a valid existing writable folder. CtxSplice
already emits this shape. Actual folder access still depends on the importing
user and target database; a JSON file alone cannot establish it.

## Regression fixtures

`tests/fixtures/openwebui-v0.13.4/` contains three invented, branch-preserving files:

| Fixture | Published Settings importer | Sidebar background importer |
| --- | --- | --- |
| `candidate-envelope.json` | Forwards explicit folder ID | Replaces it with null |
| `native-envelope.json` | Forwards the same folder ID | Replaces it with null |
| `legacy-inner-chat.json` | Clears folder ID (legacy fallback) | Not a native envelope |

The legacy case is a genuine failed format paired with the corrected wrapper; it
is **not** a reproduction of the user's original candidate, which was wrapped
correctly. Tests deliberately do not assert that adding outer title or user fields
fixes folder routing.

Unit tests verify exact minimal envelope output, explicit canonical-project mapping
only, branch/current-node preservation, ancestor reconnection, privacy redaction,
per-project output consistency, and nonmutation of canonical data. The local HTTP
preview/export test covers download selection and the same mapped candidate.

## Executing the actual upstream frontend functions

Default pytest runs require no network or target credentials. An opt-in integration
test executes the actual Settings and sidebar JavaScript function bodies from
locally supplied upstream source. Only the network API, storage token, sidebar
refresh, and notifications are stubbed. This checks the real import form construction;
it is **not** a browser/server/database persistence test. A second opt-in integration
test executes the actual minified Settings handler downloaded from the disposable
server, again with only its API call captured. Both are offline executions of
frontend code, not live imports.

Fetch the two public, pinned files into a temporary directory outside the repo:

```sh
mkdir -p /tmp/ctxsplice-openwebui-v0134
curl -fsSL https://raw.githubusercontent.com/open-webui/open-webui/v0.13.4/src/lib/components/chat/Settings/DataControls.svelte \
  -o /tmp/ctxsplice-openwebui-v0134/DataControls.svelte
curl -fsSL https://raw.githubusercontent.com/open-webui/open-webui/v0.13.4/src/lib/components/layout/Sidebar.svelte \
  -o /tmp/ctxsplice-openwebui-v0134/Sidebar.svelte
CTXSPLICE_OPENWEBUI_V0134_SOURCE=/tmp/ctxsplice-openwebui-v0134 \
  python -m pytest -q
```

Node.js is needed to execute these actual frontend function bodies. If the source
path or Node is absent, the optional upstream test is skipped. If supplied source
cannot be read or its expected function boundaries change, the test fails. No
upstream source is vendored into this package, and pytest never downloads it.

To also exercise the downloaded served Settings bundle, set
`CTXSPLICE_OPENWEBUI_V0134_SETTINGS_BUNDLE` to its local `.js` path. The test
locates the actual minified import handler and executes the same three fixtures.
It fails if the expected function cannot be located. The inspected disposable
bundle was `/_app/immutable/nodes/2.Dki0jDRo.js`; build asset names are not a stable
API and should not be assumed on other deployments.

The public source files inspected for this investigation had SHA-256 digests:

- `DataControls.svelte`: `7510abda003f11ef5eadfabbe8ffa747923d2e7bb4033ee7657b5308969bba8a`
- `Sidebar.svelte`: `33891041d2e08b3cf2aa6ee48b3f621a07e2b5156fd736c5ce2560babc19815a`

Browser-control discovery reported no connected browsers and “The browser access
host is unavailable.” Native Chrome control timed out. These session limitations
prevented authenticated import testing at this stage; they are not evidence of a
server or adapter failure. Python HTTP reads also failed with “No route to host,”
while curl successfully reached the same disposable server.

## Remaining disposable-instance check

Do this only on the explicitly identified disposable instance, with synthetic data:

1. Verify the running image version/digest and the frontend build served to the
   browser; a visible version string alone does not identify every asset.
2. Confirm the signed-in user can write to the existing synthetic folder.
3. Import each invented envelope through Settings/Data Controls while inspecting
   the `/api/v1/chats/import` request and response. Check `chats[0].folder_id` at
   the request boundary and `folder_id` in the returned chat record.
4. If absent in the request, inspect the actual served frontend handler/cache. If
   present in the request but absent in the response, inspect backend folder access
   and deployed source. If present in both, check sidebar display/refresh separately.
5. Retrieve the imported chat, navigate both replies, and verify current reply B.
   Repeat retrieval after a disposable-instance restart if persistence is in scope.

Do not record bearer tokens or unrelated account data in diagnostics. The current
offline export path performs no live imports or folder creation, and these tests do not access
or alter production HomeAI.

## Local validation results

Complete suite: **96 passed** on Python 3.14, with both optional upstream-source
and served-bundle integration tests enabled. The loopback HTTP tests required
execution permission to bind ephemeral local ports. No production or authenticated
Open WebUI endpoints were called by the test suite.

After the user reconnected the Chrome extension, browser discovery still returned
no connected browsers and “The browser access host is unavailable.” Authenticated
Settings import acceptance therefore remains blocked by the browser connection.
No commit, push, release publication, or production HomeAI access was performed.
