"""命令行输入校验工具与导航信号。"""
import math
import re
from typing import List

import pandas as pd

from data_loader import is_numeric_field


class ValidationError(Exception):
    """用户输入不合法。"""


class NavigationSignal(Exception):
    """导航信号基类。"""


class ReturnToMain(NavigationSignal):
    """返回主菜单（输入 /m）。"""


class JumpTo(NavigationSignal):
    """直接跳转到指定主菜单功能（输入 /编号）。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    """读取一行输入，去除首尾空白；处理导航指令 /m 与 /编号。"""
    text = input(prompt).strip()
    lowered = text.lower()
    if lowered == "/m":
        raise ReturnToMain()
    if lowered.startswith("/") and lowered[1:].isdigit():
        raise JumpTo(lowered[1:])
    return text


def ask_choice(prompt: str, choices) -> str:
    valid = [str(c) for c in choices]
    while True:
        text = ask(prompt)
        if text in valid:
            return text
        print(f"输入无效，请从 {' / '.join(valid)} 中选择。")


def ask_int(prompt: str, min_value=None, max_value=None, default=None) -> int:
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，取值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，取值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value=None, max_value=None, exclusive_min: bool = False) -> float:
    while True:
        text = ask(prompt)
        try:
            value = float(text)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入无效，请输入有限的数值。")
            continue
        if min_value is not None:
            too_small = value <= min_value if exclusive_min else value < min_value
            if too_small:
                print(f"输入无效，数值必须{'大于' if exclusive_min else '不小于'} {min_value}。")
                continue
        if max_value is not None and value > max_value:
            print(f"输入无效，数值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "y/n，默认 y" if default else "y/n，默认 n"
    while True:
        text = ask(f"{prompt} [{hint}]：").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def resolve_column(df: pd.DataFrame, text: str, numeric_only: bool = False) -> str:
    """按字段名或字段编号（从 1 开始）解析字段。"""
    if not text:
        raise ValidationError("字段不能为空。")
    if text in df.columns:
        col = text
    elif text.isdigit() and 1 <= int(text) <= len(df.columns):
        col = df.columns[int(text) - 1]
    else:
        raise ValidationError(f"字段不存在：{text}")
    if numeric_only and not is_numeric_field(df[col]):
        raise ValidationError(f"字段 {col} 不是数值字段。")
    return col


def parse_column_list(df: pd.DataFrame, text: str, numeric_only: bool = False) -> List[str]:
    items = [item.strip() for item in re.split(r"[,，]", text) if item.strip()]
    if not items:
        raise ValidationError("字段不能为空。")
    result: List[str] = []
    for item in items:
        col = resolve_column(df, item, numeric_only)
        if col not in result:
            result.append(col)
    return result


def parse_index_list(text: str, count: int) -> List[int]:
    """解析逗号分隔的编号（从 1 开始），返回从 0 开始的索引列表。"""
    items = [item.strip() for item in re.split(r"[,，\s]+", text) if item.strip()]
    if not items:
        raise ValidationError("编号不能为空。")
    indexes: List[int] = []
    for item in items:
        if not item.isdigit() or not 1 <= int(item) <= count:
            raise ValidationError(f"编号无效：{item}，有效范围为 1-{count}。")
        idx = int(item) - 1
        if idx not in indexes:
            indexes.append(idx)
    return indexes


def parse_mapping_text(text: str) -> dict:
    """解析枚举值映射，格式为 原值=新值，多组用逗号分隔。"""
    if not text.strip():
        raise ValidationError("映射关系不能为空，格式为 原值=新值。")
    mapping = {}
    for item in re.split(r"[,，]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValidationError(f"映射项格式错误：{item}，应为 原值=新值。")
        source, target = (part.strip() for part in item.split("=", 1))
        if not source:
            raise ValidationError("原值不能为空。")
        if source in mapping:
            raise ValidationError(f"原值重复：{source}")
        mapping[source] = target
    if not mapping:
        raise ValidationError("映射关系不能为空，格式为 原值=新值。")
    return mapping
