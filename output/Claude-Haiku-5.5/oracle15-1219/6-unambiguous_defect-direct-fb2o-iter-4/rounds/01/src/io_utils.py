"""命令行输入输出工具：输入校验、导航指令与格式化输出。"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from . import config


class NavigationSignal(Exception):
    """用户通过导航指令切换界面时抛出的信号基类。"""


class ReturnToMain(NavigationSignal):
    """返回主菜单。"""


class QuitProgram(NavigationSignal):
    """退出程序。"""


class SwitchModule(NavigationSignal):
    """直接切换到指定功能模块。"""

    def __init__(self, target: int) -> None:
        super().__init__(target)
        self.target = target


NAV_HINT = "导航指令：:m 返回主菜单 | :q 退出程序 | :f数字 直接切换功能（如 :f2）"


def _parse_navigation(text: str) -> str:
    stripped = text.strip()
    lowered = stripped.lower()
    if lowered == ":m":
        raise ReturnToMain()
    if lowered == ":q":
        raise QuitProgram()
    if lowered.startswith(":f") and lowered[2:].isdigit():
        raise SwitchModule(int(lowered[2:]))
    return stripped


def ask(prompt: str) -> str:
    """读取一行输入并处理导航指令。"""
    try:
        raw = input(prompt)
    except (EOFError, KeyboardInterrupt):
        raise QuitProgram() from None
    return _parse_navigation(raw)


def print_title(text: str) -> None:
    print(f"\n========== {text} ==========")


def print_info(text: str) -> None:
    print(text)


def print_error(text: str) -> None:
    print(f"错误：{text}")


def print_success(text: str) -> None:
    print(f"成功：{text}")


def print_dataframe(df: pd.DataFrame, max_rows: int = config.PRINT_MAX_ROWS) -> None:
    """打印 DataFrame 的前若干行。"""
    if df is None or df.empty:
        print("（无数据）")
        return
    shown = df.head(max_rows)
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(shown.to_string(index=False))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def _fmt_scalar(value: Any) -> str:
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        return f"{value:.4f}"
    return str(value)


def format_obj(obj: Any, indent: int = 0) -> str:
    """将字典、列表或标量转换为便于阅读的文本。"""
    pad = " " * indent
    if isinstance(obj, dict):
        lines: list[str] = []
        for key, value in obj.items():
            if isinstance(value, dict):
                lines.append(f"{pad}{key}:")
                lines.append(format_obj(value, indent + 2))
            elif isinstance(value, pd.DataFrame):
                lines.append(f"{pad}{key}:")
                lines.append(value.head(config.PRINT_MAX_ROWS).to_string(index=False))
            else:
                lines.append(f"{pad}{key}: {_fmt_scalar(value)}")
        return "\n".join(lines) if lines else f"{pad}(空)"
    if isinstance(obj, (list, tuple)):
        if not obj:
            return f"{pad}(空)"
        return pad + ", ".join(_fmt_scalar(x) for x in obj)
    if isinstance(obj, pd.DataFrame):
        return obj.head(config.PRINT_MAX_ROWS).to_string(index=False)
    return pad + _fmt_scalar(obj)


def ask_nonempty(prompt: str, error: str = "输入不能为空，请重新输入。") -> str:
    while True:
        value = ask(prompt)
        if value:
            return value
        print_error(error)


def ask_text(prompt: str, default: str = "") -> str:
    """允许为空的文本输入，为空时返回默认值。"""
    raw = ask(prompt)
    return raw if raw else default


def ask_int(prompt: str, default: int | None = None,
            min_value: int | None = None, max_value: int | None = None) -> int:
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


def ask_float(prompt: str, default: float | None = None,
              min_value: float | None = None, max_value: float | None = None) -> float:
    while True:
        raw = ask(prompt)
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
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y（是）或 n（否）。")


def ask_choice(title: str, options: list[tuple[str, str]],
               prompt: str = "请输入功能编号: ") -> str:
    """显示编号菜单并返回所选编号（字符串）。"""
    print_title(title)
    for key, label in options:
        print(f"  {key}. {label}")
    print(f"  {NAV_HINT}")
    valid = {key.lower(): key for key, _ in options}
    while True:
        raw = ask(prompt).strip().lower()
        if raw in valid:
            return valid[raw]
        print_error(f"无效的选项“{raw}”，请输入菜单中列出的编号。")


def show_columns(columns: Iterable[Any]) -> None:
    columns = list(columns)
    print("可选字段：")
    for idx, col in enumerate(columns, 1):
        print(f"  {idx:>3}. {col}")


def _resolve_column(token: str, columns: list[Any]) -> Any:
    token = token.strip()
    if token.isdigit():
        idx = int(token)
        if 1 <= idx <= len(columns):
            return columns[idx - 1]
        raise ValueError(f"字段编号 {token} 超出范围（1-{len(columns)}）。")
    for col in columns:
        if str(col) == token:
            return col
    raise ValueError(f"字段“{token}”不存在或不在可选范围内。")


def ask_column(columns: Iterable[Any], prompt: str = "请选择字段（编号或名称）: ") -> Any:
    cols = list(columns)
    if not cols:
        raise ValueError("没有可选的字段。")
    show_columns(cols)
    while True:
        raw = ask(prompt)
        try:
            if not raw:
                raise ValueError("输入不能为空。")
            return _resolve_column(raw, cols)
        except ValueError as exc:
            print_error(str(exc))


def ask_columns(columns: Iterable[Any], prompt: str = "请选择字段（多个用逗号分隔）: ",
                min_count: int = 1) -> list[Any]:
    cols = list(columns)
    if not cols:
        raise ValueError("没有可选的字段。")
    show_columns(cols)
    while True:
        raw = ask(prompt)
        try:
            tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
            if not tokens:
                raise ValueError("输入不能为空。")
            selected: list[Any] = []
            for token in tokens:
                col = _resolve_column(token, cols)
                if col not in selected:
                    selected.append(col)
            if len(selected) < min_count:
                raise ValueError(f"至少需要选择 {min_count} 个字段。")
            return selected
        except ValueError as exc:
            print_error(str(exc))


def ask_path(prompt: str, must_exist: bool = True) -> str:
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if not raw:
            print_error("路径不能为空，请重新输入。")
            continue
        if must_exist and not Path(raw).is_file():
            print_error(f"文件不存在：{raw}")
            continue
        return raw
