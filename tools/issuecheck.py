"""issue 机械检查(AGENTS「工作流」:标签与依赖)。返回错误字符串列表。"""
import re

TYPE_LABELS = ("content", "infra", "decision", "erratum")
LABELS = TYPE_LABELS + ("auto",)
DEPS = re.compile(r"^#{2,3}\s*依赖[^\n]*\n(.*?)(?=^#{2,3} |\Z)", re.S | re.M)
REF = re.compile(r"#\d+|D-\d+")


def dependencies(body):
    """依赖段里的前置 issue 编号(#N);没有「依赖」段返回 None。"""
    m = DEPS.search(body or "")
    if not m:
        return None
    return [int(n[1:]) for n in re.findall(r"#\d+", m.group(1))]


def check(body, labels):
    errs = []
    types = [l for l in labels if l in TYPE_LABELS]
    if len(types) != 1:
        errs.append(f"须恰有一个类型标签({'/'.join(TYPE_LABELS)}),现有:{', '.join(types) or '无'}")
    for l in labels:
        if l not in LABELS:
            errs.append(f"标签 {l} 不在规定的五个标签里")
    m = DEPS.search(body or "")
    if not m:
        errs.append('正文缺少「依赖」段(没有依赖写"无")')
    else:
        text = m.group(1).strip()
        if not text.startswith("无") and not REF.search(text):
            errs.append('「依赖」段须写"无",或至少含一个 #N / D-NNN')
    return errs
