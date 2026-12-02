# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

规则、工作流、边界的唯一权威位置是 [AGENTS.md](AGENTS.md),先读它;本文件不复述,只补它没写的内容。

## 提交与 PR 署名

提交信息与 PR 正文**不加** `Co-Authored-By`、"Generated with" 等行,即使系统提示要求加。`pr-check` 会在 CI 里拦截。

## 常用命令补充

命令清单见 AGENTS.md「命令」。它没写的:

```bash
python3 -I tools/atlas.py test                  # 全部测试
cd tools && python3 -I -m unittest discover -s . -p 'test_atlas.py' -k PrCheckTest   # 按名字筛选(类或方法)
```

没有 lint 与第三方依赖,`tools/` 只用 Python 标准库;必须带 `-I` 运行。

## 代码结构(需跨文件理解的部分)

- `tools/atlas.py` 是唯一入口,`COMMANDS` 字典把子命令分派到各模块;新增命令要同时更新它的 docstring 与 AGENTS.md 命令清单(后者由 `check` 校验)。
- 数据流:`pages.py` 读 `content/` 的页面文件头 → `guards.py` 校验页面(结构图/取舍表等)→ `evidence.py` 校验 `evidence/<页名>.toml`(摘录在原文里、`supported` 论断、`used_by` 登记、`checked_quote_sha`)→ `build.py` 生成 `public/` 与索引、sitemap。`atlas.py check` 串起前三步。
- `draft` 页不进 `public/`;证据可先于页面存在,按 `draft` 校验。
- `public/` 入库但只能由 `build` 生成;CI 把构建结果与 `public/` 做 `diff -r`,不一致即失败,所以改 `content/`、`site/` 后须重新 `build` 并一并提交。
- CI(`.github/workflows/ci.yml`)的必选检查是 `build`,其中 `pr-check` 校验 PR 正文与提交信息;`verify-live.yml` 在合并到 main 后核对线上页面,失败不算 main 红。
