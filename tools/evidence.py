"""证据层校验(D-006):evidence/<页名>.toml。"""
import tomllib
from pathlib import Path

from guards import footer_links
from pages import Page

SOURCE_KEYS = ("id", "url", "version", "fetched")
CLAIM_KEYS = ("id", "text", "kind", "source", "quote", "verified")
KINDS = ("official", "measured", "secondary")
VERIFIED = ("supported", "unsupported", "pending")


def _blank(v):
    return not isinstance(v, str) or not v.strip()


def check_file(name, data, page):
    errs = []
    sources = data.get("source", [])
    claims = data.get("claim", [])
    ids = set()
    for s in sources:
        miss = [k for k in SOURCE_KEYS if _blank(s.get(k))]
        if miss:
            errs.append(f"evidence/{name}: source {s.get('id', '?')} 缺 {', '.join(miss)}")
        elif not s["url"].startswith("https://"):
            errs.append(f"evidence/{name}: source {s['id']} 的 url 须为 https")
        ids.add(s.get("id"))
    seen = set()
    for c in claims:
        miss = [k for k in CLAIM_KEYS if _blank(c.get(k))]
        cid = c.get("id", "?")
        if miss:
            errs.append(f"evidence/{name}: claim {cid} 缺 {', '.join(miss)}")
            continue
        if cid in seen:
            errs.append(f"evidence/{name}: claim id 重复 {cid}")
        seen.add(cid)
        if c["kind"] not in KINDS:
            errs.append(f"evidence/{name}: claim {cid} 的 kind 须为 {'/'.join(KINDS)}")
        if c["verified"] not in VERIFIED:
            errs.append(f"evidence/{name}: claim {cid} 的 verified 须为 {'/'.join(VERIFIED)}")
        if c["source"] not in ids:
            errs.append(f"evidence/{name}: claim {cid} 引用了不存在的 source {c['source']}")
        if page.published and c["verified"] == "pending":
            errs.append(f"evidence/{name}: 已发布页面不得有 pending 论断 {cid}")
    if page.published:
        urls = {s.get("url") for s in sources}
        for u in sorted(footer_links(page.body) - urls):
            errs.append(f"{name}: 页脚链接不在证据 source 里 {u}")
    return errs


def check(pages, evidence_dir):
    errs = []
    evidence_dir = Path(evidence_dir)
    files = sorted(evidence_dir.glob("*.toml")) if evidence_dir.is_dir() else []
    names = {f.stem for f in files}
    for f in files:
        # 证据可先于页面存在:页面未建时按 draft 校验格式(D-008,draft 不发布)。
        page = pages.get(f.stem) or Page(f.stem, "", "draft", "", "")
        try:
            data = tomllib.loads(f.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as e:
            errs.append(f"evidence/{f.stem}: 不是合法 TOML:{e}")
            continue
        errs += check_file(f.stem, data, page)
    for p in pages.values():
        if p.published and p.name not in names:
            errs.append(f"{p.name}: 已发布页面缺少 evidence/{p.name}.toml")
    return errs
