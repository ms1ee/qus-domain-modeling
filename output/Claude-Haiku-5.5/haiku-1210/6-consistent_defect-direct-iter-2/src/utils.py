"""命令行交互工具：输入读取与校验、选项选择、表格输出等。"""
from __future__ import annotations

import math
import os
import re
from typing import List, Optional, Sequence, Tuple

import pandas as pd

DELIMITER_CHOICES: List[Tuple[Optional[str], str]] = [
    (",", "逗号 ,"),
    (";", "分号 ;"),
    ("|", "竖线 |"),
    ("\t", "制表符 (Tab)"),
    (" ", "空格"),
    (None, "自定义分隔符"),
]


class Navigate(Exception):
    """快捷导航异常。target 为 0 表示返回主菜单，1~6 表示直接切换到对应功能。"""

    def __init__(self, target: int) -> None:
        super().__init__(f"导航到功能 {target}")
        self.target = target


def read_input(prompt: str = "") -> str:
    """读取一行输入并去除首尾空白；识别快捷导航命令 /m（主菜单）与 /1~/6（切换功能）。"""
    try:
        raw = input(prompt)
    except EOFError:
        print()
        raise SystemExit("检测到输入结束，程序已退出。")
    text = raw.strip()
    lowered = text.lower()
    if lowered == "/m":
        raise Navigate(0)
    if lowered.startswith("/") and lowered[1:].isdigit():
        target = int(lowered[1:])
        if 0 <= target <= 6:
            raise Navigate(target)
    return text


def print_title(title: str) -> None:
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def print_info(message: str) -> None:
    print(f"[提示] {message}")


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def ask_text(prompt: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    while True:
        text = read_input(prompt)
        if text == "" and default is not None:
            return default
        if text != "" or allow_empty:
            return text
        print_error("输入不能为空，请重新输入。")


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        text = read_input(prompt)
        if text == "" and default is not None:
            return int(default)
        try:
            value = int(text)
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


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        text = read_input(prompt)
        if text == "" and default is not None:
            return float(default)
        try:
            value = float(text)
        except ValueError:
            print_error("输入无效，请输入数值。")
            continue
        if math.isnan(value) or math.isinf(value):
            print_error("输入无效，请输入有限的数值。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入无效，数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入无效，数值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        text = read_input(f"{prompt} {hint}: ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("输入无效，请输入 y 或 n。")


def show_options(options: Sequence[str]) -> None:
    for idx, option in enumerate(options, start=1):
        print(f"  {idx}. {option}")


def ask_choice(options: Sequence[str], prompt: str = "请输入选项编号: ") -> int:
    """返回从 0 开始的选项索引。"""
    show_options(options)
    return ask_int(prompt, min_value=1, max_value=len(options)) - 1


def ask_multi_choice(options: Sequence[str],
                     prompt: str = "请输入选项编号（多个用逗号分隔）: ") -> List[int]:
    """返回去重并排序后的从 0 开始的索引列表。"""
    show_options(options)
    while True:
        text = read_input(prompt)
        tokens = [t.strip() for t in re.split(r"[,，]", text) if t.strip()]
        if not tokens:
            print_error("输入不能为空，请重新输入。")
            continue
        try:
            numbers = [int(t) for t in tokens]
        except ValueError:
            print_error("输入无效，请使用数字编号并以逗号分隔。")
            continue
        if any(n < 1 or n > len(options) for n in numbers):
            print_error("输入无效，存在超出范围的编号。")
            continue
        return sorted({n - 1 for n in numbers})


def show_columns(columns: Sequence[str]) -> None:
    for idx, name in enumerate(columns, start=1):
        print(f"  {idx}. {name}")


def resolve_column(token: str, columns: Sequence[str]) -> Optional[str]:
    token = token.strip()
    if not token:
        return None
    if token in columns:
        return token
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(columns):
            return columns[index - 1]
    return None


def ask_column(columns: Sequence[str], prompt: str = "请输入字段编号或名称: ") -> str:
    cols = list(columns)
    if not cols:
        raise ValueError("没有可选择的字段。")
    show_columns(cols)
    while True:
        text = read_input(prompt)
        column = resolve_column(text, cols)
        if column is None:
            print_error(f"输入无效，字段 '{text}' 不存在，请重新输入。")
            continue
        return column


def ask_columns(columns: Sequence[str],
                prompt: str = "请输入字段编号或名称（多个用逗号分隔）: ") -> List[str]:
    cols = list(columns)
    if not cols:
        raise ValueError("没有可选择的字段。")
    show_columns(cols)
    while True:
        text = read_input(prompt)
        tokens = [t for t in re.split(r"[,，]", text) if t.strip()]
        if not tokens:
            print_error("输入不能为空，请重新输入。")
            continue
        selected: List[str] = []
        valid = True
        for token in tokens:
            column = resolve_column(token, cols)
            if column is None:
                print_error(f"输入无效，字段 '{token.strip()}' 不存在，请重新输入。")
                valid = False
                break
            if column not in selected:
                selected.append(column)
        if valid:
            return selected


def ask_delimiter(prompt: str = "请选择分隔符: ") -> str:
    idx = ask_choice([label for _, label in DELIMITER_CHOICES], prompt)
    value = DELIMITER_CHOICES[idx][0]
    if value is not None:
        return value
    while True:
        custom = read_input("请输入自定义分隔符: ")
        if custom:
            return custom
        print_error("分隔符不能为空，请重新输入。")


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def print_dataframe(df: pd.DataFrame, max_rows: int = 20) -> None:
    if df.empty:
        print_info("数据为空。")
        return
    print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
