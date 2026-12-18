"""Console input/output helpers. All validation messages are in Chinese."""
import os

import pandas as pd


class NavigationRequest(Exception):
    """Raised when the user asks to return to the main menu ("m") or jump ("@n")."""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    """Read one line of input, handling global navigation commands."""
    raw = input(prompt).strip()
    if raw.lower() == "m":
        raise NavigationRequest("main")
    if raw.startswith("@") and raw[1:].isdigit():
        raise NavigationRequest(raw[1:])
    return raw


def print_title(text: str) -> None:
    print("\n" + "=" * 60)
    print(f" {text}")
    print("=" * 60)


def print_info(text: str) -> None:
    print(f"[提示] {text}")


def print_table(df: pd.DataFrame, max_rows: int = 20) -> None:
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


def ask_int(prompt: str, default=None, minimum=None, maximum=None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：数值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入错误：数值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt: str, default=None, minimum=None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：数值不能小于 {minimum}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_text(prompt: str, default: str = None, allow_empty: bool = False) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入错误：内容不能为空。")
            continue
        return raw


def ask_path(prompt: str) -> str:
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if raw == "":
            print("输入错误：路径不能为空。")
            continue
        if not os.path.isfile(raw):
            print("输入错误：文件不存在，请重新输入。")
            continue
        return os.path.abspath(raw)


def is_numeric_column(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def list_columns(df: pd.DataFrame, numeric_only: bool = False) -> list:
    columns = []
    for col in df.columns:
        if numeric_only and not is_numeric_column(df[col]):
            continue
        columns.append(col)
    return columns


def _print_columns(columns: list) -> None:
    for number, col in enumerate(columns, 1):
        print(f"  {number}. {col}")


def _resolve_column(raw: str, candidates: list):
    if raw.isdigit():
        index = int(raw)
        if 1 <= index <= len(candidates):
            return candidates[index - 1]
        return None
    for col in candidates:
        if str(col) == raw:
            return col
    return None


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    candidates = list_columns(df, numeric_only)
    if not candidates:
        raise ValueError("没有符合条件的字段。")
    _print_columns(candidates)
    while True:
        raw = ask(prompt)
        col = _resolve_column(raw, candidates)
        if col is not None:
            return col
        print("输入错误：字段编号或名称无效，请重新输入。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False,
                allow_all: bool = False, exclude=()) -> list:
    candidates = [c for c in list_columns(df, numeric_only) if c not in exclude]
    if not candidates:
        raise ValueError("没有符合条件的字段。")
    _print_columns(candidates)
    while True:
        raw = ask(prompt)
        if allow_all and raw.lower() == "all":
            return candidates
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        selected = []
        valid = bool(parts)
        for part in parts:
            col = _resolve_column(part, candidates)
            if col is None:
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if valid:
            return selected
        print("输入错误：请输入有效的字段编号或名称，多个字段用逗号分隔。")
