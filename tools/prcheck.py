"""PR 规则机械检查(AGENTS「PR」):署名行、Closes/No-issue、正文四段。返回错误字符串列表。"""
import re
import tomllib

from pages import HEADER

ATTRIBUTION = re.compile(r"^\W*(Co-Authored-By:|Generated with)", re.I | re.M)
CLOSES = re.compile(r"\b(Closes|Fixes) #\d+")
NO_ISSUE = re.compile(r"No-issue: \S")
SECTIONS = ["动机与关联 issue", "范围", "验证", "一致性检查"]
NEEDS_CLOSES = ("content/", "docs/decisions.md")


def check(body, files, messages):
    errs = []
    if ATTRIBUTION.search(body):
        errs.append("PR 正文含署名行(Co-Authored-By / Generated with),署名只用 kitsnail")
    for m in messages:
        if ATTRIBUTION.search(m):
            errs.append("提交信息含署名行(Co-Authored-By / Generated with),署名只用 kitsnail")
            break
    closes = bool(CLOSES.search(body))
    if not closes and not NO_ISSUE.search(body):
        errs.append('PR 正文须含 "Closes #N" 或 "No-issue: 原因"')
    elif not closes and any(f.startswith(NEEDS_CLOSES) for f in files):
        errs.append('内容页与决策 PR 须写 "Closes #N",不能用 No-issue')
    for s in SECTIONS:
        if not re.search(rf"^##\s*{re.escape(s)}", body, re.M):
            errs.append(f'PR 正文缺少段落 "## {s}"')
    return errs


def status_of(text):
    """页面文件头里的 status;不是合法页面返回 None。"""
    m = HEADER.match(text or "")
    if not m:
        return None
    try:
        return tomllib.loads(m.group(1)).get("status")
    except tomllib.TOMLDecodeError:
        return None


def publishes(base, head):
    """本 PR 把 status 改为 reviewed 的页面名。base/head 是 {页名: 文件全文},新增页面在 base 里缺省。"""
    return sorted(n for n, t in head.items()
                  if status_of(t) == "reviewed" and status_of(base.get(n)) != "reviewed")
