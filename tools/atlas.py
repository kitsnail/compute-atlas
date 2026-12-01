"""唯一入口:python3 -I tools/atlas.py <test|check|build|evidence|verify-live>(D-007)。"""
import sys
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


def load():
    return pages_mod.load(ROOT / "content")


def cmd_test(_args):
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern="test_*.py")
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


def cmd_check(_args):
    pages, errs = load()
    errs += guards.check_pages(pages)
    errs += evidence_mod.check(pages, ROOT / "evidence")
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


EVIDENCE_USAGE = "用法: evidence check|fetch URL|excerpt FILE TEXT|verify"


def cmd_evidence(args):
    if not args:
        print(EVIDENCE_USAGE)
        return 2
    sub, rest = args[0], args[1:]
    if sub == "check" and not rest:
        return cmd_check([])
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


def cmd_verify_live(args):
    if len(args) != 1:
        print("用法: verify-live URL")
        return 2
    status, size = fetch(args[0])
    print(f"{status} {size} bytes")
    return 0 if status == 200 and size > 0 else 1


COMMANDS = {"test": cmd_test, "check": cmd_check, "build": cmd_build,
            "evidence": cmd_evidence, "verify-live": cmd_verify_live}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print(f"用法: atlas.py <{'|'.join(COMMANDS)}>")
        return 2
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
