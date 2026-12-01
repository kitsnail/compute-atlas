"""构建:content/ + site/ → 产物目录。只发布 status=reviewed 的页面(D-008)。"""
import html
import shutil
import tomllib
from pathlib import Path

from pages import Page

TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{summary}">
<style>
{css}
</style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""

INDEX_BODY = '<h1>compute-atlas</h1>\n<p class="lede">AI 算力与 Kubernetes 生态的个人技术研究总结。</p>\n<ul class="index">\n{items}\n</ul>\n'


def render(page, css):
    return TEMPLATE.format(
        title=html.escape(page.title), summary=html.escape(page.summary, quote=True),
        css=css, body=page.body.strip("\n"))


def build(pages, site_dir, out):
    site_dir, out = Path(site_dir), Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    css_file = site_dir / "base.css"
    css = css_file.read_text(encoding="utf-8").strip() if css_file.exists() else ""
    published = [p for p in pages.values() if p.published]

    items = "\n".join(
        f'<li><a href="{p.name}">{html.escape(p.title)}</a><p>{html.escape(p.summary)}</p></li>'
        for p in published)
    index = Page("index", "compute-atlas", "reviewed", "AI 算力与 Kubernetes 生态的个人技术研究总结", INDEX_BODY.format(items=items))
    (out / "index.html").write_text(render(index, css), encoding="utf-8")
    missing = Page("404", "页面不存在", "reviewed", "没有找到这个页面", '<h1>页面不存在</h1>\n<p class="back"><a href="/">回到入口</a></p>\n')
    (out / "404.html").write_text(render(missing, css), encoding="utf-8")
    for p in published:
        (out / f"{p.name}.html").write_text(render(p, css), encoding="utf-8")

    headers = site_dir / "_headers"
    if headers.exists():
        shutil.copyfile(headers, out / "_headers")

    conf = site_dir / "site.toml"
    url = tomllib.loads(conf.read_text(encoding="utf-8")).get("url", "").rstrip("/") if conf.exists() else ""
    if url:
        locs = [f"{url}/"] + [f"{url}/{p.name}" for p in published]
        body = "\n".join(f"  <url><loc>{html.escape(u)}</loc></url>" for u in locs)
        (out / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}\n</urlset>\n',
            encoding="utf-8")
