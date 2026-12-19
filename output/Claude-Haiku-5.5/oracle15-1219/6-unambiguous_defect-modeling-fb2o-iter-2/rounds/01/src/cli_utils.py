"""命令行交互与输入校验工具。"""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

import pandas as pd


def ask(text: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    """读取一行输入。空输入时使用默认值；若不允许为空则提示重新输入。"""
    hint = f"（默认：{default}）" if default not in (None, "") else ""
    while True:
        raw = input(f"{text}{hint}: ").strip()
        if raw:
            return raw
        if default is not None:
            return str(default)
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(text: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        raw = ask(text, None if default is None else str(default))
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_float(text: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        raw = ask(text, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入有效的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_yes_no(text: str, default: bool = False) -> bool:
    default_text = "是" if default else "否"
    while True:
        raw = input(f"{text} [是/否]（默认：{default_text}）: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("输入无效，请输入 是/否（y/n）。")


def ask_choice(text: str, options: Sequence[Tuple[str, str]], default: Optional[str] = None) -> str:
    """选项选择。options 为 (取值, 显示名) 列表；可输入编号或取值。"""
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        raw = ask(text, default)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        for value, _ in options:
            if raw.lower() == value.lower():
                return value
        print("输入无效，请输入选项编号或选项名称。")


def print_columns(df: pd.DataFrame) -> None:
    print("可选字段：")
    for index, name in enumerate(df.columns, 1):
        print(f"  {index}. {name}")


def resolve_column(df: pd.DataFrame, token: str) -> Optional[str]:
    """将字段名或编号解析为字段名，失败返回 None。"""
    names = [str(c) for c in df.columns]
    token = token.strip()
    if token in names:
        return token
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(names):
            return names[index - 1]
    return None


def ask_column(df: pd.DataFrame, text: str, allow_empty: bool = False) -> str:
    """选择单个字段（编号或名称）。"""
    print_columns(df)
    while True:
        raw = input(f"{text}: ").strip()
        if raw == "":
            if allow_empty:
                return ""
            print("字段不能为空，请重新选择。")
            continue
        column = resolve_column(df, raw)
        if column is None:
            print(f"字段不存在：{raw}，请重新输入。")
            continue
        return column


def ask_columns(df: pd.DataFrame, text: str, allow_empty: bool = False) -> List[str]:
    """选择多个字段（逗号、空格分隔的编号或名称）。允许为空时返回空列表。"""
    print_columns(df)
    while True:
        raw = input(f"{text}: ").strip()
        if raw == "":
            if allow_empty:
                return []
            print("请至少选择一个字段，请重新输入。")
            continue
        selected: List[str] = []
        valid = True
        for token in re.split(r"[,，\s]+", raw):
            if not token:
                continue
            column = resolve_column(df, token)
            if column is None:
                print(f"字段不存在：{token}，请重新输入。")
                valid = False
                break
            if column not in selected:
                selected.append(column)
        if valid and selected:
            return selected
