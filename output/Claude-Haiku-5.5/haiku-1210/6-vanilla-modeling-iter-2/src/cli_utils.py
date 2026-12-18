"""命令行交互辅助函数：输入校验、选项选择、字段选择与结果展示。"""

import pandas as pd

NONE_TOKEN = "无"


class JumpRequest(Exception):
    """用户输入 @编号 时抛出，用于在菜单之间直接跳转。"""

    def __init__(self, index):
        super().__init__(index)
        self.index = index


class ExitRequest(Exception):
    """用户请求退出程序。"""


def prompt(text):
    """读取一行输入；若输入为 @编号 则抛出 JumpRequest 实现直接跳转。"""
    raw = input(text).strip()
    if raw.startswith("@") and raw[1:].isdigit():
        raise JumpRequest(int(raw[1:]))
    return raw


def print_title(title):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def print_info(message):
    print(f"[提示] {message}")


def print_error(message):
    print(f"[错误] {message}")


def show_table(df):
    if df is None or len(df) == 0:
        print("(无数据)")
        return
    print(df.to_string(index=False))


def _ask_number(text, caster, default, min_value, max_value):
    suffix = f"(默认 {default})" if default is not None else ""
    while True:
        raw = prompt(f"{text}{suffix}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = caster(raw)
        except ValueError:
            print_error("输入类型不正确，请重新输入。")
            continue
        if value != value:  # NaN
            print_error("输入不能为 NaN，请重新输入。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_int(text, default=None, min_value=None, max_value=None):
    return _ask_number(text, int, default, min_value, max_value)


def ask_float(text, default=None, min_value=None, max_value=None):
    return _ask_number(text, float, default, min_value, max_value)


def ask_text(text, default=None, allow_empty=False):
    """读取文本。输入"无"表示空字符串；回车使用默认值。"""
    suffix = f"(默认 {default})" if default is not None else ""
    while True:
        raw = prompt(f"{text}{suffix}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空，请重新输入。")
            continue
        if raw == NONE_TOKEN:
            return ""
        return raw


def ask_path(text):
    raw = ask_text(text)
    return raw.strip().strip('"').strip("'")


def ask_yes_no(text, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = prompt(f"{text} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_option(text, options, default=None):
    """
    让用户从选项列表中选择。options 为 [(键, 显示名)] 列表，返回选中的键。
    可输入编号或键名；回车使用默认值。
    """
    print(text)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    keys = [k for k, _ in options]
    labels = dict(options)
    hint = f"(回车默认: {labels.get(default, default)})" if default is not None else ""
    while True:
        raw = prompt(f"请选择编号{hint}: ")
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        if raw in keys:
            return raw
        print_error("输入无效，请输入列表中的编号。")


def _candidate_columns(df, numeric_only):
    cols = list(df.columns)
    if numeric_only:
        cols = [c for c in cols
                if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    return cols


def _resolve_column(token, candidates):
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(candidates):
            return candidates[index - 1]
        return None
    for col in candidates:
        if str(col) == token:
            return col
    return None


def _print_columns(candidates):
    print("可选字段:")
    for i, col in enumerate(candidates, 1):
        print(f"  {i}. {col}")


def ask_column(df, text, numeric_only=False):
    candidates = _candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("没有符合条件的字段。")
    _print_columns(candidates)
    while True:
        raw = prompt(f"{text}: ")
        col = _resolve_column(raw, candidates)
        if col is None:
            print_error("字段编号或名称无效，请重新输入。")
            continue
        return col


def ask_columns(df, text, numeric_only=False, allow_empty=False):
    candidates = _candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("没有符合条件的字段。")
    _print_columns(candidates)
    while True:
        raw = prompt(f"{text}: ")
        if raw == "":
            if allow_empty:
                return []
            print_error("请至少选择一个字段。")
            continue
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        cols = []
        valid = True
        for token in tokens:
            col = _resolve_column(token, candidates)
            if col is None:
                valid = False
                break
            if col not in cols:
                cols.append(col)
        if not valid or not cols:
            print_error("字段编号或名称无效，请重新输入。")
            continue
        return cols
