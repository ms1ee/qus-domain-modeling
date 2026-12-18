"""输入校验与全局命令处理：所有用户输入均经过校验，错误输入给出中文提示。"""
from __future__ import annotations

import codecs
import math
import os
import re

import pandas as pd

from src.analysis import is_numeric_column


class BackToMain(Exception):
    """返回主菜单（输入 /m）。"""


class QuitApp(Exception):
    """退出程序（输入 /q）。"""


class ShowHistory(Exception):
    """查看操作历史（输入 /h）。"""


class SwitchModule(Exception):
    """直接切换到指定功能模块（输入 /1 至 /6）。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


CONTROL_EXCEPTIONS = (BackToMain, QuitApp, ShowHistory, SwitchModule, EOFError)
MODULE_KEYS = ("1", "2", "3", "4", "5", "6")


def ask(prompt: str) -> str:
    """读取一行输入并处理全局命令。"""
    text = input(prompt).strip()
    if text == "/m":
        raise BackToMain()
    if text == "/q":
        raise QuitApp()
    if text == "/h":
        raise ShowHistory()
    if len(text) == 2 and text[0] == "/" and text[1] in MODULE_KEYS:
        raise SwitchModule(text[1])
    return text


def ask_choice(prompt: str, valid_keys) -> str:
    keys = [str(k) for k in valid_keys]
    while True:
        raw = ask(prompt)
        if raw in keys:
            return raw
        print(f"输入无效：请输入 {' / '.join(keys)} 中的一个编号。")


def ask_int(prompt: str, min_value: int | None = None, max_value: int | None = None, default: int | None = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value: float | None = None, default: float | None = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_text(prompt: str, allow_empty: bool = False, default: str | None = None) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入无效：内容不能为空。")
            continue
        return raw


def ask_path(prompt: str, exts: tuple | None = None, must_exist: bool = True) -> str:
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if not raw:
            print("输入无效：路径不能为空。")
            continue
        if exts and os.path.splitext(raw)[1].lower() not in exts:
            print(f"输入无效：仅支持 {', '.join(exts)} 格式。")
            continue
        if must_exist and not os.path.isfile(raw):
            print("输入无效：文件不存在，请重新输入。")
            continue
        return os.path.abspath(raw)


def ask_output_path(prompt: str, default: str, ext: str) -> str:
    raw = ask(prompt).strip().strip('"').strip("'")
    if raw == "":
        raw = default
    if not raw.lower().endswith(ext):
        raw += ext
    return os.path.abspath(raw)


def ask_encoding(prompt: str, default: str = "utf-8-sig") -> str:
    while True:
        raw = ask(prompt) or default
        try:
            codecs.lookup(raw)
            return raw
        except LookupError:
            print("输入无效：不支持的编码格式，例如 utf-8、utf-8-sig、gbk。")


def ask_index(prompt: str, count: int) -> int:
    """返回 0 起始的索引（用户输入 1 起始的编号）。"""
    return ask_int(prompt, 1, count) - 1


def ask_index_list(prompt: str, count: int) -> list[int]:
    """返回去重后的 0 起始索引列表。"""
    while True:
        raw = ask(prompt)
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        if tokens and all(t.isdigit() and 1 <= int(t) <= count for t in tokens):
            result: list[int] = []
            for t in tokens:
                idx = int(t) - 1
                if idx not in result:
                    result.append(idx)
            return result
        print(f"输入无效：请输入 1 到 {count} 之间的编号，多个编号请用逗号分隔。")


def _candidate_columns(df: pd.DataFrame, numeric: bool) -> list:
    if numeric:
        return [c for c in df.columns if is_numeric_column(df[c])]
    return list(df.columns)


def _print_columns(cols: list) -> None:
    print("可选字段：")
    for i, col in enumerate(cols, 1):
        print(f"  {i}. {col}")


def ask_column(df: pd.DataFrame, prompt: str, numeric: bool = False):
    cols = _candidate_columns(df, numeric)
    if not cols:
        raise ValueError("当前数据中没有可选的" + ("数值" if numeric else "") + "字段。")
    _print_columns(cols)
    lookup = {str(c): c for c in cols}
    while True:
        raw = ask(prompt)
        if raw in lookup:
            return lookup[raw]
        if raw.isdigit() and 1 <= int(raw) <= len(cols):
            return cols[int(raw) - 1]
        print("输入无效：请输入有效的字段编号或字段名。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric: bool = False, allow_empty: bool = False) -> list:
    cols = _candidate_columns(df, numeric)
    if not cols:
        raise ValueError("当前数据中没有可选的" + ("数值" if numeric else "") + "字段。")
    _print_columns(cols)
    lookup = {str(c): c for c in cols}
    while True:
        raw = ask(prompt)
        if raw == "":
            if allow_empty:
                return []
            print("输入无效：请至少选择一个字段。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        result: list = []
        valid = True
        for token in tokens:
            if token in lookup:
                col = lookup[token]
            elif token.isdigit() and 1 <= int(token) <= len(cols):
                col = cols[int(token) - 1]
            else:
                print(f"输入无效：未找到字段“{token}”。")
                valid = False
                break
            if col not in result:
                result.append(col)
        if valid and result:
            return result
        if valid:
            print("输入无效：请至少选择一个字段。")
