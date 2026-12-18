"""命令行输入校验与显示工具函数。"""

import math
import re
from typing import Iterable, List, Optional, Sequence

import pandas as pd


class NavigationRequest(Exception):
    """用户输入 /数字 时抛出，用于直接切换到指定的主功能（/0 表示返回主菜单）。"""

    def __init__(self, target: int):
        super().__init__(target)
        self.target = target


def read_input(prompt: str) -> str:
    """读取一行输入并去除首尾空白；识别 /0~/6 的功能切换指令。"""
    try:
        raw = input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit("输入已结束，程序退出。")
    if len(raw) == 2 and raw[0] == "/" and raw[1] in "0123456":
        raise NavigationRequest(int(raw[1]))
    return raw


def print_title(text: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{text}\n{line}")


def print_info(text: str) -> None:
    print(f"[提示] {text}")


def print_error(text: str) -> None:
    print(f"[错误] {text}")


def print_df(df: Optional[pd.DataFrame], max_rows: int = 50) -> None:
    if df is None:
        print("（无数据）")
        return
    if len(df) == 0:
        print("（无数据记录）")
        if len(df.columns):
            print("字段：" + ", ".join(str(c) for c in df.columns))
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


def ask_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return int(default)
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print_error("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"数值不能大于 {max_value}。")
            continue
        return value


_YES = {"y", "yes", "是", "1"}
_NO = {"n", "no", "否", "0"}


def ask_yes_no(prompt: str, default: Optional[bool] = None) -> bool:
    while True:
        raw = read_input(prompt).lower()
        if raw == "" and default is not None:
            return default
        if raw in _YES:
            return True
        if raw in _NO:
            return False
        print_error("请输入 y（是）或 n（否）。")


def ask_choice(prompt: str, valid: Iterable[int]) -> int:
    options = sorted(set(valid))
    while True:
        raw = read_input(prompt)
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的编号（整数）。")
            continue
        if value in options:
            return value
        print_error(f"编号无效，可选范围：{', '.join(str(v) for v in options)}。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False,
                multiple: bool = False, allow_empty: bool = False) -> List[str]:
    """让用户通过编号或字段名选择字段。无可选字段时返回空列表。"""
    candidates = [str(c) for c in df.columns
                  if not numeric_only or (pd.api.types.is_numeric_dtype(df[c])
                                          and not pd.api.types.is_bool_dtype(df[c]))]
    if not candidates:
        print_error("没有符合条件的字段可供选择。")
        return []
    print("可选字段：")
    for i, name in enumerate(candidates, 1):
        print(f"  {i}. {name}")
    while True:
        raw = read_input(prompt)
        if raw == "":
            if allow_empty:
                return []
            print_error("请选择至少一个字段。")
            continue
        parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
        if not parts:
            print_error("请输入字段编号或字段名称。")
            continue
        if not multiple and len(parts) > 1:
            print_error("此处只能选择一个字段。")
            continue
        selected: List[str] = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(candidates):
                name = candidates[int(part) - 1]
            elif part in candidates:
                name = part
            else:
                print_error(f"字段 '{part}' 不存在或类型不符合要求。")
                valid = False
                break
            if name not in selected:
                selected.append(name)
        if valid:
            return selected


def pick_option(title: str, options: Sequence[tuple]) -> tuple:
    """展示 (标签, 值) 形式的选项并返回用户选中的元组。"""
    print(title)
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option[0]}")
    idx = ask_choice("请输入编号：", range(1, len(options) + 1))
    return options[idx - 1]
