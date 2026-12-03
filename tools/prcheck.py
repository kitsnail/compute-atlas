"""PR 规则机械检查(AGENTS「PR」):署名行、Closes/No-issue、正文四段。返回错误字符串列表。"""
import re
import tomllib

from pages import HEADER

ATTRIBUTION = re.compile(r"^\W*(Co-Authored-By:|Generated with)", re.I | re.M)
CLOSES = re.compile(r"\b(Closes|Fixes) #\d+")
REFS = re.compile(r"\bRefs #\d+")
NO_ISSUE = re.compile(r"No-issue: \S")
SECTIONS = ["动机与关联 issue", "范围", "验证", "一致性检查"]
NEEDS_CLOSES = ("content/", "docs/decisions.md")
# Conventional Commits 类型,加上本项目分支用的任务类型(AGENTS「标签」)
TYPES = ("feat", "fix", "docs", "style", "refactor", "perf", "test", "build", "ci", "chore")
BRANCH_TYPES = TYPES + ("content", "infra", "decision", "evidence", "erratum")
TITLE = re.compile(rf"^(?:{'|'.join(TYPES)})(?:\([^)]+\))?!?: \S")
SLUG = r"[a-z][a-z0-9-]*"
CLOSE_NUMS = re.compile(r"\b(?:Closes|Fixes|Refs) #(\d+)")


def check_branch(branch, body):
    """带 Closes #N:<类型>/<N>-<slug> 且 N 在 Closes 里;否则 <类型>/<slug>。"""
    types = "|".join(BRANCH_TYPES)
    nums = set(CLOSE_NUMS.findall(body))
    if nums:
        m = re.fullmatch(rf"(?:{types})/(\d+)-{SLUG}", branch)
        if not m or m.group(1) not in nums:
            return [f"分支名 {branch} 须为 <类型>/<N>-<slug>,N 取自 Closes({', '.join('#' + n for n in sorted(nums))})"]
    elif not re.fullmatch(rf"(?:{types})/{SLUG}", branch):
        return [f"分支名 {branch} 须为 <类型>/<slug>(无关联 issue 时不带编号)"]
    return []


def check(body, files, messages, branch=None, title=None, publish=False):
    """publish=True 表示本 PR 把页面改为 reviewed(发布页 PR 必须用 Closes)。"""
    errs = []
    if title is not None and not TITLE.match(title):
        errs.append(f"PR 标题须符合 Conventional Commits(<类型>(范围): 说明):{title!r}")
    if branch is not None:
        errs += check_branch(branch, body)
    if ATTRIBUTION.search(body):
        errs.append("PR 正文含署名行(Co-Authored-By / Generated with),署名只用 kitsnail")
    for m in messages:
        if ATTRIBUTION.search(m):
            errs.append("提交信息含署名行(Co-Authored-By / Generated with),署名只用 kitsnail")
            break
    closes = bool(CLOSES.search(body))
    refs = bool(REFS.search(body))
    needs = any(f.startswith(NEEDS_CLOSES) for f in files)
    decisions = any(f.startswith("docs/decisions.md") for f in files)
    if not closes and not refs and not NO_ISSUE.search(body):
        errs.append('PR 正文须含 "Closes #N"、"Refs #N" 或 "No-issue: 原因"')
    elif not closes and needs and not refs:
        errs.append('内容页与决策 PR 须写 "Closes #N"(草稿用 "Refs #N"),不能用 No-issue')
    elif not closes and (publish or decisions):
        errs.append('发布页与决策 PR 须写 "Closes #N"(内容草稿用 "Refs #N")')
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
