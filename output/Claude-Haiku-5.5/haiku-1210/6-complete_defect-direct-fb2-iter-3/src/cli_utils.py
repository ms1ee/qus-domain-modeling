"""Interactive input helpers with validation and Chinese prompts."""

import os
import re

from .analysis import NUMERICAL, TYPE_LABELS, infer_column_type

BACK = "__back__"
GLOBAL_COMMANDS = {"/m": "main", "/h": "history", "/q": "quit"}


class NavigateSignal(BaseException):
    """Raised by global commands (/m, /h, /q) to jump between menus."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def ask(prompt):
    """Read one line of input; handles global navigation commands."""
    try:
        raw = input(prompt)
    except EOFError:
        raise NavigateSignal("quit")
    text = raw.strip()
    if text.lower() in GLOBAL_COMMANDS:
        raise NavigateSignal(GLOBAL_COMMANDS[text.lower()])
    return text


def info(message):
    print(message)


def error(message):
    print(f"[错误] {message}")


def ask_choice(title, options, allow_back=True, back_label="返回上级菜单"):
    """Show numbered options and return the chosen key.

    options: list of (key, label). Returns BACK when '0' is chosen (if allowed).
    """
    print(f"\n===== {title} =====")
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    if allow_back:
        print(f"  0. {back_label}")
    while True:
        raw = ask("请输入编号: ")
        if raw.isdigit():
            num = int(raw)
            if 1 <= num <= len(options):
                return options[num - 1][0]
            if num == 0 and allow_back:
                return BACK
        error("无效的选项，请重新输入列表中的编号。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    hint = f"[默认: {default}]" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        error("请输入 y 或 n。")


def ask_text(prompt, default=None, allow_empty=False):
    hint = f"[默认: {default}]" if default not in (None, "") else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            error("输入不能为空。")
            continue
        return raw


def ask_path(prompt, must_exist=True):
    while True:
        raw = ask(f"{prompt}: ").strip('"').strip("'").strip()
        if raw == "":
            error("路径不能为空。")
            continue
        if must_exist and not os.path.isfile(raw):
            error(f"文件不存在：{raw}")
            continue
        return raw


def print_table(df, title=None, max_rows=50):
    if title:
        print(f"\n--- {title} ---")
    if df is None:
        print("(无数据)")
        return
    if len(df) == 0:
        print("(无数据记录)")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _candidates(df, numeric=False):
    cols = list(df.columns)
    if not numeric:
        return cols
    return [c for c in cols if infer_column_type(df[c]) == NUMERICAL]


def _print_candidates(df, cols):
    print("可选字段：")
    for i, c in enumerate(cols, 1):
        label = TYPE_LABELS[infer_column_type(df[c])]
        print(f"  {i}. {c}（{label}）")


def _resolve(cols, token):
    for c in cols:
        if str(c) == token:
            return c
    if token.isdigit():
        idx = int(token)
        if 1 <= idx <= len(cols):
            return cols[idx - 1]
    return None


def ask_column(df, prompt, numeric=False, allow_empty=False):
    cols = _candidates(df, numeric)
    if not cols:
        raise ValueError("没有符合条件的字段。")
    _print_candidates(df, cols)
    while True:
        raw = ask(prompt)
        if raw == "":
            if allow_empty:
                return None
            error("输入不能为空。")
            continue
        col = _resolve(cols, raw)
        if col is not None:
            return col
        error("无效的字段，请输入编号或字段名。")


def ask_columns(df, prompt, allow_empty=False):
    cols = list(df.columns)
    _print_candidates(df, cols)
    while True:
        raw = ask(prompt)
        if raw == "":
            if allow_empty:
                return None
            error("输入不能为空。")
            continue
        if raw.lower() in ("all", "全部"):
            return cols[:]
        whole = _resolve(cols, raw)
        if whole is not None:
            return [whole]
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        selected = []
        valid = True
        for token in tokens:
            col = _resolve(cols, token)
            if col is None:
                error(f"无效的字段：{token}")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if valid and selected:
            return selected
</antml>
