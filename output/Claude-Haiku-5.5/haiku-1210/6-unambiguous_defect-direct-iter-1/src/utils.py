"""命令行交互、输入校验与结果显示的通用工具函数。"""
import math
import os
import re

import pandas as pd
from pandas.api.types import is_numeric_dtype

CONNECTOR_ALIASES = {"空格": " ", "\\t": "\t", "tab": "\t", "\\n": "\n"}


class ExitRequest(Exception):
    """用户请求退出程序或输入流结束时抛出。"""


def ask(prompt):
    """读取一行用户输入（去除首尾空白）。"""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequest()


def print_title(text):
    line = "=" * 56
    print(f"\n{line}\n{text}\n{line}")


def print_info(text):
    print(f"[提示] {text}")


def print_error(text):
    print(f"[错误] {text}")


def _hint(default):
    return f"（默认：{default}）" if default is not None else ""


def ask_text(prompt, default=None, allow_empty=False):
    """读取文本输入。"""
    while True:
        raw = ask(f"{prompt}{_hint(default)}: ")
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print_error("输入不能为空，请重新输入。")


def ask_path(prompt, must_exist=True):
    """读取文件路径，并校验文件是否存在。"""
    while True:
        raw = ask_text(prompt).strip('"').strip("'")
        if must_exist and not os.path.isfile(raw):
            print_error(f"文件不存在：{raw}")
            continue
        return raw


def ask_int(prompt, default=None, min_value=None, max_value=None):
    """读取整数并校验范围。"""
    while True:
        raw = ask(f"{prompt}{_hint(default)}: ")
        if raw == "" and default is not None:
            return int(default)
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


def ask_float(prompt, default=None, min_value=None, max_value=None):
    """读取浮点数并校验范围。"""
    while True:
        raw = ask(f"{prompt}{_hint(default)}: ")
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


def ask_yes_no(prompt, default=False):
    """读取是/否选择。"""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = ask(f"{prompt} ({hint}): ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y（是）或 n（否）。")


def ask_choice(prompt, choices):
    """从选项列表中选择。choices 为 (值, 显示文本) 元组列表，返回选中项的值。"""
    print(prompt)
    for i, (_, label) in enumerate(choices, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1][0]
        print_error(f"请输入 1 到 {len(choices)} 之间的编号。")


def _resolve_token(eligible, token):
    if token in eligible:
        return token
    if token.isdigit() and 1 <= int(token) <= len(eligible):
        return eligible[int(token) - 1]
    return None


def ask_columns(df, prompt, numeric_only=False, allow_empty=False, single=False):
    """选择一个或多个字段（支持编号或字段名，逗号分隔）。返回字段名列表。"""
    names = [str(c) for c in df.columns]
    eligible = [n for n in names if not numeric_only or is_numeric_dtype(df[n])]
    if not eligible:
        raise ValueError("当前数据中没有符合条件的字段。")
    print("可选字段：")
    for i, name in enumerate(eligible, 1):
        print(f"  {i}. {name}")
    while True:
        hint = "（可留空跳过）" if allow_empty else ""
        raw = ask(f"{prompt}{hint}: ")
        if not raw:
            if allow_empty:
                return []
            print_error("请至少选择一个字段。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        selected = []
        bad = None
        for token in tokens:
            col = _resolve_token(eligible, token)
            if col is None:
                bad = token
                break
            if col not in selected:
                selected.append(col)
        if bad is not None:
            print_error(f"字段不存在或不符合要求：{bad}")
            continue
        if not selected:
            print_error("未识别到有效字段，请重新输入。")
            continue
        if single and len(selected) != 1:
            print_error("本步骤只能选择一个字段。")
            continue
        return selected


def ask_column(df, prompt, numeric_only=False):
    """选择单个字段，返回字段名。"""
    return ask_columns(df, prompt, numeric_only=numeric_only, single=True)[0]


def parse_index_selection(text, total):
    """解析工作表编号输入（如 '1,3' 或 'all'），返回 0 基索引列表。"""
    text = text.strip().lower()
    if text == "all":
        return list(range(total))
    indexes = []
    for token in re.split(r"[,，\s]+", text):
        if not token:
            continue
        if not token.isdigit():
            raise ValueError(f"无效的编号：{token}")
        number = int(token)
        if not 1 <= number <= total:
            raise ValueError(f"编号超出范围：{number}（应在 1 到 {total} 之间）")
        if number - 1 not in indexes:
            indexes.append(number - 1)
    if not indexes:
        raise ValueError("请输入至少一个工作表编号。")
    return indexes


def parse_connector(text):
    """将用户输入的连接符转换为实际字符（支持 空格、\\t 等别名）。"""
    text = text.strip()
    return CONNECTOR_ALIASES.get(text.lower(), text)


def print_dataframe(df, max_rows=20):
    """打印 DataFrame 前若干行。"""
    if df is None:
        print("（无数据）")
        return
    if len(df) == 0:
        print("（无数据行）")
        print("字段：" + ", ".join(str(c) for c in df.columns))
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def print_dict(data, indent=0):
    """递归打印字典形式的结果。"""
    pad = " " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 2)
        elif isinstance(value, (list, tuple)):
            text = ", ".join(str(v) for v in value) if value else "无"
            print(f"{pad}{key}: {text}")
        elif isinstance(value, float):
            print(f"{pad}{key}: {value:.4f}")
        else:
            print(f"{pad}{key}: {value}")
