"""Console input helpers with validation and Chinese prompts."""
from __future__ import annotations

import math
import os
import re
from typing import List, Optional, Sequence

import pandas as pd


class JumpRequest(Exception):
    """Raised when the user types gN (N = 1..6) to jump directly to a top-level menu."""

    def __init__(self, target: int) -> None:
        super().__init__(f"跳转到主功能 {target}")
        self.target = target


class BackRequest(Exception):
    """Raised when the user types 'b' to cancel the current action and go back."""


_JUMP_PATTERN = re.compile(r"^g([1-6])$", re.IGNORECASE)
_YES_WORDS = {"y", "yes", "是", "s"}
_NO_WORDS = {"n", "no", "否"}


def read_input(prompt: str, allow_nav: bool = True, allow_back: bool = True) -> str:
    """Read one line from the console, handling navigation commands."""
    raw = input(prompt).strip()
    if allow_nav:
        match = _JUMP_PATTERN.match(raw)
        if match:
            raise JumpRequest(int(match.group(1)))
        if allow_back and raw.lower() == "b":
            raise BackRequest()
    return raw


def print_title(title: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{title}\n{line}")


def is_numeric_like(series: pd.Series) -> bool:
    """True if the series is numeric, or is text whose non-empty values all parse as numbers."""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
        return False
    sample = series.dropna().head(100)
    if sample.empty:
        return False
    try:
        pd.to_numeric(sample, errors="raise")
    except (ValueError, TypeError):
        return False
    return True


def print_dataframe(df: Optional[pd.DataFrame], max_rows: int = 20) -> None:
    """Print the first max_rows rows of a DataFrame."""
    if df is None:
        print("（无数据）")
        return
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _default_hint(default) -> str:
    if default is None or default == "":
        return ""
    return f"（默认 {default}）"


def ask_menu(options: Sequence[str], prompt: str = "请输入功能编号",
             zero_label: str = "返回上级") -> int:
    """Show a numbered menu and return the selected 1-based index (0 for back/exit)."""
    for idx, text in enumerate(options, start=1):
        print(f"  {idx}. {text}")
    print(f"  0. {zero_label}")
    print("  提示：输入 gN（N 为 1-6）可直接跳转到对应主功能。")
    while True:
        raw = read_input(f"{prompt}: ", allow_nav=True, allow_back=False)
        if raw.lower() == "b":
            return 0
        if raw.isdigit() and 0 <= int(raw) <= len(options):
            return int(raw)
        print(f"输入无效，请输入 0 到 {len(options)} 之间的编号。")


def ask_int(prompt: str, min_value: Optional[int] = None, max_value: Optional[int] = None,
            default: Optional[int] = None) -> int:
    range_text = ""
    if min_value is not None and max_value is not None:
        range_text = f"[{min_value}-{max_value}]"
    while True:
        raw = read_input(f"{prompt}{range_text}{_default_hint(default)}: ")
        if raw == "" and default is not None:
            return int(default)
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"输入超出范围，请输入 {min_value} 到 {max_value} 之间的整数。")
            continue
        return value


def ask_float(prompt: str, min_value: Optional[float] = None, max_value: Optional[float] = None,
              default: Optional[float] = None) -> float:
    range_text = ""
    if min_value is not None and max_value is not None:
        range_text = f"[{min_value}-{max_value}]"
    while True:
        raw = read_input(f"{prompt}{range_text}{_default_hint(default)}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入无效，请输入有限的数值。")
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"输入超出范围，请输入 {min_value} 到 {max_value} 之间的数值。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in _YES_WORDS:
            return True
        if raw in _NO_WORDS:
            return False
        print("输入无效，请输入 y 或 n。")


def ask_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        raw = read_input(f"{prompt}{_default_hint(default)}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_file_path(prompt: str, must_exist: bool = True,
                  extensions: Optional[Sequence[str]] = None) -> str:
    lowered = tuple(ext.lower() for ext in extensions) if extensions else None
    while True:
        raw = read_input(f"{prompt}: ")
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
            raw = raw[1:-1]
        if raw == "":
            print("路径不能为空，请重新输入。")
            continue
        if lowered and os.path.splitext(raw)[1].lower() not in lowered:
            print(f"文件格式不支持，仅支持：{', '.join(lowered)}。")
            continue
        if must_exist and not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        return raw


def candidate_columns(df: pd.DataFrame, numeric_only: bool = False) -> list:
    if numeric_only:
        return [c for c in df.columns if is_numeric_like(df[c])]
    return list(df.columns)


def _resolve_column(raw: str, candidates: List) -> Optional[object]:
    raw = raw.strip()
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(candidates):
            return candidates[idx - 1]
        return None
    for col in candidates:
        if str(col) == raw:
            return col
    return None


def _print_candidates(candidates: List) -> None:
    print("可选字段：")
    for idx, col in enumerate(candidates, start=1):
        print(f"  {idx}. {col}")


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    candidates = candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("当前数据中没有符合条件的字段。")
    _print_candidates(candidates)
    while True:
        raw = read_input(f"{prompt}（输入编号或字段名）: ")
        col = _resolve_column(raw, candidates)
        if col is not None:
            return col
        print("字段无效，请输入列表中的编号或字段名。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> list:
    candidates = candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("当前数据中没有符合条件的字段。")
    _print_candidates(candidates)
    while True:
        raw = read_input(f"{prompt}（多个用逗号分隔，输入编号或字段名）: ")
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        resolved: list = []
        valid = bool(parts)
        for part in parts:
            col = _resolve_column(part, candidates)
            if col is None:
                valid = False
                break
            if col not in resolved:
                resolved.append(col)
        if valid:
            return resolved
        print("字段输入无效，请重新输入。")
