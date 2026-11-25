# Contributing

Use synthetic data only. Never submit exports, credentials, account identifiers or
private infrastructure details in issues, fixtures or logs. Keep source/destination
schemas outside the processing pipeline and document supported shapes and losses.

Run `python -m pytest` and `python -m build` from an isolated Python environment.
Tests must cover graph preservation, malformed inputs, privacy, deterministic
outputs and adapter compatibility limits. Real platform validation must record
version and methodology without publishing private data. Do not promote a
provisional adapter to supported based on synthetic fixtures alone.

The repository is https://github.com/himanshuk-dev/ctxsplice. CI runs tests and
checks packaging; it never publishes packages. Trademark clearance and a release
process remain future work.
