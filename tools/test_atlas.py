import contextlib
import hashlib
import http.server
import io
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

import atlas
import issuecheck
import build
import evidence
import guards
import pages as pages_mod
import prcheck
from pages import Page

HEAD = '<!--atlas\ntitle = "T"\nstatus = "{s}"\nsummary = "一句话"\n-->\n'


def page(name="a", body="<h1 id='x'>x</h1>", status="reviewed"):
    return Page(name, "T", status, "一句话", body)


class PagesTest(unittest.TestCase):
    def load(self, files):
        with tempfile.TemporaryDirectory() as d:
            for n, t in files.items():
                Path(d, n).write_text(t, encoding="utf-8")
            return pages_mod.load(d)

    def test_ok_and_template_skipped(self):
        pages, errs = self.load({"a.html": HEAD.format(s="draft") + "<p>x</p>", "_t.html": "x"})
        self.assertEqual(errs, [])
        self.assertEqual(list(pages), ["a"])
        self.assertFalse(pages["a"].published)

    def test_errors(self):
        for text in ["<p>x</p>", HEAD.format(s="bogus"), '<!--atlas\ntitle = "T"\n-->\n']:
            _, errs = self.load({"a.html": text})
            self.assertEqual(len(errs), 1, text)

    def test_subdir_template_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "_templates").mkdir()
            Path(d, "_templates", "page.html").write_text("x")
            Path(d, "a.html").write_text(HEAD.format(s="draft"))
            pages, errs = pages_mod.load(d)
            self.assertEqual(errs, [])
            self.assertEqual(list(pages), ["a"])

    def test_reserved_index(self):
        _, errs = self.load({"index.html": HEAD.format(s="draft")})
        self.assertEqual(len(errs), 1)


class GuardsTest(unittest.TestCase):
    def test_script_and_main(self):
        self.assertTrue(guards.selfcontained(page(body="<script>1</script>")))
        self.assertTrue(guards.selfcontained(page(body="<main>x</main>")))

    def test_external_resources(self):
        for b in ['<img src="https://x/y.png">', '<link href="//x/a.css">',
                  '<style>a{background:url(https://x/a)}</style>', '<a href="https://x">x</a>']:
            self.assertTrue(guards.selfcontained(page(body=b)), b)

    def test_footer_https_link_allowed(self):
        self.assertEqual(guards.selfcontained(page(body='<footer><a href="https://x/y">y</a></footer>')), [])
        self.assertTrue(guards.selfcontained(page(body='<footer><a href="http://x/y">y</a></footer>')))

    def test_links(self):
        a = page("a", '<a href="b.html#x">b</a>')
        b = page("b", "<h2 id='x'>x</h2>")
        self.assertEqual(guards.links({"a": a, "b": b}), [])
        self.assertTrue(guards.links({"a": page("a", '<a href="b.html#nope">b</a>'), "b": b}))
        self.assertTrue(guards.links({"a": page("a", '<a href="zz.html">z</a>')}))

    def test_content_needs_figure_or_table_when_published(self):
        self.assertTrue(guards.content(page(body="<p>x</p>")))
        self.assertEqual(guards.content(page(body='<figure class="fig"></figure>')), [])
        self.assertEqual(guards.content(page(body='<table class="tbl"></table>')), [])
        self.assertEqual(guards.content(page(body="<p>x</p>", status="draft")), [])

    def test_content_rejects_internal_terms_outside_footer(self):
        body = '<figure></figure><p>TODO 补</p><footer>待补</footer>'
        errs = guards.content(page(body=body))
        self.assertEqual(len(errs), 1)
        self.assertIn("TODO", errs[0])

    def test_inference_needs_block_and_three_parts(self):
        self.assertTrue(guards.inference(page(body="<p>推论:x</p>")))
        self.assertTrue(guards.inference(page(body='<div class="callout inference"><p>前提:y</p><p>失效条件:z</p></div>')))
        self.assertTrue(guards.inference(page(body='<div class="callout inference"><p>推论:x</p><p>失效条件:z</p></div>')))
        self.assertTrue(guards.inference(page(body='<div class="callout inference"><p>推论:x</p><p>前提:y</p></div>')))
        good = '<div class="callout inference"><p>推论:x</p><p>前提:<code>c1</code></p><p>失效条件:z</p></div>'
        self.assertEqual(guards.inference(page(body=good)), [])

    def test_inference_premise_needs_claim_or_unverified_mark(self):
        bare = '<div class="callout inference"><p>推论:x</p><p>前提:y</p><p>失效条件:z</p></div>'
        self.assertTrue(guards.inference(page(body=bare)))
        marked = '<div class="callout inference"><p>推论:x</p><p>前提:未取证的假设,y</p><p>失效条件:z</p></div>'
        self.assertEqual(guards.inference(page(body=marked)), [])
        self.assertEqual(guards.inference(page(name="network-triage", body=bare)), [])
        self.assertEqual(guards.premise_claims(page(body=marked.replace("未取证的假设", "<code>c2</code>"))), ["c2"])

    def test_published_links_to_draft(self):
        a = page("a", '<a href="b.html">b</a>')
        b = page("b", status="draft")
        self.assertTrue(guards.links({"a": a, "b": b}))
        a.status = "draft"
        self.assertEqual(guards.links({"a": a, "b": b}), [])


GOOD = {
    "source": [{"id": "s1", "url": "https://x/doc", "version": "v1", "fetched": "2026-12-01",
                "sha256": "a" * 64}],
    "claim": [{"id": "c1", "text": "t", "kind": "official", "source": "s1", "quote": "q", "verified": "supported",
                "checked_by": "语义核对 #1(测试)", "checked_quote_sha": evidence.quote_sha("q")}],
}


class EvidenceTest(unittest.TestCase):
    def test_arxiv_digest_ignores_site_chrome(self):
        u = "https://arxiv.org/html/1"
        a = b"<head>banner A</head><body><div>nav A</div><article class='x'>text</article></body>"
        b = b"<head>banner B</head><body><div>nav B</div><article class='x'>text</article></body>"
        c = b"<body><article class='x'>other</article></body>"
        self.assertEqual(evidence.content_digest(u, a), evidence.content_digest(u, b))
        self.assertNotEqual(evidence.content_digest(u, a), evidence.content_digest(u, c))
        # 非 arXiv HTML、或没有 <article> 的文档仍取整文档
        self.assertNotEqual(evidence.content_digest("https://x/doc", a), evidence.content_digest("https://x/doc", b))
        self.assertEqual(evidence.content_digest(u, b"no article"), hashlib.sha256(b"no article").hexdigest())

    def test_todo_lists_non_supported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "p.toml").write_text(
                '[[claim]]\nid="a"\nverified="supported"\n[[claim]]\nid="b"\nverified="partial"\n'
                '[[claim]]\nid="c"\nverified="pending"\n', encoding="utf-8")
            self.assertEqual(evidence.todo(d), [("p", "b", "partial"), ("p", "c", "pending")])

    def used(self, **kw):
        return {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], used_by=["a"], **kw)]}

    def test_good(self):
        p = page(body='<footer><a href="https://x/doc">d</a></footer>')
        self.assertEqual(evidence.check_file("a", self.used(), p), [])

    def test_footer_source_without_used_by_claim_is_rejected(self):
        p = page(body='<footer><a href="https://x/doc">d</a></footer>')
        errs = evidence.check_file("a", GOOD, p)
        self.assertEqual(len(errs), 1)
        self.assertIn("没有被任何 used_by", errs[0])

    def test_used_by_source_missing_from_footer_is_rejected(self):
        errs = evidence.check_file("a", self.used(), page(body="<footer></footer>"))
        self.assertEqual(len(errs), 1)
        self.assertIn("页脚却没有这个来源", errs[0])

    def test_used_by_other_page_does_not_count(self):
        data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], used_by=["b"])]}
        p = page(body='<footer><a href="https://x/doc">d</a></footer>')
        self.assertTrue(evidence.check_file("a", data, p))

    def test_source_hash_required_and_hex64(self):
        for bad in (None, "abc", "A" * 64):
            src = dict(GOOD["source"][0])
            if bad is None:
                del src["sha256"]
            else:
                src["sha256"] = bad
            self.assertTrue(evidence.check_file("a", {"source": [src], "claim": GOOD["claim"]}, page()), bad)

    def test_missing_field_and_bad_ref(self):
        data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], source="nope", quote="")]}
        self.assertTrue(evidence.check_file("a", data, page()))

    def test_pending_only_blocks_published(self):
        data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], verified="pending")]}
        self.assertTrue(evidence.check_file("a", data, page()))
        self.assertEqual(evidence.check_file("a", data, page(status="draft")), [])

    def test_footer_link_must_be_source(self):
        p = page(body='<footer><a href="https://other/z">z</a></footer>')
        self.assertTrue(evidence.check_file("a", GOOD, p))

    def test_checked_claim_needs_record_and_matching_quote_sha(self):
        def run(**kw):
            data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], **kw)]}
            return evidence.check_file("x", data, page("x"))
        self.assertEqual(run(), [])
        self.assertTrue(run(checked_by=""))
        self.assertTrue(run(checked_by=None))
        self.assertTrue(run(checked_by="测试"))
        self.assertTrue(run(checked_by="语义核对 #(无编号)"))
        self.assertTrue(run(quote="q 已改"))
        self.assertTrue(run(checked_quote_sha="0" * 64))
        unsup = dict(GOOD["claim"][0], verified="unsupported")
        unsup.pop("checked_by"); unsup.pop("checked_quote_sha")
        self.assertEqual(evidence.check_file("x", {"source": GOOD["source"], "claim": [unsup]}, page("x")), [])

    def test_partial_allowed_when_unused(self):
        data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], verified="partial")]}
        self.assertEqual(evidence.check_file("a", data, page(body="<p>无依据</p>")), [])

    def test_used_claim_must_be_supported(self):
        data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], verified="partial", used_by=["a"])]}
        self.assertTrue(evidence.check_file("a", data, page(), {"a": page()}))

    def test_used_by_must_name_existing_page(self):
        data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], used_by=["ghost"])]}
        self.assertTrue(evidence.check_file("a", data, page(), {"a": page()}))
        data["claim"][0]["used_by"] = ["a"]
        p = page(body='<footer><a href="https://x/doc">d</a></footer>')
        self.assertEqual(evidence.check_file("a", data, p, {"a": p}), [])

    def test_used_by_must_be_list_of_names(self):
        data = {"source": GOOD["source"], "claim": [dict(GOOD["claim"][0], used_by="a")]}
        self.assertTrue(evidence.check_file("a", data, page()))

    def test_evidence_may_precede_page_and_is_checked_as_draft(self):
        toml = (
            '[[source]]\nid = "s"\nurl = "https://example.org/x"\nversion = "v1"\nfetched = "2026-12-01"\n'
            'sha256 = "%s"\n'
            '[[claim]]\nid = "c"\ntext = "t"\nkind = "official"\nsource = "s"\nquote = "q"\nverified = "%s"\n'
            'checked_by = "语义核对 #1(测试)"\nchecked_quote_sha = "%s"\n'
        )
        with tempfile.TemporaryDirectory() as ok, tempfile.TemporaryDirectory() as bad:
            sha = evidence.quote_sha("q")
            (Path(ok) / "a.toml").write_text(toml % ("a" * 64, "supported", sha), encoding="utf-8")
            self.assertEqual(evidence.check({}, ok), [])
            (Path(bad) / "b.toml").write_text(toml % ("a" * 64, "maybe", sha), encoding="utf-8")
            self.assertTrue(evidence.check({}, bad))

    def test_inference_premise_claim_must_be_supported(self):
        toml = (
            '[[source]]\nid = "s"\nurl = "https://example.org/x"\nversion = "v1"\nfetched = "2026-12-01"\n'
            'sha256 = "%s"\n'
            '[[claim]]\nid = "c"\ntext = "t"\nkind = "official"\nsource = "s"\nquote = "q"\nverified = "pending"\n'
        ) % ("a" * 64)
        blk = '<div class="callout inference"><p>推论:x</p><p>前提:<code>%s</code></p><p>失效条件:z</p></div>'
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.toml").write_text(toml, encoding="utf-8")
            errs = evidence.check({"a": page(status="draft", body=blk % "c")}, d)
            self.assertTrue(any("须在" in e and "supported" in e for e in errs))
            errs = evidence.check({"a": page(status="draft", body=blk % "nope")}, d)
            self.assertTrue(any("nope" in e for e in errs))

    def test_published_needs_evidence_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(evidence.check({"a": page()}, d))
            self.assertEqual(evidence.check({"a": page(status="draft")}, d), [])


class EvidenceToolsTest(unittest.TestCase):
    def setUp(self):
        body = {"text": b"hello world, gang scheduling"}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/missing":
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body["text"])

            def log_message(self, *a):
                pass

        self.body = body
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_port}"

    def tearDown(self):
        self.srv.shutdown()

    def test_fetch_writes_cache_and_digest(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d, "x.html")
            status, data, digest = evidence.fetch_url(self.base + "/doc", dest)
            self.assertEqual(status, 200)
            self.assertEqual(data, self.body["text"])
            self.assertEqual(digest, hashlib.sha256(self.body["text"]).hexdigest())
            self.assertEqual(dest.read_bytes(), self.body["text"])
            self.assertEqual(evidence.fetch_url(self.base + "/missing", None)[0], 404)

    def test_excerpt_hits_or_misses(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "x.html")
            f.write_bytes(self.body["text"])
            self.assertIn("hello", evidence.excerpt(f, "hello"))
            self.assertIsNone(evidence.excerpt(f, "nope"))

    def test_excerpt_ignores_inline_markup_and_json_escapes(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "x.html")
            f.write_text('said "a <a href=/x>workload</a> is the unit of admission\\n'
                         'in Kueue"', encoding="utf-8")
            hit = evidence.excerpt(f, "a workload is the unit of admission in Kueue")
            self.assertIsNotNone(hit)
            self.assertIn("workload", hit)

    def test_verify_reports_drift_and_missing_quote(self):
        with tempfile.TemporaryDirectory() as d:
            ev = Path(d, "ev")
            ev.mkdir()
            digest = hashlib.sha256(self.body["text"]).hexdigest()
            (ev / "a.toml").write_text(
                '[[source]]\nid = "s"\nurl = "%s/doc"\nversion = "v"\nfetched = "2026-12-01"\nsha256 = "%s"\n'
                '[[claim]]\nid = "c"\ntext = "t"\nkind = "official"\nsource = "s"\nquote = "hello"\nverified = "supported"\n'
                % (self.base, digest), encoding="utf-8")
            self.assertEqual(evidence.verify(ev, Path(d, "cache")), [])
            self.body["text"] = b"goodbye world"
            errs = evidence.verify(ev, Path(d, "cache"))
            self.assertEqual(len(errs), 2, errs)


class BuildTest(unittest.TestCase):
    def test_draft_not_published_and_reproducible(self):
        pages = {"a": page("a"), "b": page("b", status="draft")}
        with tempfile.TemporaryDirectory() as d:
            site = Path(d, "site")
            site.mkdir()
            site.joinpath("site.toml").write_text('url = "https://e.com"\n')
            out1, out2 = Path(d, "o1"), Path(d, "o2")
            build.build(pages, site, out1)
            build.build(pages, site, out2)
            names = sorted(p.name for p in out1.iterdir())
            self.assertEqual(names, ["404.html", "a.html", "index.html", "sitemap.xml"])
            self.assertNotIn('href="b"', (out1 / "index.html").read_text())
            self.assertNotIn("/b<", (out1 / "sitemap.xml").read_text())
            self.assertIn("https://e.com/a<", (out1 / "sitemap.xml").read_text())
            for n in names:
                self.assertEqual((out1 / n).read_bytes(), (out2 / n).read_bytes())


class PrCheckTest(unittest.TestCase):
    BODY = ("## 动机与关联 issue\nCloses #1\n## 范围\nx\n## 验证\nx\n## 一致性检查\nx\n")

    def test_ok(self):
        self.assertEqual(self.check(), [])

    def test_attribution_lines_rejected_in_body_and_commits(self):
        for line in ["Co-Authored-By: X <x@y>", "🤖 Generated with [Tool](u)"]:
            self.assertTrue(self.check(body=self.BODY + line + "\n"), line)
            self.assertTrue(self.check(messages=["fix: x\n\n" + line]), line)

    def test_mentioning_phrase_mid_line_is_fine(self):
        self.assertEqual(self.check(body=self.BODY + "规则禁止 Co-Authored-By 与 Generated with 行\n"), [])

    def test_needs_issue_or_no_issue(self):
        body = self.BODY.replace("Closes #1", "无")
        self.assertTrue(self.check(body=body))
        self.assertEqual(self.check(body=body + "No-issue: 错别字\n"), [])

    def test_content_and_decisions_need_closes(self):
        body = self.BODY.replace("Closes #1", "No-issue: 小修")
        for f in ["content/a.html", "docs/decisions.md"]:
            self.assertTrue(self.check(body=body, files=[f]), f)
            self.assertEqual(self.check(files=[f]), [])

    def test_content_draft_may_reference_issue(self):
        body = self.BODY.replace("Closes #1", "Refs #1")
        self.assertEqual(self.check(body=body, files=["content/a.html"]), [])
        self.assertTrue(self.check(body=body, files=["content/a.html"], publish=True))
        self.assertEqual(self.check(files=["content/a.html"], publish=True), [])

    def test_content_cannot_use_no_issue(self):
        body = self.BODY.replace("Closes #1", "No-issue: 小修")
        self.assertTrue(self.check(body=body, files=["content/a.html"]))

    def test_decisions_need_closes_even_with_refs(self):
        self.assertTrue(self.check(body=self.BODY.replace("Closes #1", "Refs #1"),
                                  files=["docs/decisions.md"]))

    def test_branch_names(self):
        ok = [("ci/98-pr-check-branch", self.BODY.replace("#1", "#98")),
              ("content/74-publish-x", self.BODY.replace("#1", "#74")),
              ("content/159-draft-x", self.BODY.replace("Closes #1", "Refs #159")),
              ("chore/gitignore-claude", "No-issue: x\n" + self.BODY.replace("Closes #1", "无"))]
        for branch, body in ok:
            self.assertEqual(self.check(body=body, **{"branch": branch}), [], branch)
        bad = [("docs/no-cold-read-issues", self.BODY),          # 有 Closes 却没编号
               ("ci/97-x", self.BODY),                           # 编号与 Closes 不一致
               ("content/159-draft-x", self.BODY.replace("Closes #1", "Refs #160")),  # 编号与 Refs 不一致
               ("worktree-agent-a1", self.BODY),                 # 类型不对
               ("chore/12-x", "No-issue: x\n" + self.BODY.replace("Closes #1", "无")),  # 无 issue 不带编号
               ("Feat/1-X", self.BODY)]
        for branch, body in bad:
            self.assertTrue(self.check(body=body, branch=branch), branch)

    def test_title_conventional(self):
        for t in ["feat: x", "docs(evidence): 说明 (#1)", "fix!: x", "ci(pr): 中文"]:
            self.assertEqual(self.check(title=t), [], t)
        for t in ["添加功能", "Feat: x", "feat:x", "feat:", "wip: x"]:
            self.assertTrue(self.check(title=t), t)

    def check(self, body=None, files=("tools/a.py",), messages=("fix: x",), **kw):
        return prcheck.check(self.BODY if body is None else body, list(files), list(messages), **kw)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in [("b", self.BODY), ("f", "tools/a.py\n"), ("m", "fix: x\n"), ("bad", "无\n")]:
                Path(d, name).write_text(text, encoding="utf-8")

            def run(body):
                with contextlib.redirect_stdout(io.StringIO()):
                    return atlas.cmd_pr_check(["--body-file", f"{d}/{body}", "--files-file", f"{d}/f",
                                               "--messages-file", f"{d}/m"])

            self.assertEqual((run("b"), run("bad")), (0, 1))
            base = ["--body-file", f"{d}/b", "--files-file", f"{d}/f", "--messages-file", f"{d}/m"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(atlas.cmd_pr_check(base + ["--branch", "fix/1-x", "--title", "fix: x"]), 0)
                self.assertEqual(atlas.cmd_pr_check(base + ["--branch", "bad", "--title", "fix: x"]), 1)
                self.assertEqual(atlas.cmd_pr_check(base + ["--title", "不规范"]), 1)
                self.assertEqual(atlas.cmd_pr_check(base + ["--nope", "x"]), 2)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(atlas.cmd_pr_check(["--body-file", "x"]), 2)

    def test_missing_sections(self):
        errs = self.check(body="Closes #1\n## 范围\nx\n")
        self.assertEqual(len(errs), 3)


class VerifyLiveTest(unittest.TestCase):
    def run_quiet(self, *a, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            return atlas.cmd_verify_live(*a, **kw)

    def test_fetch_status_size_and_ua(self):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.headers["User-Agent"])
                self.send_response(200 if self.path == "/ok" else 404)
                self.end_headers()
                self.wfile.write(b"hello")

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_port}"
        self.assertEqual(atlas.fetch(base + "/ok"), (200, 5))
        self.assertEqual(atlas.fetch(base + "/missing"), (404, 5))
        srv.shutdown()
        self.assertTrue(all(u.startswith("compute-atlas-verify") for u in seen))

    def test_wait_polls_until_200(self):
        calls, naps = [], []

        def fetcher(url):
            calls.append(url)
            return (200, 9) if len(calls) == 3 else (404, 7)

        code = self.run_quiet(["http://x/a", "--wait", "30"], fetcher=fetcher, sleep=naps.append)
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(naps, [atlas.POLL_SECONDS, atlas.POLL_SECONDS])

    def test_wait_gives_up_after_budget(self):
        naps = []
        code = self.run_quiet(["http://x/a", "--wait", "10"],
                                     fetcher=lambda u: (404, 7), sleep=naps.append)
        self.assertEqual(code, 1)
        self.assertEqual(len(naps), 2)  # 10 // 5 + 1 = 3 次尝试,两次间隔

    def test_expect_polls_until_size_matches(self):
        calls, naps = [], []
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "p.html")
            f.write_bytes(b"12345678")

            def fetcher(url):
                calls.append(url)
                return (200, 5) if len(calls) < 3 else (200, 8)

            code = self.run_quiet(["http://x/a", "--wait", "60", "--expect", str(f)],
                                  fetcher=fetcher, sleep=naps.append)
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(naps), 2)

    def test_expect_compares_size(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "p.html")
            f.write_bytes(b"12345")
            ok = self.run_quiet(["http://x/a", "--expect", str(f)], fetcher=lambda u: (200, 5))
            bad = self.run_quiet(["http://x/a", "--expect", str(f)], fetcher=lambda u: (200, 6))
            self.assertEqual((ok, bad), (0, 1))

    def test_usage_errors(self):
        self.assertEqual(self.run_quiet([]), 2)
        self.assertEqual(self.run_quiet(["http://x/a", "--wait"]), 2)
        self.assertEqual(self.run_quiet(["http://x/a", "--wait", "abc"]), 2)


class IssueCheckTest(unittest.TestCase):
    BODY = "## 问题\nx\n\n## 依赖\n无。\n"

    def test_good(self):
        self.assertEqual(issuecheck.check(self.BODY, ["infra", "auto"]), [])
        self.assertEqual(issuecheck.check("### 依赖\n\n#12、D-003\n\n### 其他\n", ["content"]), [])

    def test_labels(self):
        self.assertTrue(issuecheck.check(self.BODY, []))
        self.assertTrue(issuecheck.check(self.BODY, ["auto"]))
        self.assertTrue(issuecheck.check(self.BODY, ["infra", "content"]))
        self.assertTrue(issuecheck.check(self.BODY, ["infra", "bug"]))

    def test_dependency_section(self):
        self.assertTrue(issuecheck.check("## 问题\nx\n", ["infra"]))
        self.assertTrue(issuecheck.check("## 依赖\n待定\n", ["infra"]))
        self.assertTrue(issuecheck.check("## 依赖\n\n", ["infra"]))

    def test_dependencies_extracts_issue_numbers(self):
        self.assertEqual(issuecheck.dependencies("## 依赖\n- #6(取证)\n- D-003\n#7\n\n## 后"), [6, 7])
        self.assertEqual(issuecheck.dependencies("## 依赖\n无\n"), [])
        self.assertIsNone(issuecheck.dependencies("没有"))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "b"
            f.write_text(self.BODY, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(atlas.main(["issue-check", "--body-file", str(f), "--labels", "infra"]), 0)
                self.assertEqual(atlas.main(["issue-check", "--body-file", str(f), "--labels", ""]), 1)
                self.assertEqual(atlas.main(["issue-check", "--body-file", str(f)]), 2)


if __name__ == "__main__":
    unittest.main()


class PublishesTest(unittest.TestCase):
    def page(self, status):
        return HEAD.format(s=status) + "<p>x</p>\n"

    def test_draft_to_reviewed_and_new_reviewed_count(self):
        head = {"a": self.page("reviewed"), "b": self.page("reviewed"), "c": self.page("draft")}
        base = {"a": self.page("draft"), "b": ""}
        self.assertEqual(prcheck.publishes(base, head), ["a", "b"])

    def test_already_reviewed_or_draft_edits_do_not_count(self):
        head = {"a": self.page("reviewed") + "改动", "b": self.page("draft")}
        base = {"a": self.page("reviewed"), "b": self.page("draft")}
        self.assertEqual(prcheck.publishes(base, head), [])

    def test_cli_on_real_git_repo(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                               check=True, capture_output=True)
            git("init", "-q", "-b", "main")
            Path(d, "content").mkdir()
            Path(d, "content/a.html").write_text(self.page("draft"), encoding="utf-8")
            Path(d, "content/b.html").write_text(self.page("draft"), encoding="utf-8")
            git("add", "."); git("commit", "-q", "-m", "base")
            git("checkout", "-q", "-b", "pr")
            Path(d, "content/a.html").write_text(self.page("reviewed"), encoding="utf-8")
            Path(d, "content/b.html").write_text(self.page("draft") + "改", encoding="utf-8")
            git("commit", "-qam", "pr")
            old = atlas.ROOT
            atlas.ROOT = Path(d)
            try:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(atlas.cmd_publishes(["main"]), 0)
                self.assertEqual(out.getvalue().split(), ["a"])
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(atlas.cmd_publishes(["nope"]), 2)
                    self.assertEqual(atlas.cmd_publishes([]), 2)
            finally:
                atlas.ROOT = old


class CommandsGuardTest(unittest.TestCase):
    DOC = "## 命令\n\n```bash\npython3 -I tools/atlas.py test  # a\npython3 -I tools/atlas.py check\n```\n\n## 构建\n"

    def test_match(self):
        self.assertEqual(guards.commands(self.DOC, ["test", "check"]), [])

    def test_missing_and_extra(self):
        self.assertEqual(len(guards.commands(self.DOC, ["test", "check", "build"])), 1)
        self.assertEqual(len(guards.commands(self.DOC, ["test"])), 1)

    def test_no_section(self):
        self.assertTrue(guards.commands("# x\n", ["test"]))

    def test_real_agents_md_matches_commands(self):
        text = (atlas.ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(guards.commands(text, atlas.COMMANDS), [])
