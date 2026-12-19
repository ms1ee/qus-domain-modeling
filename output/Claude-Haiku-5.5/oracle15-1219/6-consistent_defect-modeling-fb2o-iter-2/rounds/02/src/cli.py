"""命令行交互工具：统一的输入读取、输入校验与中文提示。"""

import math
import re
from typing import Callable, Dict, List, Optional, Sequence

import pandas as pd


class BackToMain(Exception):
    """用户输入 m，请求返回主菜单。"""


class SwitchModule(Exception):
    """用户输入 @编号，请求直接跳转到指定功能模块。"""

    def __init__(self, target: int):
        super().__init__(target)
        self.target = target


_BACK_KEYWORDS = {"m", "M"}
_SWITCH_PATTERN = re.compile(r"^@([1-6])$")


def ask(prompt: str) -> str:
    """读取一行输入，并处理全局导航指令。"""
    text = input(prompt).strip()
    if text in _BACK_KEYWORDS:
        raise BackToMain()
    matched = _SWITCH_PATTERN.match(text)
    if matched:
        raise SwitchModule(int(matched.group(1)))
    return text


def print_title(title: str) -> None:
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_hint() -> None:
    print("提示：输入 m 返回主菜单；输入 @编号(1-6) 可直接跳转到对应功能模块。")


def print_dataframe(df: Optional[pd.DataFrame], max_rows: Optional[int] = None) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    view = df if max_rows is None else df.head(max_rows)
    print(view.to_string(index=False))
    if max_rows is not None and len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def ask_choice(title: str, options: Sequence[str]) -> int:
    """显示编号菜单，返回 1 起始的选项编号。"""
    print_title(title)
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")
    while True:
        text = ask("请输入编号: ")
        if text.isdigit() and 1 <= int(text) <= len(options):
            return int(text)
        print(f"输入无效，请输入 1 到 {len(options)} 之间的编号。")


def _range_hint(min_value, max_value) -> str:
    if min_value is not None and max_value is not None:
        return f"{min_value} 到 {max_value} 之间"
    if min_value is not None:
        return f"不小于 {min_value}"
    return f"不大于 {max_value}"


def _ask_number(prompt, cast: Callable, type_label: str, default, min_value, max_value):
    hint = f"（默认: {default}）" if default is not None else ""
    while True:
        text = ask(f"{prompt}{hint}: ")
        if text == "" and default is not None:
            return default
        try:
            value = cast(text)
        except ValueError:
            print(f"输入无效，请输入{type_label}。")
            continue
        if isinstance(value, float) and not math.isfinite(value):
            print(f"输入无效，请输入{type_label}。")
            continue
        out_of_range = (min_value is not None and value < min_value) or (
            max_value is not None and value > max_value
        )
        if out_of_range:
            print(f"输入超出范围，请输入{_range_hint(min_value, max_value)}的{type_label}。")
            continue
        return value


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    return _ask_number(prompt, int, "整数", default, min_value, max_value)


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    return _ask_number(prompt, float, "数值", default, min_value, max_value)


def ask_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    hint = f"（默认: {default}）" if default is not None else ""
    while True:
        text = ask(f"{prompt}{hint}: ")
        if text:
            return text
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_yes_no(prompt: str, default: Optional[bool] = None) -> bool:
    hint = {True: "[Y/n]", False: "[y/N]", None: "[y/n]"}[default]
    while True:
        text = ask(f"{prompt} {hint}: ").lower()
        if text == "" and default is not None:
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_columns(columns: List[str], prompt: str, labels: Optional[Dict[str, str]] = None,
                min_count: int = 1, max_count: Optional[int] = None) -> List[str]:
    """让用户通过编号或字段名选择一个或多个字段（多个之间用逗号分隔）。"""
    columns = list(columns)
    print(prompt)
    for index, name in enumerate(columns, start=1):
        extra = f"（{labels[name]}）" if labels and name in labels else ""
        print(f"  {index}. {name} {extra}")
    while True:
        text = ask("请输入字段编号或名称（多个用逗号分隔）: ")
        tokens = [t.strip() for t in re.split(r"[,，]", text) if t.strip()]
        if not tokens:
            print("请至少输入一个字段。")
            continue
        selected: List[str] = []
        error = None
        for token in tokens:
            if token in columns:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(columns):
                name = columns[int(token) - 1]
            else:
                error = f"字段不存在或编号无效：{token}"
                break
            if name not in selected:
                selected.append(name)
        if error:
            print(f"{error}，请重新输入。")
            continue
        if len(selected) < min_count:
            print(f"至少需要选择 {min_count} 个字段，请重新输入。")
            continue
        if max_count is not None and len(selected) > max_count:
            print(f"最多只能选择 {max_count} 个字段，请重新输入。")
            continue
        return selected
