# Synthetic Open WebUI v0.13.4 import cases

All IDs, titles, timestamps, and text are invented. These files were written from
scratch; they are not anonymized personal exports or copies of account metadata.

- `candidate-envelope.json`: minimal CtxSplice native-style envelope with explicit
  `folder_id`, one user prompt, two alternative assistant replies, current reply B.
- `native-envelope.json`: the same chat/routing with additional native export
  bookkeeping fields. The published Settings importer accepts **both** envelopes.
- `legacy-inner-chat.json`: missing the native `chat` wrapper. The Settings legacy
  branch clears `folder_id`. This demonstrates a genuinely failing format and its
  minimal successful correction: wrap the chat and place `folder_id` outside it.
  **The originally reported CtxSplice file already had that correct wrapper.**

The sidebar importer clears the file's folder ID for both wrapper formats when
importing outside a folder. It uses the drop-target ID when dropping into a folder.
These cases do not reproduce a difference between candidate and native envelopes
through the published v0.13.4 Settings importer; the reported installed behavior
still requires reproduction on that specific disposable build.

`test_actual_v0134_settings_and_sidebar_importers_with_synthetic_formats` executes
actual supplied upstream functions with a captured import API (no target calls).
See `docs/openwebui-v0.13.4-investigation.md` for source URLs and how to run it.
