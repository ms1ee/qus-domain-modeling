"""Input validation helpers. All prompts and error messages are in Chinese."""
from __future__ import annotations

import math
import re
from typing import Iterable, List, Optional

import pandas as pd

from src.data_io import classify_column


def prompt_int(prompt: str, default: Optional[int] = None,
               min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def prompt_float(prompt: str, default: Optional[float] = None,
                 min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：数值必须为有限数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {hint}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def prompt_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        raw = input(prompt).strip()
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def prompt_choice(title: str, choices: dict, default: Optional[str] = None) -> str:
    """Show numbered choices (dict key -> label). Returns the selected key."""
    keys = list(choices.keys())
    print(title)
    for i, key in enumerate(keys, 1):
        print(f"  {i}. {choices[key]}")
    hint = f"（默认 {choices[default]}）" if default is not None else ""
    while True:
        raw = input(f"请选择{hint}: ").strip()
        if raw == "" and default is not None:
            return default
        if raw in choices:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(keys):
            return keys[int(raw) - 1]
        print("输入无效：请输入列表中的编号。")


def _candidate_columns(df: pd.DataFrame, kinds: Optional[Iterable[str]]) -> List[str]:
    if kinds is None:
        return list(df.columns)
    kinds = set(kinds)
    return [c for c in df.columns if classify_column(df[c]) in kinds]


def _print_columns(cols: List[str]) -> None:
    print("可选字段：")
    for i, c in enumerate(cols, 1):
        print(f"  {i}. {c}")


def _match_column(raw: str, cols: List[str]) -> Optional[str]:
    for c in cols:
        if str(c) == raw:
            return c
    if raw.isdigit() and 1 <= int(raw) <= len(cols):
        return cols[int(raw) - 1]
    return None


def prompt_column(df: pd.DataFrame, prompt: str, kinds: Optional[Iterable[str]] = None) -> str:
    cols = _candidate_columns(df, kinds)
    if not cols:
        raise ValueError("当前数据中没有符合要求的字段。")
    _print_columns(cols)
    while True:
        raw = input(prompt).strip()
        match = _match_column(raw, cols)
        if match is not None:
            return match
        print("输入无效：请输入字段编号或字段名称。")


def prompt_columns(df: pd.DataFrame, prompt: str, kinds: Optional[Iterable[str]] = None) -> List[str]:
    cols = _candidate_columns(df, kinds)
    if not cols:
        raise ValueError("当前数据中没有符合要求的字段。")
    _print_columns(cols)
    while True:
        raw = input(prompt).strip()
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            print("输入不能为空，请重新输入。")
            continue
        selected: List[str] = []
        valid = True
        for token in tokens:
            match = _match_column(token, cols)
            if match is None:
                print(f"输入无效：字段 '{token}' 不存在或不符合要求。")
                valid = False
                break
            if match not in selected:
                selected.append(match)
        if valid:
            return selected


def prompt_mapping(prompt: str) -> dict:
    """Parse interactive key=value pairs separated by semicolons."""
    while True:
        raw = input(prompt).strip()
        pairs = [p.strip() for p in re.split(r"[;；]", raw) if p.strip()]
        mapping = {}
        error = None
        for pair in pairs:
            if "=" not in pair:
                error = f"映射 '{pair}' 格式错误，应为 原值=新值。"
                break
            key, value = (x.strip() for x in pair.split("=", 1))
            if not key:
                error = f"映射 '{pair}' 的原值不能为空。"
                break
            mapping[key] = value
        if error:
            print(f"输入无效：{error}")
            continue
        if not mapping:
            print("输入无效：至少需要一组映射。")
            continue
        return mapping
