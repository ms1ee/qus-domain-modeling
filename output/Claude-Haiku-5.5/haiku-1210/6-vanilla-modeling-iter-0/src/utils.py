"""Shared helpers: interactive input validation, menu control exceptions and console output."""

import math
import os
import re
from typing import Any, List, Sequence, Tuple

import pandas as pd


class BackToMainMenu(Exception):
    """Raised when the user enters 'm' to return to the main menu."""


class JumpToMenu(Exception):
    """Raised when the user enters '@n' to jump directly to top-level menu n."""

    def __init__(self, target: int):
        super().__init__(target)
        self.target = target


def print_error(message: str) -> None:
    print(f"错误：{message}")


def print_info(message: str) -> None:
    print(message)


def print_title(title: str) -> None:
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def ask(prompt: str) -> str:
    """Read one line of user input, handling global navigation commands."""
    try:
        raw = input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)
    if raw.lower() == "m":
        raise BackToMainMenu()
    if raw.startswith("@") and raw[1:].isdigit():
        raise JumpToMenu(int(raw[1:]))
    return raw


def is_numeric_series(series: pd.Series) -> bool:
    """Return True when the series is numerical (numeric dtype or all non-null values convertible)."""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().all())


def ask_text(prompt: str, allow_empty: bool = False, default: str = None) -> str:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        if raw == "" and not allow_empty:
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt: str, default: int = None, min_value: int = None, max_value: int = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value: float = None, max_value: float = None, default: float = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print_error("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_choice(prompt: str, options: Sequence[Tuple[str, str]]) -> str:
    """Show numbered options (value, label) and return the selected value."""
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    values = [value for value, _ in options]
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(values):
            return values[int(raw) - 1]
        if raw in values:
            return raw
        print_error("选项无效，请输入列表中的编号。")


def ask_index_list(prompt: str, count: int, allow_all: bool = False, single: bool = False) -> List[int]:
    """Read 1-based index list such as '1,3'. Returns list of 1-based indices."""
    while True:
        raw = ask(prompt)
        if allow_all and raw.lower() in ("all", "全部"):
            return list(range(1, count + 1))
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        if not tokens:
            print_error("请输入至少一个编号。")
            continue
        if not all(t.isdigit() for t in tokens):
            print_error("编号必须为正整数，多个编号请用逗号分隔。")
            continue
        numbers = [int(t) for t in tokens]
        if any(n < 1 or n > count for n in numbers):
            print_error(f"编号超出范围，有效范围为 1 至 {count}。")
            continue
        unique = list(dict.fromkeys(numbers))
        if single and len(unique) != 1:
            print_error("此处只能选择一个编号。")
            continue
        return unique


def ask_existing_file(prompt: str, extensions: Sequence[str] = None) -> str:
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if raw == "":
            print_error("路径不能为空，请重新输入。")
            continue
        path = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isfile(path):
            print_error("文件不存在，请检查路径后重新输入。")
            continue
        if extensions and os.path.splitext(path)[1].lower() not in tuple(e.lower() for e in extensions):
            print_error(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return path


def ask_output_dir(prompt: str, default: str) -> str:
    while True:
        raw = ask_text(prompt, allow_empty=True, default=default).strip().strip('"').strip("'")
        path = os.path.abspath(os.path.expanduser(raw))
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print_error(f"无法创建输出目录：{exc}")
            continue
        return path


def _print_field_list(columns: List[Any]) -> None:
    print_info("可选字段：")
    for index, name in enumerate(columns, 1):
        print(f"  {index}. {name}")


def _resolve_token(token: str, columns: List[Any]) -> Any:
    name_map = {str(c): c for c in columns}
    if token in name_map:
        return name_map[token]
    if token.isdigit() and 1 <= int(token) <= len(columns):
        return columns[int(token) - 1]
    raise KeyError(token)


def choose_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False, exclude: Sequence[Any] = ()) -> Any:
    columns = [c for c in df.columns if c not in exclude]
    if not columns:
        raise ValueError("没有可选择的字段。")
    _print_field_list(columns)
    while True:
        raw = ask(prompt)
        try:
            column = _resolve_token(raw, columns)
        except KeyError:
            print_error("字段不存在，请输入字段编号或名称。")
            continue
        if numeric_only and not is_numeric_series(df[column]):
            print_error(f"字段 '{column}' 不是数值型字段，请重新选择。")
            continue
        return column


def choose_columns(df: pd.DataFrame, prompt: str, exclude: Sequence[Any] = (), numeric_only: bool = False,
                   allow_empty: bool = False, min_count: int = 1) -> List[Any]:
    columns = [c for c in df.columns if c not in exclude]
    if not columns:
        raise ValueError("没有可选择的字段。")
    _print_field_list(columns)
    while True:
        raw = ask(prompt)
        if raw == "":
            if allow_empty:
                return []
            print_error("输入不能为空，请重新输入。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        selected: List[Any] = []
        error = None
        for token in tokens:
            try:
                column = _resolve_token(token, columns)
            except KeyError:
                error = f"字段 '{token}' 不存在。"
                break
            if numeric_only and not is_numeric_series(df[column]):
                error = f"字段 '{column}' 不是数值型字段。"
                break
            if column not in selected:
                selected.append(column)
        if error:
            print_error(error)
            continue
        if len(selected) < min_count:
            print_error(f"至少需要选择 {min_count} 个字段。")
            continue
        return selected
