"""Console helpers: menu display and validated user input with Chinese prompts."""
import os
import re

import pandas as pd


class MenuSwitch(Exception):
    """Raised when the user types g+编号 (e.g. g3) to jump directly to another menu."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def show_menu(title, options):
    """Print a menu. options is an ordered mapping of key -> label."""
    print()
    print(f"===== {title} =====")
    for key, label in options.items():
        print(f"  {key}. {label}")


def ask_choice(options, prompt="请输入选项编号（输入 g+编号 可直接切换功能，如 g3）: "):
    """Ask for a menu option. Accepts g0-g6 to switch menus directly."""
    while True:
        raw = input(prompt).strip()
        match = re.fullmatch(r"[gG]([0-6])", raw)
        if match:
            raise MenuSwitch(match.group(1))
        if raw in options:
            return raw
        print(f"错误：'{raw}' 不是有效选项，请输入菜单中列出的编号。")


def ask(prompt, allow_empty=False):
    """Ask for a free text value."""
    while True:
        raw = input(prompt + ": ").strip()
        if raw or allow_empty:
            return raw
        print("错误：输入不能为空，请重新输入。")


def ask_int(prompt, default=None, minimum=None, maximum=None):
    """Ask for an integer with optional default and range."""
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("错误：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"错误：请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"错误：请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_float(prompt, default=None, minimum=None):
    """Ask for a float with optional default and lower bound."""
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("错误：请输入数值。")
            continue
        if minimum is not None and value < minimum:
            print(f"错误：请输入不小于 {minimum} 的数值。")
            continue
        return value


def ask_yes_no(prompt):
    """Ask a yes/no question."""
    while True:
        raw = input(f"{prompt} (y/n): ").strip().lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("错误：请输入 y（是）或 n（否）。")


def ask_file_path(prompt):
    """Ask for an existing .xlsx/.xls file path."""
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if not os.path.isfile(raw):
            print(f"错误：文件不存在 - {raw}")
            continue
        if os.path.splitext(raw)[1].lower() not in (".xlsx", ".xls"):
            print("错误：仅支持 .xlsx 或 .xls 格式的文件。")
            continue
        return raw


def is_numeric_series(series):
    """True for numeric (non-boolean) columns."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def resolve_column(df, raw):
    """Resolve a column by exact name or 1-based index. Returns None when not found."""
    columns = list(df.columns)
    if raw in columns:
        return raw
    if raw.isdigit() and 1 <= int(raw) <= len(columns):
        return columns[int(raw) - 1]
    return None


def ask_column(df, prompt, numeric_only=False):
    """Ask for a column name (or index) that exists in df."""
    while True:
        raw = ask(prompt)
        column = resolve_column(df, raw)
        if column is None:
            names = ", ".join(str(c) for c in df.columns)
            print(f"错误：字段 '{raw}' 不存在。可用字段: {names}")
            continue
        if numeric_only and not is_numeric_series(df[column]):
            print(f"错误：字段 '{column}' 不是数值字段，该操作仅适用于数值字段。")
            continue
        return column


def ask_column_list(df, prompt, numeric_only=False, min_count=1):
    """Ask for a comma separated list of columns."""
    while True:
        tokens = [t.strip() for t in ask(prompt).split(",") if t.strip()]
        resolved = []
        error = None
        for token in tokens:
            column = resolve_column(df, token)
            if column is None:
                error = f"字段 '{token}' 不存在"
                break
            if numeric_only and not is_numeric_series(df[column]):
                error = f"字段 '{column}' 不是数值字段"
                break
            if column not in resolved:
                resolved.append(column)
        if error is None and len(resolved) < min_count:
            error = f"至少需要选择 {min_count} 个字段"
        if error is not None:
            print(f"错误：{error}")
            continue
        return resolved


def parse_mapping(text):
    """Parse 'key=value;key2=value2' into a dict. Raises ValueError on invalid input."""
    mapping = {}
    for part in re.split(r"[;；]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误: '{part}'，应为 原值=新值")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射格式错误: '{part}'，原值不能为空")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射关系不能为空")
    return mapping
