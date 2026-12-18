"""命令行交互工具：输入读取、输入校验（中文提示）与结果打印。"""
from __future__ import annotations

import math
import re
from typing import Any, List, Optional, Sequence, Tuple

import pandas as pd

from data_io import infer_column_type, is_numeric_series

MAX_JUMP_TARGET = 6
CANCEL_WORD = "q"


class NavSignal(Exception):
    """用户输入 /N 时抛出，用于在任意菜单间直接切换功能（0 表示主菜单）。"""

    def __init__(self, target: int) -> None:
        super().__init__(f"跳转到功能 {target}")
        self.target = target


class InputCancelled(Exception):
    """用户输入 q 取消当前操作。"""


def print_title(text: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n {text}\n{line}")


def print_kv(pairs: Sequence[Tuple[str, Any]]) -> None:
    for key, value in pairs:
        print(f"  {key}: {value}")


def print_df(df: Optional[pd.DataFrame], max_rows: int = 20) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def print_columns(df: pd.DataFrame) -> None:
    print("可选字段：")
    for index, column in enumerate(df.columns, 1):
        print(f"  {index}. {column}  [{infer_column_type(df[column])}]")


def read_input(prompt: str) -> str:
    """读取一行输入。/N 触发功能跳转，q 触发取消。"""
    while True:
        raw = input(prompt).strip()
        if raw.startswith("/"):
            body = raw[1:].strip()
            if body.isdigit() and int(body) <= MAX_JUMP_TARGET:
                raise NavSignal(int(body))
            print(f"无效的跳转指令，请输入 /0 至 /{MAX_JUMP_TARGET}。")
            continue
        if raw.lower() == CANCEL_WORD:
            raise InputCancelled()
        return raw


def ask_text(prompt: str, allow_empty: bool = False, default: Any = None) -> str:
    hint = f"（默认: {default}）" if default not in (None, "") else ""
    while True:
        raw = read_input(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return str(default)
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("请输入 y 或 n。")


def ask_option(prompt: str, options: Sequence[Tuple[Any, str]], default: Optional[int] = None) -> Any:
    """展示编号选项，返回所选选项的值（default 为从 1 开始的编号）。"""
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    index = ask_int(prompt, default=default, min_value=1, max_value=len(options))
    return options[index - 1][0]


def resolve_column(df: pd.DataFrame, token: str) -> Any:
    """根据字段名或编号解析字段，找不到返回 None。"""
    token = token.strip()
    columns = list(df.columns)
    for column in columns:
        if str(column) == token:
            return column
    if token.isdigit() and 1 <= int(token) <= len(columns):
        return columns[int(token) - 1]
    return None


def ask_column(df: pd.DataFrame, prompt: str, numeric: bool = False,
               allow_empty: bool = False) -> Optional[Any]:
    print_columns(df)
    while True:
        raw = ask_text(prompt, allow_empty=allow_empty)
        if raw == "" and allow_empty:
            return None
        name = resolve_column(df, raw)
        if name is None:
            print("字段不存在，请输入字段编号或字段名称。")
            continue
        if numeric and not is_numeric_series(df[name]):
            print(f"字段「{name}」不是数值型，请重新选择。")
            continue
        return name


def ask_columns(df: pd.DataFrame, prompt: str, allow_empty: bool = False) -> List[Any]:
    print_columns(df)
    while True:
        raw = ask_text(prompt, allow_empty=allow_empty)
        if raw == "" and allow_empty:
            return []
        tokens = [token for token in re.split(r"[,，]", raw) if token.strip()]
        names: List[Any] = []
        bad_token = None
        for token in tokens:
            name = resolve_column(df, token)
            if name is None:
                bad_token = token
                break
            if name not in names:
                names.append(name)
        if bad_token is not None:
            print(f"字段「{bad_token.strip()}」不存在，请重新输入。")
            continue
        if not names:
            print("请至少选择一个字段。")
            continue
        return names
