"""命令行输入校验与交互辅助函数。"""
import math
import os
import re

from pandas.api import types as ptypes


class NavigateSignal(Exception):
    """用于在任意输入处实现菜单间的直接跳转、返回主菜单或退出。"""

    def __init__(self, kind, target=None):
        super().__init__(kind)
        self.kind = kind          # "main" / "history" / "quit" / "section"
        self.target = target      # 目标菜单编号（kind 为 section 时有效）


_NAV_WORDS = {"m": "main", "h": "history", "q": "quit"}
_JUMP_PATTERN = re.compile(r">\s*([1-6])")
NAV_HINT = "提示：m-返回主菜单  h-操作历史  q-退出  >编号-直接切换功能（如 >2）"


def read_input(prompt, allow_nav=True):
    """读取一行输入，并处理全局导航命令。"""
    try:
        raw = input(prompt).strip()
    except EOFError:
        raise NavigateSignal("quit")
    if allow_nav:
        low = raw.lower()
        if low in _NAV_WORDS:
            raise NavigateSignal(_NAV_WORDS[low])
        match = _JUMP_PATTERN.fullmatch(raw)
        if match:
            raise NavigateSignal("section", match.group(1))
    return raw


def ask_text(prompt, allow_empty=False, default=None):
    """询问文本输入。"""
    hint = f"（默认: {default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return str(default)
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt, default=None, min_value=None, max_value=None):
    """询问整数输入并校验范围。"""
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None, max_value=None):
    """询问浮点数输入并校验范围。"""
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    """询问是/否。"""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = read_input(f"{prompt} [{hint}]: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_choice(options, title=None, prompt="请输入选项编号"):
    """展示选项并返回所选项的键。options 为 (键, 标签) 列表。"""
    if title:
        print(f"\n===== {title} =====")
    for key, label in options:
        print(f"  {key}. {label}")
    print(NAV_HINT)
    keys = {key for key, _ in options}
    while True:
        raw = read_input(f"{prompt}: ")
        if raw in keys:
            return raw
        print("无效的选项，请重新输入。")


def ask_file_path(prompt, exts=None, must_exist=True):
    """询问文件路径并校验存在性与扩展名。"""
    while True:
        raw = ask_text(prompt).strip().strip('"').strip("'")
        path = os.path.abspath(os.path.expanduser(raw))
        if must_exist and not os.path.isfile(path):
            print("文件不存在，请重新输入。")
            continue
        if exts and os.path.splitext(path)[1].lower() not in exts:
            print(f"文件格式不支持，允许的格式：{', '.join(exts)}")
            continue
        return path


def ask_columns(df, prompt, numeric_only=False, multiple=False, candidates=None):
    """询问字段选择（支持字段名或序号），返回字段名列表。"""
    cols = list(df.columns) if candidates is None else list(candidates)
    if numeric_only:
        cols = [c for c in cols
                if ptypes.is_numeric_dtype(df[c]) and not ptypes.is_bool_dtype(df[c])]
    if not cols:
        raise ValueError("没有符合条件的可选字段")
    print("可选字段：")
    for i, col in enumerate(cols, 1):
        print(f"  {i}. {col}")
    lookup = {str(c): c for c in cols}
    while True:
        raw = ask_text(prompt)
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        chosen = []
        error = None
        for token in tokens:
            if token in lookup:
                name = lookup[token]
            elif token.isdigit() and 1 <= int(token) <= len(cols):
                name = cols[int(token) - 1]
            else:
                error = f"字段不存在或不符合要求：{token}"
                break
            if name not in chosen:
                chosen.append(name)
        if error:
            print(error)
            continue
        if not chosen:
            print("请至少选择一个字段。")
            continue
        if not multiple and len(chosen) > 1:
            print("此处只能选择一个字段。")
            continue
        return chosen
