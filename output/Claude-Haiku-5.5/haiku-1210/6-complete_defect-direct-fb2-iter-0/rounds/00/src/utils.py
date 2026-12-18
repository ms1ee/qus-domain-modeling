"""通用工具：交互输入校验、导航指令与打印辅助函数。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import pandas as pd
from pandas.api import types as ptypes

# 导航指令：可在任意输入位置使用
NAV_TOKENS: Dict[str, str] = {
    "!m": "main",
    "!h": "history",
    "!q": "quit",
    **{f"!{i}": str(i) for i in range(1, 6)},
}


class NavigationRequest(Exception):
    """用户请求导航（返回主菜单、切换功能、查看历史或退出）时抛出的异常。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def print_error(message: str) -> None:
    print(f"【错误】{message}")


def print_info(message: str) -> None:
    print(f"【提示】{message}")


def print_title(title: str) -> None:
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_df(df: Optional[pd.DataFrame], max_rows: int = 50) -> None:
    if df is None or df.empty:
        print("(无数据)")
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def print_dict(data: Dict[str, Any], indent: int = 0) -> None:
    pad = "  " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 1)
        else:
            print(f"{pad}{key}: {value}")


def ask(prompt: str, allow_empty: bool = False) -> str:
    """读取一行用户输入，处理导航指令与空输入。"""
    while True:
        try:
            raw = input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            raise NavigationRequest("quit")
        text = raw.strip()
        key = text.lower()
        if key in NAV_TOKENS:
            raise NavigationRequest(NAV_TOKENS[key])
        if text or allow_empty:
            return text
        print_error("输入不能为空，请重新输入。")


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        text = ask(prompt, allow_empty=default is not None)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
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


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    while True:
        text = ask(f"{prompt} (y/n): ", allow_empty=True).lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y/n 或 是/否。")


def ask_choice(prompt: str, options: Sequence[str], default_index: Optional[int] = None) -> int:
    """展示编号选项并返回所选项的 0 基索引。"""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        text = ask(prompt, allow_empty=default_index is not None)
        if text == "" and default_index is not None:
            return default_index
        if not text.isdigit() or not 1 <= int(text) <= len(options):
            print_error(f"请输入 1 到 {len(options)} 之间的有效编号。")
            continue
        return int(text) - 1


def _candidate_columns(df: pd.DataFrame, numeric: bool) -> List[Any]:
    if not numeric:
        return list(df.columns)
    return [c for c in df.columns
            if ptypes.is_numeric_dtype(df[c]) and not ptypes.is_bool_dtype(df[c])]


def ask_column(df: pd.DataFrame, prompt: str, numeric: bool = False) -> str:
    candidates = _candidate_columns(df, numeric)
    if not candidates:
        raise ValueError("没有符合条件的字段（需要数值字段）。" if numeric else "数据中没有字段。")
    idx = ask_choice(prompt, [str(c) for c in candidates])
    return candidates[idx]


def ask_columns(df: pd.DataFrame, prompt: str, numeric: bool = False) -> List[Any]:
    candidates = _candidate_columns(df, numeric)
    if not candidates:
        raise ValueError("没有符合条件的字段（需要数值字段）。" if numeric else "数据中没有字段。")
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}")
    print("  提示：输入“全部”选择全部字段；多个编号用逗号分隔，例如 1,3")
    while True:
        text = ask(prompt).replace("，", ",").strip()
        if text in ("全部", "all", "ALL"):
            return list(candidates)
        parts = [p.strip() for p in text.split(",") if p.strip()]
        if not parts or not all(p.isdigit() and 1 <= int(p) <= len(candidates) for p in parts):
            print_error(f"请输入有效编号（1-{len(candidates)}），多个编号用逗号分隔，或输入“全部”。")
            continue
        chosen: List[Any] = []
        for p in parts:
            column = candidates[int(p) - 1]
            if column not in chosen:
                chosen.append(column)
        return chosen
