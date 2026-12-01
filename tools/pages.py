"""读取页面:文件头 TOML(D-002)与正文。"""
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

HEADER = re.compile(r"\A<!--atlas\n(.*?)\n-->\n?", re.S)
REQUIRED = ("title", "status", "summary")
STATUSES = ("draft", "reviewed")
RESERVED = ("index",)


@dataclass
class Page:
    name: str
    title: str
    status: str
    summary: str
    body: str

    @property
    def published(self):
        return self.status == "reviewed"


def load(content_dir):
    """返回 (pages, errors)。以 `_` 开头的文件是模板,跳过。"""
    pages, errors = {}, []
    for path in sorted(Path(content_dir).glob("*.html")):
        if path.name.startswith("_"):
            continue
        name = path.stem
        if name in RESERVED:
            errors.append(f"{name}: 页名保留给构建生成的入口页")
            continue
        m = HEADER.match(path.read_text(encoding="utf-8"))
        if not m:
            errors.append(f"{name}: 缺少文件头 <!--atlas ... -->")
            continue
        try:
            meta = tomllib.loads(m.group(1))
        except tomllib.TOMLDecodeError as e:
            errors.append(f"{name}: 文件头不是合法 TOML:{e}")
            continue
        missing = [k for k in REQUIRED if not isinstance(meta.get(k), str) or not meta[k].strip()]
        if missing:
            errors.append(f"{name}: 文件头缺字段或为空:{', '.join(missing)}")
            continue
        if meta["status"] not in STATUSES:
            errors.append(f"{name}: status 须为 {'/'.join(STATUSES)},实为 {meta['status']!r}")
            continue
        if "\n" in meta["summary"]:
            errors.append(f"{name}: summary 须是一句话,不得换行")
            continue
        body = path.read_text(encoding="utf-8")[m.end():]
        pages[name] = Page(name, meta["title"], meta["status"], meta["summary"], body)
    return pages, errors
