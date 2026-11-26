# Security

This pre-alpha tool processes untrusted exports locally. Do not upload private
exports to issues or public services. No network access or platform credentials
are required. Use a private working directory and keep original exports protected.

Limits reduce archive and parsing risks but do not make arbitrary files harmless.
JSON nesting, total memory overhead, trusted regex configuration and filesystem
races are residual considerations. Avoid shared output parents and use OS resource
limits for adversarial workloads. There is no attachment extraction or execution.
Text privacy filtering cannot establish anonymization or remove every secret.

No public security contact is configured yet. Before publishing, maintainers must
configure a private disclosure channel. Do not file an issue containing exploit
payloads with private data, credentials or personal information.

## Local studio

`ctxsplice-ui` binds exclusively to IPv4 loopback (`127.0.0.1`). It validates the
Host and Origin headers and requires a random per-launch token for API access.
Static assets are bundled locally; a content security policy blocks external
scripts, frames, and connections. Request logs are disabled. Treat this as a
single-user local tool, not a hosted or multi-user service. Do not reverse-proxy
or expose it to other devices. Other processes under your OS account are trusted.

Uploads temporarily occupy a private temporary directory during parsing. Output
ZIPs, the processed canonical archive, and summaries are held in process memory; removing the file, making a
new preview, or stopping the server discards the previous prepared ZIP. Browser
memory and downloaded files follow normal browser/OS behavior. API uploads enforce
the same JSON and ZIP limits as the CLI. Large archives can still consume substantial
memory; custom regex rules are trusted local configuration.

Selected downloads use the cached processed archive. The export endpoint checks
that every requested conversation belongs to the active preview and rejects empty,
unknown, or duplicate selections. Files and project metadata are pruned to that
selection. The nested preview report contains only aggregate full-preview counts
and fixed warnings, not unselected conversation text. This does not establish
anonymization. Folder mappings are offline data; they grant no target access.
