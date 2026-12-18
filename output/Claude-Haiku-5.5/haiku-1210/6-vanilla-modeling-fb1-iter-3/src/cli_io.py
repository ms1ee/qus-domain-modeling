"""命令行输入输出工具：统一的输入校验与导航指令处理。"""
from __future__ import annotations

import math
import re
from typing import List, Optional

import pandas as pd


class BackToMain(Exception):
    """用户请求返回主菜单（输入 /m）。"""


class JumpTo(Exception):
    """用户请求直接跳转到某个功能组（输入 /g编号）。"""

    def __init__(self, group: int):
        super().__init__(group)
        self.group = group


class QuitProgram(Exception):
    """用户请求退出程序（输入 /q）。"""


def read_input(prompt: str) -> str:
    """读取一行输入并处理全局导航指令。"""
    try:
        raw = input(prompt).strip()
    except EOFError as exc:
        raise QuitProgram() from exc
    low = raw.lower()
    if low == "/m":
        raise BackToMain()
    if low == "/q":
        raise QuitProgram()
    match = re.fullmatch(r"/g(\d+)", low)
    if match:
        raise JumpTo(int(match.group(1)))
    return raw


def _in_range(value, min_value, max_value) -> bool:
    if min_value is not None and value < min_value:
        return False
    if max_value is not None and value > max_value:
        return False
    return True


def _range_message(min_value, max_value, kind: str) -> str:
    low = "-∞" if min_value is None else str(min_value)
    high = "+∞" if max_value is None else str(max_value)
    return f"输入无效：请输入 {low} 到 {high} 之间的{kind}。"


def ask_int(prompt: str, min_value: Optional[int] = None,
            max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if not _in_range(value, min_value, max_value):
            print(_range_message(min_value, max_value, "整数"))
            continue
        return value


def ask_optional_int(prompt: str, min_value: Optional[int] = None,
                     max_value: Optional[int] = None) -> Optional[int]:
    """允许直接回车返回 None 的整数输入。"""
    while True:
        raw = read_input(prompt)
        if raw == "":
            return None
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数，或直接回车跳过。")
            continue
        if not _in_range(value, min_value, max_value):
            print(_range_message(min_value, max_value, "整数"))
            continue
        return value


def ask_float(prompt: str, min_value: Optional[float] = None,
              max_value: Optional[float] = None, default: Optional[float] = None) -> float:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入无效：请输入有限的数字。")
            continue
        if not _in_range(value, min_value, max_value):
            print(_range_message(min_value, max_value, "数字"))
            continue
        return value


def ask_text(prompt: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(prompt: str, default: Optional[bool] = None) -> bool:
    while True:
        raw = read_input(f"{prompt} (y/n): ").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是", "s"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y（是）或 n（否）。")


def ask_choice(options: List[str], prompt: str = "请选择编号：") -> int:
    """打印编号选项并返回从 0 开始的索引。"""
    for idx, option in enumerate(options, 1):
        print(f"  {idx}. {option}")
    return ask_int(prompt, 1, len(options)) - 1


def print_title(text: str) -> None:
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)


def print_df(df: pd.DataFrame, limit: int = 50) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    if len(df) > limit:
        print(df.head(limit).to_string(index=False))
        print(f"... 仅显示前 {limit} 行，共 {len(df)} 行。")
    else:
        print(df.to_string(index=False))


def _candidate_columns(df: pd.DataFrame, numeric_only: bool) -> list:
    cols = []
    for col in df.columns:
        series = df[col]
        if numeric_only and (not pd.api.types.is_numeric_dtype(series)
                             or pd.api.types.is_bool_dtype(series)):
            continue
        cols.append(col)
    return cols


def _print_columns(cols: list, df: pd.DataFrame) -> None:
    print("可选字段：")
    for idx, col in enumerate(cols, 1):
        print(f"  {idx}. {col} ({df[col].dtype})")


def _resolve_column(text: str, cols: list) -> Optional[object]:
    for col in cols:
        if str(col) == text:
            return col
    if text.isdigit():
        number = int(text)
        if 1 <= number <= len(cols):
            return cols[number - 1]
    return None


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    """让用户选择单个字段（编号或名称）。无可用字段时返回 None。"""
    cols = _candidate_columns(df, numeric_only)
    if not cols:
        print("提示：当前数据中没有可用的字段。")
        return None
    _print_columns(cols, df)
    while True:
        raw = read_input(prompt)
        col = _resolve_column(raw, cols)
        if col is None:
            print("输入无效：请输入列表中的字段编号或字段名称。")
            continue
        return col


def ask_multi_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False,
                      min_count: int = 1) -> Optional[list]:
    """让用户以逗号分隔选择多个字段。无可用字段时返回 None。"""
    cols = _candidate_columns(df, numeric_only)
    if not cols:
        print("提示：当前数据中没有可用的字段。")
        return None
    _print_columns(cols, df)
    while True:
        raw = read_input(prompt)
        parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
        resolved: list = []
        error = None
        for part in parts:
            col = _resolve_column(part, cols)
            if col is None:
                error = f"字段不存在：{part}"
                break
            if col not in resolved:
                resolved.append(col)
        if error:
            print(f"输入无效：{error}")
            continue
        if len(resolved) < min_count:
            print(f"输入无效：至少需要选择 {min_count} 个字段。")
            continue
        return resolved
