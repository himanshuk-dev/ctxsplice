"""Build the static GitHub Pages showcase from allowlisted public documentation.

Run: python -m pip install -r website/requirements.txt
     python scripts/build_site.py
No application data, credentials, or migration state are read by this build.
"""
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
from urllib.parse import unquote, urlsplit

import markdown

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / '_site'
REPO = 'https://github.com/himanshuk-dev/ctxsplice/blob/main/'
PAGES = {
    'technical-walkthrough': ('Technical walkthrough', 'Follow the CtxSplice code and data flow, from canonical conversation graphs to approved Open WebUI migration.'),
    'connected-migration': ('Connected migration', 'Connect Open WebUI with an API key, review a plan, migrate selected conversations, and recover from uncertain outcomes.'),
    'compatibility': ('Compatibility', 'Tested Open WebUI capabilities, provisional ChatGPT export support, and current preservation limits.'),
    'architecture': ('Architecture', 'Canonical models, adapter contracts, local Studio, and the connected migration engine.'),
    'troubleshooting': ('Troubleshooting', 'Resolve folder conflicts, inspect verification failures, and safely resume or audit tracked migrations.'),
    'openwebui-import': ('Offline import guide', 'Prepare and review CtxSplice candidate files for an offline Open WebUI import.'),
}


def doc_link(match):
    """Translate repository-relative Markdown links into site or GitHub links."""
    attr, href = match.group(1), match.group(2)
    parts = urlsplit(href)
    if parts.scheme or parts.netloc or href.startswith('#'):
        return match.group(0)
    resolved = (ROOT / 'docs' / unquote(parts.path)).resolve()
    try:
        relative = resolved.relative_to(ROOT).as_posix()
    except ValueError:
        raise ValueError('Documentation link leaves the repository') from None
    fragment = '#' + parts.fragment if parts.fragment else ''
    if relative == 'README.md' and not fragment:
        target = './'
    elif relative.startswith('docs/') and Path(relative).stem in PAGES and relative.endswith('.md'):
        target = Path(relative).stem + '.html' + fragment
    else:
        target = REPO + relative + fragment
    return f'{attr}="{escape(target, quote=True)}"'


def render_document(slug, title, description):
    source = ROOT / 'docs' / (slug + '.md')
    md = markdown.Markdown(extensions=['fenced_code', 'tables', 'toc', 'sane_lists'], extension_configs={'toc': {'toc_depth': '2-3'}})
    content = md.convert(source.read_text(encoding='utf-8'))
    content = re.sub(r'(href|src)="([^"]+)"', doc_link, content)
    navigation = ''.join(f'<a href="{key}.html"' + (' aria-current="page"' if key == slug else '') + f'>{escape(value[0])}</a>' for key, value in PAGES.items())
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="{escape(description, quote=True)}"><meta name="theme-color" content="#132a29"><title>{escape(title)} — CtxSplice</title><link rel="icon" href="assets/mark.svg" type="image/svg+xml"><link rel="stylesheet" href="assets/site.css"><script src="assets/site.js" defer></script></head>
<body class="doc-body"><a class="skip" href="#main">Skip to content</a><header class="site-header"><a class="brand" href="./" aria-label="CtxSplice home"><img src="assets/mark.svg" width="30" height="30" alt="">ctxsplice<span>.</span></a><nav aria-label="Main"><a href="./#how-it-works">How it works</a><a href="technical-walkthrough.html">Walkthrough</a><a class="repo-link" href="{REPO.removesuffix('blob/main/')}">GitHub</a></nav></header>
<div class="doc-layout"><aside class="doc-sidebar" aria-label="Documentation navigation"><div><nav class="doc-nav" aria-label="Guides">{navigation}</nav><details open><summary>ON THIS PAGE</summary><nav class="doc-toc" aria-label="Table of contents">{md.toc}</nav></details></div></aside><main id="main" class="doc-content"><div class="doc-source"><span>CTXSPLICE / DOCUMENTATION</span><a href="{REPO}docs/{slug}.md">View Markdown source</a></div><div class="doc-banner">Run CtxSplice locally to process archives or connect a destination. This documentation site does not accept files or credentials.</div>{content}<div class="doc-end"><a href="./#start">Install and launch Studio</a><a href="https://github.com/himanshuk-dev/ctxsplice/issues">Report an issue</a></div></main></div><footer class="wrap footer doc-footer"><a class="brand" href="./">ctxsplice<span>.</span></a><p>Open source · MIT licensed · Local first</p></footer><div id="copy-status" role="status" class="sr-only" aria-live="polite"></div></body></html>'''


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links, self.h1s = set(), [], 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            if attrs['id'] in self.ids:
                raise ValueError(f'Duplicate HTML ID: {attrs["id"]}')
            self.ids.add(attrs['id'])
        if tag == 'h1':
            self.h1s += 1
        for key in ('href', 'src'):
            if key in attrs:
                self.links.append(attrs[key])


def validate():
    """Catch broken local files/fragments, duplicate IDs and missing page titles."""
    parsed = {}
    for path in OUTPUT.glob('*.html'):
        parser = PageParser()
        text = path.read_text(encoding='utf-8')
        parser.feed(text)
        if parser.h1s != 1 or '<title>' not in text or 'name="description"' not in text:
            raise ValueError(f'Missing or invalid page metadata: {path.name}')
        if '/Users/' in text or '__SESSION_TOKEN__' in text:
            raise ValueError(f'Unexpected local/runtime content: {path.name}')
        parsed[path.resolve()] = parser
    for path, parser in parsed.items():
        for href in parser.links:
            parts = urlsplit(href)
            if parts.scheme or parts.netloc:
                continue
            target = (path.parent / unquote(parts.path)).resolve() if parts.path else path
            if target.is_dir():
                target /= 'index.html'
            if not target.is_file():
                raise ValueError(f'Broken link in {path.name}: {href}')
            if parts.fragment and target in parsed and unquote(parts.fragment) not in parsed[target].ids:
                raise ValueError(f'Broken fragment in {path.name}: {href}')
    print(f'Built and checked {len(parsed)} HTML pages: local assets, links, anchors, IDs and metadata')


def main():
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    OUTPUT.mkdir()
    shutil.copytree(ROOT / 'website/assets', OUTPUT / 'assets')
    shutil.copyfile(ROOT / 'docs/images/studio-desktop.jpg', OUTPUT / 'assets/studio-desktop.jpg')
    shutil.copyfile(ROOT / 'website/index.html', OUTPUT / 'index.html')
    for slug, (title, description) in PAGES.items():
        (OUTPUT / (slug + '.html')).write_text(render_document(slug, title, description), encoding='utf-8')
    (OUTPUT / '.nojekyll').touch()
    validate()


if __name__ == '__main__':
    main()
