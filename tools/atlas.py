"""唯一入口:python3 -I tools/atlas.py <test|check|build|evidence|verify-live|pr-check|publishes|issue-check>(D-007)。"""
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import build as build_mod  # noqa: E402
import evidence as evidence_mod  # noqa: E402
import guards  # noqa: E402
import pages as pages_mod  # noqa: E402
import issuecheck  # noqa: E402
import prcheck  # noqa: E402


def load():
    return pages_mod.load(ROOT / "content")


def cmd_test(_args):
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern="test_*.py")
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


def cmd_check(_args):
    pages, errs = load()
    errs += guards.check_pages(pages)
    errs += evidence_mod.check(pages, ROOT / "evidence")
    agents = ROOT / "AGENTS.md"
    if agents.is_file():
        errs += guards.commands(agents.read_text(encoding="utf-8"), COMMANDS)
    for e in errs:
        print(f"FAIL {e}")
    if errs:
        return 1
    print(f"ok: {len(pages)} 页,{sum(p.published for p in pages.values())} 已发布")
    return 0


def cmd_build(args):
    out = ROOT / "public"
    if args[:1] == ["--out"] and len(args) == 2:
        out = Path(args[1])
    elif args:
        print("用法: build [--out DIR]")
        return 2
    pages, errs = load()
    if errs:
        for e in errs:
            print(f"FAIL {e}")
        return 1
    build_mod.build(pages, ROOT / "site", out)
    print(f"built: {out}")
    return 0


EVIDENCE_USAGE = "用法: evidence check|todo|fetch URL|excerpt FILE TEXT|verify"


def cmd_evidence(args):
    if not args:
        print(EVIDENCE_USAGE)
        return 2
    sub, rest = args[0], args[1:]
    if sub == "check" and not rest:
        return cmd_check([])
    if sub == "todo" and not rest:
        rows = evidence_mod.todo(ROOT / "evidence")
        for page, cid, state in rows:
            print(f"{page}\t{cid}\t{state}")
        if not rows:
            print("ok: 论断全部 supported")
        return 0
    if sub == "fetch" and len(rest) == 1:
        cache = ROOT / ".cache" / "evidence"
        dest = evidence_mod.cache_file(cache, rest[0])
        status, _data, digest = evidence_mod.fetch_url(rest[0], dest)
        print(f"{status} sha256 {digest}")
        print(f"cache: {dest.relative_to(ROOT)}")
        return 0 if status == 200 else 1
    if sub == "excerpt" and len(rest) == 2:
        hit = evidence_mod.excerpt(rest[0], rest[1])
        if hit is None:
            print("未找到摘录")
            return 1
        print(hit)
        return 0
    if sub == "verify" and not rest:
        errs = evidence_mod.verify(ROOT / "evidence", ROOT / ".cache" / "evidence")
        for e in errs:
            print(f"FAIL {e}")
        if errs:
            return 1
        print("ok: 摘录与哈希一致")
        return 0
    print(EVIDENCE_USAGE)
    return 2


def fetch(url):
    """直连(不走代理),自有 UA(默认 Python-urllib 会被 Cloudflare 拦成 403)。返回 (状态码, 字节数)。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"User-Agent": "compute-atlas-verify/1"})
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, len(r.read())
    except urllib.error.HTTPError as e:
        return e.code, len(e.read())


VERIFY_LIVE_USAGE = "用法: verify-live URL [--wait SECONDS] [--expect FILE]"
POLL_SECONDS = 5


def cmd_verify_live(args, fetcher=fetch, sleep=time.sleep):
    """合并后核对线上。--wait 轮询到 200(部署滞后);--expect 比对字节数与本地产物。"""
    opts = {"--wait": "0", "--expect": None}
    pos = []
    it = iter(args)
    for a in it:
        if a in opts:
            val = next(it, None)
            if val is None:
                print(VERIFY_LIVE_USAGE)
                return 2
            opts[a] = val
        else:
            pos.append(a)
    if len(pos) != 1 or not opts["--wait"].isdigit():
        print(VERIFY_LIVE_USAGE)
        return 2
    url = pos[0]
    want = Path(opts["--expect"]).stat().st_size if opts["--expect"] is not None else None

    def ready(status, size):
        if status != 200 or size <= 0:
            return False
        return want is None or size == want

    tries = int(opts["--wait"]) // POLL_SECONDS + 1
    for i in range(tries):
        status, size = fetcher(url)
        if ready(status, size) or i == tries - 1:
            break
        sleep(POLL_SECONDS)
    print(f"{status} {size} bytes")
    if not ready(status, size):
        if want is not None and status == 200:
            print(f"大小不一致:线上 {size},本地 {want}")
        return 1
    if want is not None:
        print(f"与 {opts['--expect']} 一致")
    return 0


PR_CHECK_USAGE = ("用法: pr-check --body-file F --files-file F --messages-file F "
                  "[--branch B] [--title T] [--publish yes|no]")


def cmd_pr_check(args):
    """CI 用:检查 PR 正文、改动文件列表、提交信息、分支名与标题是否符合 AGENTS「PR」规则。"""
    need = {"--body-file", "--files-file", "--messages-file"}
    opts = dict(zip(args[::2], args[1::2]))
    if len(args) % 2 or len(opts) != len(args) // 2 or not need <= set(opts) \
            or set(opts) - need - {"--branch", "--title", "--publish"}:
        print(PR_CHECK_USAGE)
        return 2
    read = lambda k: Path(opts[k]).read_text(encoding="utf-8")
    errs = prcheck.check(read("--body-file"), read("--files-file").split(), [read("--messages-file")],
                         branch=opts.get("--branch"), title=opts.get("--title"),
                         publish=opts.get("--publish") == "yes")
    for e in errs:
        print(f"FAIL {e}")
    if not errs:
        print("ok: PR 规则检查通过")
    return 1 if errs else 0


def _git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    return r.stdout if r.returncode == 0 else None


def cmd_publishes(args):
    """CI 用:列出相对 BASE_REF 把 status 改为 reviewed 的页面,每行一个;没有则无输出。"""
    if len(args) != 1:
        print("用法: publishes BASE_REF")
        return 2
    changed = _git("diff", "--name-only", "--diff-filter=d", f"{args[0]}...HEAD", "--", "content")
    if changed is None:
        print(f"无法比较 {args[0]}...HEAD")
        return 2
    head, base = {}, {}
    for f in changed.split():
        name = Path(f).stem
        if not f.endswith(".html") or name.startswith("_"):
            continue
        head[name] = (ROOT / f).read_text(encoding="utf-8")
        base[name] = _git("show", f"{args[0]}:{f}") or ""
    for name in prcheck.publishes(base, head):
        print(name)
    return 0


ISSUE_CHECK_USAGE = "用法: issue-check --body-file F --labels A,B"


def cmd_issue_check(args):
    """CI 用:检查 issue 的标签与依赖段是否符合 AGENTS「工作流」规则。"""
    opts = dict(zip(args[::2], args[1::2]))
    if len(args) % 2 or set(opts) != {"--body-file", "--labels"} or len(opts) != len(args) // 2:
        print(ISSUE_CHECK_USAGE)
        return 2
    body = Path(opts["--body-file"]).read_text(encoding="utf-8")
    errs = issuecheck.check(body, [l for l in opts["--labels"].split(",") if l])
    for e in errs:
        print(f"FAIL {e}")
    if not errs:
        print("ok: issue 规则检查通过")
    return 1 if errs else 0


COMMANDS = {"test": cmd_test, "check": cmd_check, "build": cmd_build,
            "evidence": cmd_evidence, "verify-live": cmd_verify_live, "pr-check": cmd_pr_check, "publishes": cmd_publishes,
            "issue-check": cmd_issue_check}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print(f"用法: atlas.py <{'|'.join(COMMANDS)}>")
        return 2
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
