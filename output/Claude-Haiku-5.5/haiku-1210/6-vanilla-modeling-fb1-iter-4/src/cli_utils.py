"""Command-line input helpers with validation. All error prompts are in Chinese."""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import pandas as pd


def ask(prompt_text: str, default: str | None = None) -> str:
    """Read a line from stdin. Empty input returns the default if one is given."""
    suffix = f" (默认: {default})" if default not in (None, "") else ""
    raw = input(f"{prompt_text}{suffix}: ").strip()
    if raw == "" and default is not None:
        return str(default)
    return raw


def ask_int(prompt_text: str, default: int | None = None,
            min_value: int | None = None, max_value: int | None = None) -> int:
    while True:
        raw = ask(prompt_text, None if default is None else str(default))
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


def ask_float(prompt_text: str, default: float | None = None,
              min_value: float | None = None, max_value: float | None = None) -> float:
    while True:
        raw = ask(prompt_text, None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入无效：数值必须为有限数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_choice(prompt_text: str, options: Sequence[tuple[str, str]],
               default: str | None = None) -> str:
    """options: sequence of (value, label). Accepts 1-based index or value name."""
    print("可选项：")
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask(prompt_text, default)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        for value, _ in options:
            if raw.lower() == value.lower():
                return value
        print("输入无效：请输入有效的选项编号或名称。")


def ask_yes_no(prompt_text: str, default: bool = False) -> bool:
    hint = "y" if default else "n"
    while True:
        raw = ask(f"{prompt_text} (y/n)", hint).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def _print_options(options: list) -> None:
    print("可选字段：")
    for i, col in enumerate(options, 1):
        print(f"  {i}. {col}")


def ask_column(columns: Iterable, prompt_text: str):
    """Ask the user to pick one column by index or name. Returns the original column label."""
    options = list(columns)
    if not options:
        raise ValueError("当前没有可选字段。")
    _print_options(options)
    while True:
        raw = ask(prompt_text)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        for col in options:
            if str(col) == raw:
                return col
        print("输入无效：请输入字段编号或字段名称。")


def ask_columns(columns: Iterable, prompt_text: str) -> list:
    """Ask the user to pick one or more columns (comma separated)."""
    options = list(columns)
    if not options:
        raise ValueError("当前没有可选字段。")
    _print_options(options)
    while True:
        raw = ask(prompt_text)
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        if not tokens:
            print("输入不能为空，请至少选择一个字段。")
            continue
        selected: list = []
        valid = True
        for token in tokens:
            match = None
            if token.isdigit() and 1 <= int(token) <= len(options):
                match = options[int(token) - 1]
            else:
                for col in options:
                    if str(col) == token:
                        match = col
                        break
            if match is None:
                print(f"输入无效：'{token}' 不是有效的字段。")
                valid = False
                break
            if match not in selected:
                selected.append(match)
        if valid:
            return selected


def df_to_text(df: pd.DataFrame, max_rows: int | None = None) -> str:
    return df.to_string(index=False, max_rows=max_rows)
