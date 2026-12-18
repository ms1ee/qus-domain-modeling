"""通用工具：交互式输入与校验、字段类型识别、表格输出与路径常量。"""
import math
import os
import re
import warnings

import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"

MAIN_TARGETS = ("1", "2", "3", "4", "5", "6")


class NavigateTo(Exception):
    """用户输入 @编号 直接切换功能时抛出，由主循环捕获并跳转。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def prompt(message):
    """统一的输入入口：处理 @编号 全局跳转指令。"""
    while True:
        raw = input(message).strip()
        if raw.startswith("@"):
            target = raw[1:].strip()
            if target == "0":
                raise NavigateTo("main")
            if target in MAIN_TARGETS:
                raise NavigateTo(target)
            print("输入错误：功能跳转请使用 @1 至 @6，返回主菜单请使用 @0。")
            continue
        return raw


def prompt_nonempty(message):
    while True:
        raw = prompt(f"{message}: ")
        if raw:
            return raw
        print("输入错误：内容不能为空，请重新输入。")


def prompt_text(message, default=""):
    suffix = f"（默认：{default}）" if default else ""
    raw = prompt(f"{message}{suffix}: ")
    return raw if raw else default


def prompt_int(message, default=None, min_value=None, max_value=None):
    suffix = f"（默认：{default}）" if default is not None else ""
    while True:
        raw = prompt(f"{message}{suffix}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：请输入不大于 {max_value} 的整数。")
            continue
        return value


def prompt_float(message, default=None, min_value=None, max_value=None):
    suffix = f"（默认：{default}）" if default is not None else ""
    while True:
        raw = prompt(f"{message}{suffix}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数值。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入错误：请输入有限的数值。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：请输入不小于 {min_value} 的数值。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：请输入不大于 {max_value} 的数值。")
            continue
        return value


def prompt_yes_no(message, default=True):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = prompt(f"{message} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def prompt_choice(message, options):
    """展示编号列表，返回用户所选选项的下标（从 0 开始）。"""
    print(f"{message}：")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    while True:
        raw = prompt("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("输入错误：请输入列表中有效的编号。")


def resolve_columns(raw, columns, multiple=False):
    """将用户输入（字段名或编号，多个用逗号分隔）解析为字段名。"""
    parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
    if not parts:
        raise ValueError("请输入至少一个字段。")
    if not multiple and len(parts) != 1:
        raise ValueError("只能选择一个字段。")
    resolved = []
    for part in parts:
        if part in columns:
            column = part
        elif part.isdigit() and 1 <= int(part) <= len(columns):
            column = columns[int(part) - 1]
        else:
            raise ValueError(f"字段不存在：{part}")
        if column not in resolved:
            resolved.append(column)
    return resolved if multiple else resolved[0]


def prompt_columns(message, columns, multiple=False):
    """展示字段列表并让用户选择（支持编号或字段名）。"""
    if not columns:
        raise ValueError("没有可选的字段。")
    print("可选字段：")
    for number, column in enumerate(columns, start=1):
        print(f"  {number}. {column}")
    while True:
        raw = prompt(f"{message}: ")
        try:
            return resolve_columns(raw, columns, multiple)
        except ValueError as exc:
            print(f"输入错误：{exc}")


def is_date_like(sample):
    """判断样本是否大多可解析为日期。"""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample.astype(str), errors="coerce", format="mixed")
    except (TypeError, ValueError, OverflowError):
        return False
    return bool(parsed.notna().mean() >= 0.9)


def detect_field_type(series):
    """识别字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    sample = non_null.head(200)
    try:
        numeric_ratio = float(pd.to_numeric(sample, errors="coerce").notna().mean())
    except (TypeError, ValueError):
        numeric_ratio = 0.0
    if numeric_ratio >= 0.95:
        return TYPE_NUMERIC
    if is_date_like(sample):
        return TYPE_DATE
    return TYPE_CATEGORICAL


def numeric_columns(df):
    """返回数据集中所有数值型字段名。"""
    return [str(c) for c in df.columns if detect_field_type(df[c]) == TYPE_NUMERIC]


def print_dataframe(df, title=None, max_rows=200):
    """以文本表格形式输出 DataFrame。"""
    if title:
        print(f"\n--- {title} ---")
    if len(df) == 0:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"...（仅显示前 {max_rows} 行，共 {len(df)} 行）")
