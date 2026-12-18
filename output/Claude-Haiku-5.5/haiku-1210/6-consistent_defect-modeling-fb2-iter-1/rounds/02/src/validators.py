"""输入校验模块：所有用户输入均经过校验，错误输入给出中文提示。"""
from __future__ import annotations

import math
import os
import re
from typing import List, Optional, Sequence, Tuple

from analysis import detect_data_type


class SwitchMenu(BaseException):
    """用户输入 !1~!6 或 !m 时抛出，用于在任意菜单直接切换功能。
    继承 BaseException，避免被普通异常处理误捕获。"""

    def __init__(self, target: int) -> None:
        super().__init__(target)
        self.target = target


_SWITCH_PATTERN = re.compile(r"^!([1-6m])$", re.IGNORECASE)
_YES = {"y", "yes", "是"}
_NO = {"n", "no", "否"}


def ask(prompt: str) -> str:
    raw = input(prompt).strip()
    matched = _SWITCH_PATTERN.match(raw)
    if matched:
        token = matched.group(1).lower()
        raise SwitchMenu(0 if token == "m" else int(token))
    return raw


def show_error(message: str) -> None:
    print(f"错误：{message}")


def ask_int(prompt: str, min_value: Optional[int] = None, max_value: Optional[int] = None,
            default: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            show_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            show_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            show_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value: Optional[float] = None, max_value: Optional[float] = None,
              min_exclusive: bool = False) -> float:
    while True:
        raw = ask(prompt)
        try:
            value = float(raw)
        except ValueError:
            show_error("请输入有效的数值。")
            continue
        if math.isnan(value) or math.isinf(value):
            show_error("数值必须为有限数字。")
            continue
        if min_value is not None:
            if min_exclusive and value <= min_value:
                show_error(f"输入值必须大于 {min_value}。")
                continue
            if not min_exclusive and value < min_value:
                show_error(f"输入值不能小于 {min_value}。")
                continue
        if max_value is not None and value > max_value:
            show_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str) -> bool:
    while True:
        raw = ask(prompt).lower()
        if raw in _YES:
            return True
        if raw in _NO:
            return False
        show_error("请输入 y（是）或 n（否）。")


def ask_choice(prompt: str, options: Sequence[Tuple[str, str]]) -> str:
    """options 为 (显示文本, 返回值) 列表，返回所选项的返回值。"""
    for idx, (label, _) in enumerate(options, 1):
        print(f"  {idx}. {label}")
    index = ask_int(prompt, 1, len(options))
    return options[index - 1][1]


def ask_text(prompt: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            show_error("输入不能为空。")
            continue
        return raw


def ask_file_path(prompt: str, extensions: Optional[Sequence[str]] = None,
                  must_exist: bool = True) -> str:
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if not raw:
            show_error("文件路径不能为空。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            show_error(f"仅支持以下格式：{', '.join(extensions)}")
            continue
        if must_exist and not os.path.isfile(raw):
            show_error("文件不存在，请重新输入。")
            continue
        return raw


def parse_index_list(text: str, count: int) -> List[int]:
    """解析工作表编号（1 起始，逗号分隔，或 all），返回 0 起始索引列表。"""
    text = text.strip().lower()
    if text in ("all", "全部"):
        return list(range(count))
    result: List[int] = []
    for part in re.split(r"[,，\s]+", text):
        if not part:
            continue
        if not part.isdigit():
            raise ValueError(f"'{part}' 不是有效的编号。")
        number = int(part)
        if not 1 <= number <= count:
            raise ValueError(f"编号 {number} 超出范围（1-{count}）。")
        if number - 1 not in result:
            result.append(number - 1)
    if not result:
        raise ValueError("请至少输入一个编号。")
    return result


def ask_index_list(prompt: str, count: int) -> List[int]:
    while True:
        raw = ask(prompt)
        try:
            return parse_index_list(raw, count)
        except ValueError as exc:
            show_error(str(exc))


def _candidates(df, numeric_only: bool) -> list:
    if not numeric_only:
        return list(df.columns)
    return [c for c in df.columns if detect_data_type(df[c]) == "numerical"]


def _print_candidates(candidates: list) -> None:
    print("可选字段：")
    for idx, col in enumerate(candidates, 1):
        print(f"  {idx}. {col}")


def _resolve_one(raw: str, candidates: list):
    raw = raw.strip()
    if raw == "":
        raise ValueError("字段不能为空。")
    for col in candidates:
        if str(col) == raw:
            return col
    if raw.isdigit():
        number = int(raw)
        if 1 <= number <= len(candidates):
            return candidates[number - 1]
        raise ValueError(f"编号超出范围（1-{len(candidates)}）。")
    raise ValueError(f"字段 '{raw}' 不存在或不符合条件。")


def ask_column(df, prompt: str, numeric_only: bool = False):
    """选择单个字段，返回字段名；无可选字段时返回 None。"""
    candidates = _candidates(df, numeric_only)
    if not candidates:
        show_error("没有符合条件的字段。")
        return None
    _print_candidates(candidates)
    while True:
        raw = ask(prompt)
        try:
            return _resolve_one(raw, candidates)
        except ValueError as exc:
            show_error(str(exc))


def ask_columns(df, prompt: str, numeric_only: bool = False) -> list:
    """选择多个字段（逗号分隔，输入 all 表示全部）；无可选字段时返回空列表。"""
    candidates = _candidates(df, numeric_only)
    if not candidates:
        show_error("没有符合条件的字段。")
        return []
    _print_candidates(candidates)
    while True:
        raw = ask(prompt)
        if raw.lower() in ("all", "全部"):
            return list(candidates)
        try:
            parts = [p for p in re.split(r"[,，]", raw) if p.strip()]
            if not parts:
                raise ValueError("请至少选择一个字段。")
            result = []
            for part in parts:
                col = _resolve_one(part, candidates)
                if col not in result:
                    result.append(col)
            return result
        except ValueError as exc:
            show_error(str(exc))
