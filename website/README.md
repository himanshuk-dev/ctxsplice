# Project website

The public CtxSplice showcase and documentation are static files hosted on GitHub
Pages. No archives, credentials, Python application API, or migration state are
served by this website. The local Studio remains the application.

## Build and preview

From the repository root, with a virtual environment active:

```sh
python -m pip install -r website/requirements.txt
python scripts/build_site.py
python -m http.server 8780 --bind 127.0.0.1 --directory _site
```

Open `http://127.0.0.1:8780`. The build validates local links, anchor fragments,
unique IDs, assets and page metadata. Generated `_site/` files are ignored by Git.

Edit `website/index.html` for the showcase and `website/assets/` for shared styles
and progressive enhancement. Update Markdown in `docs/` for the reading pages;
the build converts an explicit allowlist of documents. Repository source links
point to GitHub, and published guide links point to the generated HTML pages.
Documentation is never duplicated into a second hand-maintained HTML version.
The application has no dependency on the website's Markdown build dependency.

## Publishing

The `GitHub Pages` workflow builds on pull requests and relevant pushes to `main`.
Pull requests only build and validate. Pushes to `main` and manual workflow runs
also deploy through GitHub's Pages artifact flow. Enable **Settings → Pages →
Build and deployment → Source: GitHub Actions** once for the repository.

The build job uses read-only repository access. Only the deploy job requests
`pages: write` and `id-token: write`, and uses the `github-pages` environment.
The workflow uploads only `_site/`, never the repository or local export/state
folders. GitHub Pages serves documentation; it cannot run the local Python server.
