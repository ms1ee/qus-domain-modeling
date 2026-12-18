"""Input helpers with validation and Chinese error prompts."""

from __future__ import annotations

import math
import os
from typing import Any, Sequence


def ask(prompt: str) -> str:
    """Read one line from stdin, stripped. Exit cleanly on end of input."""
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def print_title(title: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{title}\n{line}")


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_info(message: str) -> None:
    print(f"[提示] {message}")


def ask_int(prompt: str, default: int | None = None,
            min_value: int | None = None, max_value: int | None = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入无效，数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入无效，数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default: float | None = None,
              min_value: float | None = None, max_value: float | None = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print_error("输入无效，请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print_error("输入无效，请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入无效，数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入无效，数值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool | None = None) -> bool:
    while True:
        raw = ask(f"{prompt}（y/n）：").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("输入无效，请输入 y 或 n。")


def ask_text(prompt: str, allow_empty: bool = False, default: str | None = None) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空。")
            continue
        return raw


def ask_option(prompt: str, options: Sequence[str]) -> int:
    """Show numbered options and return the 0-based index of the selection."""
    for index, option in enumerate(options, 1):
        print(f"  {index}. {option}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print_error(f"输入无效，请输入 1 到 {len(options)} 之间的编号。")


def ask_path(prompt: str, extensions: Sequence[str] | None = None, must_exist: bool = True) -> str:
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if not raw:
            print_error("路径不能为空。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print_error(f"文件格式不正确，支持的格式：{', '.join(extensions)}。")
            continue
        if must_exist and not os.path.isfile(raw):
            print_error("文件不存在，请重新输入。")
            continue
        return raw


def _print_columns(columns: list[Any]) -> None:
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")


def _match_column(columns: list[Any], raw: str) -> Any:
    """Return the column matched by name or 1-based index, or None."""
    if raw == "":
        return None
    for column in columns:
        if str(column) == raw:
            return column
    if raw.isdigit():
        index = int(raw) - 1
        if 0 <= index < len(columns):
            return columns[index]
    return None


def ask_column(columns: Sequence[Any], prompt: str = "请选择字段（输入编号或名称）：") -> Any:
    columns = list(columns)
    if not columns:
        raise ValueError("没有可选择的字段。")
    _print_columns(columns)
    while True:
        raw = ask(prompt)
        matched = _match_column(columns, raw)
        if matched is not None:
            return matched
        print_error("字段选择无效，请输入列表中的编号或字段名称。")


def ask_columns(columns: Sequence[Any], prompt: str = "请选择字段（多个用逗号分隔）：") -> list[Any]:
    columns = list(columns)
    if not columns:
        raise ValueError("没有可选择的字段。")
    _print_columns(columns)
    while True:
        raw = ask(prompt)
        tokens = [token.strip() for token in raw.replace("，", ",").split(",") if token.strip()]
        if not tokens:
            print_error("字段不能为空。")
            continue
        selected: list[Any] = []
        valid = True
        for token in tokens:
            matched = _match_column(columns, token)
            if matched is None:
                print_error(f"字段 '{token}' 无效，请重新输入。")
                valid = False
                break
            if matched not in selected:
                selected.append(matched)
        if valid:
            return selected
