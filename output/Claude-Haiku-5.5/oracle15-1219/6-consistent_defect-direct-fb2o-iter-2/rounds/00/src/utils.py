"""Input validation helpers for the command-line interface."""

from __future__ import annotations

import math
import os
import re
from typing import Iterable, List, Optional

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

MAX_MENU_INDEX = 6
_JUMP_PATTERN = re.compile(r"#\s*(\d+)")


class JumpRequest(Exception):
    """Raised when the user requests a direct switch to another function menu."""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def read_input(prompt: str, strip: bool = True) -> str:
    """Read one line of input. Handles global jump commands such as '#3' and '#0'."""
    while True:
        raw = input(prompt)
        stripped = raw.strip()
        match = _JUMP_PATTERN.fullmatch(stripped)
        if match:
            code = int(match.group(1))
            if code <= MAX_MENU_INDEX:
                raise JumpRequest(str(code))
            print(f"跳转指令无效，请输入 #0 至 #{MAX_MENU_INDEX}（#0 返回主菜单）。")
            continue
        return stripped if strip else raw


def ask_choice(prompt: str, choices: Iterable[str]) -> str:
    """Ask until the user enters one of the given choices."""
    valid = [str(c) for c in choices]
    while True:
        raw = read_input(prompt)
        if raw in valid:
            return raw
        print(f"输入无效，请输入以下选项之一：{'、'.join(valid)}")


def ask_text(prompt: str, allow_empty: bool = False, keep_spaces: bool = False) -> str:
    """Ask for a non-empty text value (unless allow_empty is True)."""
    while True:
        raw = read_input(prompt, strip=not keep_spaces)
        if raw.strip() or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt: str, min_value: Optional[int] = None, max_value: Optional[int] = None,
            default: Optional[int] = None, allow_blank: bool = False) -> Optional[int]:
    """Ask for an integer within an optional range."""
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_blank:
                return None
            print("输入不能为空，请重新输入。")
            continue
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if not _in_range(value, min_value, max_value):
            print(_range_hint(min_value, max_value))
            continue
        return value


def ask_float(prompt: str, min_value: Optional[float] = None, max_value: Optional[float] = None,
              default: Optional[float] = None) -> float:
    """Ask for a finite floating point number within an optional range."""
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print("请输入有限的数字（不能为 nan 或 inf）。")
            continue
        if not _in_range(value, min_value, max_value):
            print(_range_hint(min_value, max_value))
            continue
        return value


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    """Ask a yes/no question."""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y（是）或 n（否）。")


def ask_path(prompt: str, must_exist: bool = True, extensions: Optional[tuple] = None) -> str:
    """Ask for a file path, validating existence and extension."""
    while True:
        raw = read_input(prompt).strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if must_exist and not os.path.isfile(raw):
            print("文件不存在，请检查路径后重新输入。")
            continue
        if extensions and not raw.lower().endswith(tuple(extensions)):
            print(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return raw


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    """Ask the user to pick a single column by index or name."""
    candidates = _candidates(df, numeric_only)
    if not candidates:
        raise ValueError("当前数据中没有可选的" + ("数值" if numeric_only else "") + "字段")
    _show_candidates(df, candidates)
    lookup = {str(c): c for c in candidates}
    while True:
        raw = read_input(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(candidates):
            return candidates[int(raw) - 1]
        if raw in lookup:
            return lookup[raw]
        print("字段不存在或类型不符合要求，请输入序号或字段名。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False,
                allow_blank: bool = False) -> List:
    """Ask the user to pick several columns separated by commas."""
    candidates = _candidates(df, numeric_only)
    if not candidates:
        raise ValueError("当前数据中没有可选的" + ("数值" if numeric_only else "") + "字段")
    _show_candidates(df, candidates)
    lookup = {str(c): c for c in candidates}
    while True:
        raw = read_input(prompt).replace("，", ",")
        if raw == "":
            if allow_blank:
                return []
            print("请至少选择一个字段。")
            continue
        items = [item.strip() for item in raw.split(",") if item.strip()]
        selected = []
        bad_item = None
        for item in items:
            if item.isdigit() and 1 <= int(item) <= len(candidates):
                column = candidates[int(item) - 1]
            elif item in lookup:
                column = lookup[item]
            else:
                bad_item = item
                break
            if column not in selected:
                selected.append(column)
        if bad_item is not None:
            print(f"字段无效或类型不符合要求：{bad_item}")
            continue
        if not selected:
            print("请至少选择一个字段。")
            continue
        return selected


def parse_mapping_pairs(text: str) -> dict:
    """Parse text such as 'a=1; b=2' into a dictionary."""
    result = {}
    for item in text.replace("，", ";").split(";"):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射格式错误：“{item}”，应为 原值=新值")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射格式错误：“{item}”，原值不能为空")
        result[key] = value.strip()
    if not result and text.strip():
        raise ValueError("未解析到有效的映射关系")
    return result


def _candidates(df: pd.DataFrame, numeric_only: bool) -> list:
    columns = list(df.columns)
    if numeric_only:
        columns = [c for c in columns if is_numeric_dtype(df[c]) and not is_bool_dtype(df[c])]
    return columns


def _show_candidates(df: pd.DataFrame, candidates: list) -> None:
    print("可选字段：")
    for index, column in enumerate(candidates, start=1):
        print(f"  {index}. {column} [{df[column].dtype}]")


def _in_range(value, min_value, max_value) -> bool:
    if min_value is not None and value < min_value:
        return False
    if max_value is not None and value > max_value:
        return False
    return True


def _range_hint(min_value, max_value) -> str:
    if min_value is not None and max_value is not None:
        return f"请输入 {min_value} 到 {max_value} 之间的数值。"
    if min_value is not None:
        return f"数值不能小于 {min_value}。"
    return f"数值不能大于 {max_value}。"
