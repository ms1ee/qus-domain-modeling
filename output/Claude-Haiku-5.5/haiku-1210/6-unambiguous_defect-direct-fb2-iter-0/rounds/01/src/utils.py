"""Input validation helpers and display utilities (all user-facing messages in Chinese)."""
import math
import os

import pandas as pd


class NavSignal(Exception):
    """Raised when the user enters a navigation shortcut such as /m, /q or /3."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


NAV_SHORTCUTS = {
    "/m": "m",
    "/q": "q",
    "/1": "1",
    "/2": "2",
    "/3": "3",
    "/4": "4",
    "/5": "5",
    "/6": "6",
}

YES_WORDS = {"y", "yes", "是", "1"}
NO_WORDS = {"n", "no", "否", "0"}


def prompt(message, allow_empty=False):
    """Read a stripped line of input. Handles navigation shortcuts and empty input."""
    while True:
        raw = input(message).strip()
        if raw.startswith("/"):
            target = NAV_SHORTCUTS.get(raw.lower())
            if target is None:
                if os.path.exists(raw):
                    return raw  # absolute path such as /home/user/data.xlsx
                print("无效的快捷命令。可用：/m 返回主菜单，/q 退出程序，/1~/6 直接跳转功能。")
                continue
            raise NavSignal(target)
        if raw == "" and not allow_empty:
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(message, default=None, min_value=None, max_value=None):
    """Ask for an integer within an optional range. Empty input returns default."""
    while True:
        raw = prompt(message, allow_empty=default is not None)
        if raw == "":
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_float(message, default=None, min_value=None, max_value=None):
    """Ask for a finite float within an optional range. Empty input returns default."""
    while True:
        raw = prompt(message, allow_empty=default is not None)
        if raw == "":
            return default
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数值。")
            continue
        if not math.isfinite(value):
            print("数值必须是有限的实数，请重新输入。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_yes_no(message, default=False):
    """Ask a yes/no question. Empty input returns default."""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = prompt(f"{message} {hint}：", allow_empty=True).lower()
        if raw == "":
            return default
        if raw in YES_WORDS:
            return True
        if raw in NO_WORDS:
            return False
        print("请输入 y（是）或 n（否）。")


def ask_option(title, options):
    """Display numbered options and return the chosen option value.

    options: list of (value, label) tuples.
    """
    print(title)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    idx = ask_int("请输入选项编号：", min_value=1, max_value=len(options))
    return options[idx - 1][0]


def _candidate_columns(df, numeric_only):
    cols = list(df.columns)
    if numeric_only:
        cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
    if not cols:
        raise ValueError("没有符合条件的字段可供选择。")
    return cols


def _resolve_column(cols, raw):
    raw = raw.strip()
    if raw.isdigit() and 1 <= int(raw) <= len(cols):
        return cols[int(raw) - 1]
    for col in cols:
        if str(col) == raw:
            return col
    return None


def _print_candidates(cols):
    print("可选字段：")
    for i, col in enumerate(cols, 1):
        print(f"  {i}. {col}")


def ask_column(df, message, numeric_only=False):
    """Ask the user to choose one column by number or name."""
    cols = _candidate_columns(df, numeric_only)
    _print_candidates(cols)
    while True:
        raw = prompt(message)
        col = _resolve_column(cols, raw)
        if col is not None:
            return col
        print("字段选择无效，请输入正确的编号或字段名。")


def ask_columns(df, message, numeric_only=False, min_count=1):
    """Ask the user to choose several columns separated by commas."""
    cols = _candidate_columns(df, numeric_only)
    _print_candidates(cols)
    while True:
        raw = prompt(message).replace("，", ",")
        parts = [p for p in raw.split(",") if p.strip()]
        resolved = []
        bad = False
        for part in parts:
            col = _resolve_column(cols, part)
            if col is None:
                print(f"字段“{part.strip()}”无效，请重新输入。")
                bad = True
                break
            if col not in resolved:
                resolved.append(col)
        if bad:
            continue
        if len(resolved) < min_count:
            print(f"至少需要选择 {min_count} 个字段，请重新输入。")
            continue
        return resolved


def print_df(df):
    """Print a DataFrame without the index."""
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.to_string(index=False))
