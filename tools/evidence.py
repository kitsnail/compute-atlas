"""证据层:取证、摘录、核对与校验(D-006)。原文只落 gitignore 的 `.cache/`。"""
import hashlib
import html
import re
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

from guards import footer_links, premise_claims
from pages import Page

SOURCE_KEYS = ("id", "url", "version", "fetched", "sha256")
HEX64 = re.compile(r"[0-9a-f]{64}")
CLAIM_KEYS = ("id", "text", "kind", "source", "quote", "verified")
KINDS = ("official", "measured", "secondary")
VERIFIED = ("supported", "partial", "unsupported", "pending")
CHECKED_BY = re.compile(r"语义核对 #\d+")
CHECKED = ("supported", "partial")  # 语义核对写入过的取值,须带核对记录(AGENTS 语义核对)


def _blank(v):
    return not isinstance(v, str) or not v.strip()


def quote_sha(quote):
    """引文规范化(合并空白)后的 sha256,与核对时记录的 checked_quote_sha 比对。"""
    return hashlib.sha256(re.sub(r"\s+", " ", quote).strip().encode("utf-8")).hexdigest()


# ---- 取证:直连抓取,原文落缓存,返回哈希供记录 ----

UA = "compute-atlas-evidence/1"


ARTICLE = re.compile(rb"<article\b.*?</article>", re.S)


def content_digest(url, data):
    """来源哈希的口径:arXiv HTML 只取 <article> 正文(外层站点外壳随 arXiv 部署变化),其余取整文档。"""
    if url.startswith("https://arxiv.org/html/"):
        m = ARTICLE.search(data)
        if m:
            return hashlib.sha256(m.group(0)).hexdigest()
    return hashlib.sha256(data).hexdigest()


def fetch_url(url, dest=None):
    """直连(不走代理),自有 UA。返回 (状态码, 字节, sha256);dest 非空时落盘。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with opener.open(req, timeout=30) as r:
            status, data = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, data = e.code, e.read()
    digest = content_digest(url, data)
    if dest is not None:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return status, data, digest


def cache_file(cache_dir, url):
    """同一 URL 固定落同一个缓存文件,重抓覆盖。"""
    return Path(cache_dir) / (hashlib.sha256(url.encode()).hexdigest()[:16] + ".html")


# ---- 摘录:必须在原文里逐字命中(忽略行内标记与空白差异) ----

def plain(raw):
    """原文转可比文本:去标签、解实体、还原 JSON 转义、合并空白。

    行内 `<a>`/`<code>` 会把句子劈开,GitHub 又把正文塞进 JSON(`\\u003c`、`\\n`),
    直接 find 会假阴性;比对前两边都归一。
    """
    raw = raw.replace("\\u003c", "<").replace("\\u003e", ">").replace("\\n", " ")
    raw = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


def excerpt(path, text):
    """在原文里定位摘录,命中返回上下文,未命中返回 None。"""
    body = plain(Path(path).read_text(encoding="utf-8", errors="replace"))
    q = re.sub(r"\s+", " ", text).strip()
    pos = body.find(q)
    if pos < 0:
        return None
    return body[max(0, pos - 60):pos + len(q) + 60]


# ---- 核对:重抓并与记录的哈希、摘录比对 ----

def verify(evidence_dir, cache_dir):
    errs = []
    fetched = {}
    for f in sorted(Path(evidence_dir).glob("*.toml")):
        try:
            data = tomllib.loads(f.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as e:
            errs.append(f"evidence/{f.stem}: 不是合法 TOML:{e}")
            continue
        sources = {s.get("id"): s for s in data.get("source", [])}
        for c in data.get("claim", []):
            s = sources.get(c.get("source"))
            if not s or _blank(s.get("url")):
                continue
            url = s["url"]
            name = f"evidence/{f.stem}#{c.get('id', '?')}"
            if url not in fetched:
                fetched[url] = fetch_url(url, cache_file(cache_dir, url))
            status, raw, digest = fetched[url]
            if status != 200:
                errs.append(f"{name}: source 返回 {status}")
                continue
            want = s.get("sha256")
            if not _blank(want) and want != digest:
                errs.append(f"{name}: source 内容已变 {want} → {digest}")
            quote = c.get("quote")
            if not _blank(quote) and re.sub(r"\s+", " ", quote).strip() not in plain(
                    raw.decode("utf-8", errors="replace")):
                errs.append(f"{name}: 原文里已找不到摘录")
    return errs


def todo(directory):
    """还不是 supported 的论断:(页名, 论断 id, verified),按页名与 id 排序。"""
    out = []
    for f in sorted(Path(directory).glob("*.toml")):
        data = tomllib.loads(f.read_text(encoding="utf-8"))
        out += [(f.stem, c.get("id", "?"), c.get("verified")) for c in data.get("claim", [])
                if c.get("verified") != "supported"]
    return sorted(out)


def check_file(name, data, page, pages=None):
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
        elif not HEX64.fullmatch(s["sha256"]):
            errs.append(f"evidence/{name}: source {s['id']} 的 sha256 须为 64 位小写十六进制")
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
        used = c.get("used_by", [])
        if not isinstance(used, list) or not all(isinstance(u, str) for u in used):
            errs.append(f"evidence/{name}: claim {cid} 的 used_by 须为页名列表")
            used = []
        if used and c["verified"] != "supported":
            errs.append(f"evidence/{name}: claim {cid} 被页面依据({', '.join(used)}),verified 须为 supported")
        if c["verified"] in CHECKED:
            if _blank(c.get("checked_by")):
                errs.append(f"evidence/{name}: claim {cid} 为 {c['verified']},缺 checked_by(核对来源)")
            elif not CHECKED_BY.match(c["checked_by"]):
                errs.append(f"evidence/{name}: claim {cid} 的 checked_by 须以「语义核对 #N」开头(N 为 issue 号)")
            if c.get("checked_quote_sha") != quote_sha(c["quote"]):
                errs.append(f"evidence/{name}: claim {cid} 的引文与核对时不一致,须重新语义核对并更新 checked_quote_sha")
        if pages is not None:
            for u in used:
                if u not in pages:
                    errs.append(f"evidence/{name}: claim {cid} 的 used_by 指向不存在的页面 {u}")
        if page.published and c["verified"] == "pending":
            errs.append(f"evidence/{name}: 已发布页面不得有 pending 论断 {cid}")
    if page.published:
        urls = {s.get("url") for s in sources}
        footer = footer_links(page.body)
        for u in sorted(footer - urls):
            errs.append(f"{name}: 页脚链接不在证据 source 里 {u}")
        by_id = {s.get("id"): s.get("url") for s in sources}
        cited = {by_id.get(c.get("source")) for c in claims
                 if isinstance(c.get("used_by"), list) and page.name in c["used_by"]}
        for u in sorted(footer & urls - cited):
            errs.append(f"{name}: 页脚来源 {u} 没有被任何 used_by 登记了本页的论断引用")
        for u in sorted(cited - footer - {None}):
            errs.append(f"{name}: used_by 登记了本页的论断来自 {u},页脚却没有这个来源")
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
        errs += check_file(f.stem, data, page, pages)
        status = {c.get("id"): c.get("verified") for c in data.get("claim", [])}
        for cid in premise_claims(page):
            if status.get(cid) != "supported":
                errs.append(f"{page.name}: 推论前提引用的论断 {cid} 须在 evidence/{f.stem}.toml 中为 supported")
    for p in pages.values():
        if p.name not in names and premise_claims(p):
            errs.append(f"{p.name}: 推论前提引用了论断,但缺少 evidence/{p.name}.toml")
        if p.published and p.name not in names:
            errs.append(f"{p.name}: 已发布页面缺少 evidence/{p.name}.toml")
    return errs
