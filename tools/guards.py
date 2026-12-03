"""页面守卫:自包含、<main>、站内链接与锚点。每个函数返回错误字符串列表。"""
import re

FOOTER = re.compile(r"<footer\b.*?</footer>", re.S | re.I)
EXTERNAL_ATTR = re.compile(r"""\b(?:src|href)\s*=\s*["']?\s*(?:https?:)?//""", re.I)
EXTERNAL_URL = re.compile(r"""url\(\s*["']?\s*(?:https?:)?//""", re.I)
FOOTER_HREF = re.compile(r"""<a\b[^>]*\bhref\s*=\s*["']([^"']+)["']""", re.I)
HREF = re.compile(r"""\bhref\s*=\s*["']([^"']*)["']""", re.I)
ID = re.compile(r"""\bid\s*=\s*["']([^"']+)["']""", re.I)
FIGURE_OR_TABLE = re.compile(r"""<figure\b|class\s*=\s*["'][^"']*\btbl\b""", re.I)
INTERNAL_TERMS = re.compile(r"TODO|待补|待核对")


def footer_links(body):
    """页脚里的 https 链接,供证据守卫核对。"""
    return {u for f in FOOTER.findall(body) for u in FOOTER_HREF.findall(f) if u.startswith("https://")}


def selfcontained(page):
    errs = []
    footers = FOOTER.findall(page.body)
    rest = FOOTER.sub("", page.body)
    if re.search(r"<script\b", page.body, re.I):
        errs.append(f"{page.name}: 含 <script>")
    if re.search(r"<main\b", page.body, re.I):
        errs.append(f"{page.name}: 正文不写 <main>,模板统一包一层")
    if EXTERNAL_ATTR.search(rest) or EXTERNAL_URL.search(page.body) or re.search(r"@import", page.body):
        errs.append(f"{page.name}: 含外部资源(页脚来源链接除外)")
    for f in footers:
        if re.search(r"\bsrc\s*=", f, re.I):
            errs.append(f"{page.name}: 页脚不得含 src 资源")
        for href in FOOTER_HREF.findall(f):
            if re.match(r"(?:https?:)?//", href) and not href.startswith("https://"):
                errs.append(f"{page.name}: 页脚外链只能用 https:{href}")
    return errs


def links(pages):
    errs = []
    for page in pages.values():
        for href in HREF.findall(FOOTER.sub("", page.body)):
            if re.match(r"(?:[a-z][a-z0-9+.-]*:|//)", href, re.I):
                continue
            target, _, anchor = href.partition("#")
            tname = target[:-5] if target.endswith(".html") else target
            if tname == "":
                dest = page
            elif tname == "index" and not anchor:
                continue
            elif tname in pages:
                dest = pages[tname]
            else:
                errs.append(f"{page.name}: 链接指向未登记页面 {href}")
                continue
            if page.published and not dest.published:
                errs.append(f"{page.name}: 已发布页面链接到草稿 {href}")
            if anchor and anchor not in ID.findall(dest.body):
                errs.append(f"{page.name}: 锚点不存在 {href}")
    return errs


INFERENCE_BLOCK = re.compile(
    r"""<div\b[^>]*class\s*=\s*["'][^"']*\binference\b[^"']*["'][^>]*>(.*?)</div>""", re.S | re.I)
PARAGRAPH = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S | re.I)


def _text(fragment):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


# D-012 之前写成的页面,前提尚无「依据」登记;各页按 D-012 修订时从这里移除。
PREMISE_LEGACY = {"failure-recovery", "network-triage", "gpu-queueing"}
CODE = re.compile(r"<code\b[^>]*>(.*?)</code>", re.S | re.I)
UNVERIFIED = "未取证的假设"


def premise_claims(page):
    """各 inference 块「前提」段里用 <code> 标出的论断 id(D-012)。"""
    ids = []
    for block in INFERENCE_BLOCK.finditer(FOOTER.sub("", page.body)):
        for p in PARAGRAPH.finditer(block.group(1)):
            if _text(p.group(1)).startswith("前提"):
                ids += [_text(c) for c in CODE.findall(p.group(1))]
    return ids


def inference(page):
    """推论写作结构:推论段须在 inference 块内,块内须同时有前提与失效条件;
    前提须用 <code> 引用 supported 论断 id,或写明「未取证的假设」(D-012)。"""
    errs = []
    body = FOOTER.sub("", page.body)
    blocks = list(INFERENCE_BLOCK.finditer(body))
    spans = [(m.start(), m.end()) for m in blocks]
    for m in PARAGRAPH.finditer(body):
        if _text(m.group(1)).startswith("推论") and not any(a <= m.start() < b for a, b in spans):
            errs.append(f'{page.name}: 推论段须放在 class="callout inference" 块内')
    for block in blocks:
        paras = [_text(p.group(1)) for p in PARAGRAPH.finditer(block.group(1))]
        if not any(t.startswith("推论") for t in paras):
            errs.append(f"{page.name}: inference 块缺「推论」段")
        if not any(t.startswith("前提") for t in paras):
            errs.append(f"{page.name}: inference 块缺「前提」段")
        if not any(t.startswith("失效条件") for t in paras):
            errs.append(f"{page.name}: inference 块缺「失效条件」段")
        if page.name not in PREMISE_LEGACY:
            for p in PARAGRAPH.finditer(block.group(1)):
                if _text(p.group(1)).startswith("前提") and not (
                        CODE.search(p.group(1)) or UNVERIFIED in _text(p.group(1))):
                    errs.append(f"{page.name}: 前提须用 <code> 引用论断 id,或写明「{UNVERIFIED}」")
    return errs


def content(page):
    """已发布内容页须含结构图或表(AGENTS 写作约定);正文不得留内部用语。"""
    if not page.published:
        return []
    rest = FOOTER.sub("", page.body)
    errs = []
    if not FIGURE_OR_TABLE.search(rest):
        errs.append(f"{page.name}: 已发布页面须含结构图(figure)或表(tbl)")
    for term in sorted(set(INTERNAL_TERMS.findall(rest))):
        errs.append(f"{page.name}: 正文含内部用语 {term}")
    return errs


LISTED_COMMAND = re.compile(r"tools/atlas\.py ([a-z][a-z-]*)")


def commands(agents_text, names):
    """AGENTS「命令」代码块里列出的 atlas.py 子命令须与 COMMANDS 完全一致。"""
    m = re.search(r"^## 命令\n(.*?)^## ", agents_text, re.S | re.M)
    if not m:
        return ["AGENTS.md 缺少「## 命令」一节"]
    listed = set(LISTED_COMMAND.findall(m.group(1)))
    errs = [f"AGENTS「命令」没有列出子命令 {n}" for n in sorted(set(names) - listed)]
    errs += [f"AGENTS「命令」列出了不存在的子命令 {n}" for n in sorted(listed - set(names))]
    return errs


def check_pages(pages):
    errs = []
    for p in pages.values():
        errs += selfcontained(p) + content(p) + inference(p)
    return errs + links(pages)
