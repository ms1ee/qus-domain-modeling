"""Input helpers for the interactive command-line interface, with Chinese validation prompts."""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

import pandas as pd

from src import analysis

CATEGORIES: List[Tuple[str, str]] = [
    ("import", "数据导入"),
    ("format", "数据格式操作"),
    ("clean", "数据内容清洗"),
    ("stats", "统计分析"),
    ("export", "数据拆分与导出"),
    ("history", "操作历史"),
]

MAIN_ALIASES = ("m", "main", "主菜单")


class SwitchRequest(Exception):
    """Raised when the user requests a jump. target None means the main menu."""

    def __init__(self, target: Optional[str]) -> None:
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    """Read one line of input and process navigation commands.

    'm' returns to the main menu; '#N' jumps directly to category N (1-6); '#0' returns to main menu.
    """
    raw = input(prompt).strip()
    if raw.lower() in MAIN_ALIASES:
        raise SwitchRequest(None)
    if raw.startswith("#"):
        body = raw[1:].strip()
        if body == "0":
            raise SwitchRequest(None)
        if body.isdigit() and 1 <= int(body) <= len(CATEGORIES):
            raise SwitchRequest(CATEGORIES[int(body) - 1][0])
    return raw


def error(message: str) -> None:
    print(f"错误：{message}")


def info(message: str) -> None:
    print(message)


def print_title(title: str) -> None:
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def ask_choice(
    prompt: str, options: Sequence[Tuple[str, str]], allow_back: bool = True
) -> Optional[str]:
    """Show numbered options and return the chosen value; None when the user picks 0 (back)."""
    for idx, (_, label) in enumerate(options, start=1):
        print(f"  {idx}. {label}")
    if allow_back:
        print("  0. 返回上一级")
    print("  提示：输入 m 返回主菜单，输入 #编号 直接切换到对应功能")
    while True:
        raw = ask(f"{prompt}: ")
        if allow_back and raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        error("无效的选项，请输入列表中的序号。")


def ask_int(
    prompt: str,
    min_value: Optional[int] = None,
    max_value: Optional[int] = None,
    default: Optional[int] = None,
) -> int:
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            error("请输入有效的整数。")
            continue
        if (min_value is not None and value < min_value) or (
            max_value is not None and value > max_value
        ):
            error(f"请输入 {min_value} 到 {max_value} 之间的整数。")
            continue
        return value


def ask_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    hint = f"（默认: {default}）" if default not in (None, "") else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            error("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        error("请输入 y（是）或 n（否）。")


def print_columns(df: pd.DataFrame) -> None:
    for idx, col in enumerate(df.columns, start=1):
        print(f"  {idx}. {col} [{analysis.infer_field_type(df[col])}]")


def _match_column(columns: list, token: str):
    for col in columns:
        if str(col) == token:
            return col
    if token.isdigit() and 1 <= int(token) <= len(columns):
        return columns[int(token) - 1]
    return None


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    """Ask for one column (by index or name)."""
    print_columns(df)
    columns = list(df.columns)
    while True:
        raw = ask(f"{prompt}（输入序号或字段名）: ")
        selected = _match_column(columns, raw)
        if selected is None:
            error("字段不存在，请输入列表中的序号或字段名。")
            continue
        if numeric_only and analysis.infer_field_type(df[selected]) != analysis.FIELD_NUMERIC:
            error("该操作要求数值型字段，请重新选择。")
            continue
        return selected


def ask_columns(
    df: pd.DataFrame, prompt: str, numeric_only: bool = False, allow_empty: bool = False
) -> list:
    """Ask for several columns separated by commas."""
    print_columns(df)
    columns = list(df.columns)
    while True:
        raw = ask(f"{prompt}（多个用英文逗号分隔）: ")
        if raw == "" and allow_empty:
            return []
        tokens = [t.strip() for t in raw.split(",") if t.strip()]
        if not tokens:
            error("请至少选择一个字段。")
            continue
        selected: list = []
        bad: Optional[str] = None
        for token in tokens:
            match = _match_column(columns, token)
            if match is None:
                bad = token
                break
            if numeric_only and analysis.infer_field_type(df[match]) != analysis.FIELD_NUMERIC:
                bad = f"{token}（非数值型字段）"
                break
            if match not in selected:
                selected.append(match)
        if bad is not None:
            error(f"无效字段: {bad}")
            continue
        return selected
