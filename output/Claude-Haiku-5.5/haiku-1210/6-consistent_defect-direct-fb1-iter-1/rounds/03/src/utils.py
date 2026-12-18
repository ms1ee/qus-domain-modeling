"""通用的命令行输入校验与输出工具函数。"""
from __future__ import annotations

import math
import re
from typing import List, Optional, Sequence

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_SHEET_NAMES = {"history"}


class UserCancel(Exception):
    """输入流结束（如 Ctrl+D / 文件结束）时抛出，用于安全退出程序。"""


def ask(prompt: str = "") -> str:
    """读取一行用户输入并去除首尾空白。"""
    try:
        return input(prompt).strip()
    except EOFError as exc:
        raise UserCancel() from exc


def ask_nonempty(prompt: str) -> str:
    """读取非空输入。"""
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        print("输入无效：内容不能为空。")


def ask_int(prompt: str, default: Optional[int] = None,
            minimum: Optional[int] = None, maximum: Optional[int] = None) -> int:
    """读取整数，支持默认值与范围校验。"""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return int(default)
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入无效：数值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入无效：数值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None,
              minimum: Optional[float] = None, exclusive_minimum: bool = False) -> float:
    """读取有限浮点数，支持默认值与下限校验。"""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数值。")
            continue
        if minimum is not None:
            if exclusive_minimum and value <= minimum:
                print(f"输入无效：数值必须大于 {minimum}。")
                continue
            if not exclusive_minimum and value < minimum:
                print(f"输入无效：数值不能小于 {minimum}。")
                continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    """读取是/否选择。"""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_choice(prompt: str, options: Sequence[str]) -> int:
    """展示编号选项并返回所选项的下标（从 0 开始）。"""
    for idx, option in enumerate(options, 1):
        print(f"  {idx}. {option}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("输入无效：请输入列表中的编号。")


def _resolve_column(token: str, names: List[str]) -> Optional[int]:
    """将编号或字段名解析为字段下标，无法解析返回 None。"""
    if token.isdigit() and 1 <= int(token) <= len(names):
        return int(token) - 1
    if token in names:
        return names.index(token)
    return None


def ask_column(df: pd.DataFrame, prompt: str, candidates: Optional[Sequence] = None) -> str:
    """读取单个字段（编号或字段名）。"""
    cols = list(candidates) if candidates is not None else list(df.columns)
    if not cols:
        raise ValueError("没有可选择的字段。")
    names = [str(c) for c in cols]
    print("可选字段：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    while True:
        raw = ask(prompt)
        if raw == "":
            print("输入无效：字段不能为空。")
            continue
        index = _resolve_column(raw, names)
        if index is None:
            print(f"输入无效：'{raw}' 不是有效的字段编号或名称。")
            continue
        return cols[index]


def ask_columns(df: pd.DataFrame, prompt: str, candidates: Optional[Sequence] = None,
                allow_empty: bool = False) -> list:
    """读取多个字段（逗号分隔的编号或字段名）。allow_empty 为 True 时允许直接回车返回空列表。"""
    cols = list(candidates) if candidates is not None else list(df.columns)
    if not cols:
        raise ValueError("没有可选择的字段。")
    names = [str(c) for c in cols]
    print("可选字段：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    while True:
        raw = ask(prompt)
        if raw == "":
            if allow_empty:
                return []
            print("输入无效：字段不能为空。")
            continue
        selected: list = []
        valid = True
        for part in re.split(r"[,，]", raw):
            part = part.strip()
            if not part:
                continue
            index = _resolve_column(part, names)
            if index is None:
                print(f"输入无效：'{part}' 不是有效的字段编号或名称。")
                valid = False
                break
            if cols[index] not in selected:
                selected.append(cols[index])
        if valid and selected:
            return selected
        if valid:
            print("输入无效：请至少选择一个字段。")


def parse_kv_pairs(text: str) -> dict:
    """解析 键=值 形式的映射文本，多个映射可用逗号、分号或换行分隔。"""
    parts = [p.strip() for p in re.split(r"[;,，；\n]", text) if p.strip()]
    if not parts:
        raise ValueError("映射内容不能为空。")
    result = {}
    for part in parts:
        if "=" not in part:
            raise ValueError(f"映射格式错误：'{part}'，应为 键=值 形式。")
        key, value = part.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key:
            raise ValueError(f"映射格式错误：'{part}' 的键不能为空。")
        result[key] = value
    return result


def sanitize_sheet_name(name) -> str:
    """将任意文本转换为合法的 Excel 工作表名称。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text[:MAX_SHEET_NAME_LENGTH].strip()
    if not text:
        return "Sheet"
    if text.lower() in _RESERVED_SHEET_NAMES:
        text = f"{text}_"
    return text


def sanitize_file_name(name, max_length: int = 100) -> str:
    """将任意文本转换为合法的文件名。"""
    text = _INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    text = text[:max_length].strip()
    return text or "output"


def print_frame(df: pd.DataFrame, max_rows: Optional[int] = None) -> None:
    """以表格形式打印 DataFrame，可限制显示行数。"""
    view = df if max_rows is None else df.head(max_rows)
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(view.to_string(index=False))
    if max_rows is not None and len(df) > max_rows:
        print(f"（共 {len(df)} 行，仅显示前 {max_rows} 行）")
