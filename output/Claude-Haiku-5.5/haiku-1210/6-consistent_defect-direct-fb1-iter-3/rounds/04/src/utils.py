"""通用工具：交互输入校验、字段类型识别与命名清洗。"""

import math
import re
import warnings

import pandas as pd

CATEGORY_THRESHOLD = 10
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
_NUMERIC_TEXT = re.compile(r"^[+-]?\d+(\.\d+)?$")


def ask(prompt):
    """读取一行用户输入，输入流结束时退出程序。"""
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n检测到输入结束，程序已退出。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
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


def ask_float(prompt, default=None, min_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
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
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        return value


def ask_choice(prompt, options, default=None):
    """显示选项并返回用户选择的键。options: {键: 说明}。"""
    print(prompt)
    for key, label in options.items():
        print(f"  {key}. {label}")
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"请输入选项编号{hint}: ")
        if raw == "" and default is not None:
            return default
        if raw in options:
            return raw
        print("输入无效：请从上述选项中选择。")


def ask_yes_no(prompt, default=False):
    hint = "Y/n" if default else "y/N"
    while True:
        raw = ask(f"{prompt} [{hint}]: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_text(prompt, default=""):
    hint = f"（默认 {default}）" if default else ""
    raw = ask(f"{prompt}{hint}: ")
    return raw if raw != "" else default


def is_numeric_column(series):
    """数值型字段（布尔字段除外）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def is_numerical_field(series):
    """统计意义上的数值字段：数值型且唯一值数量超过阈值。"""
    return is_numeric_column(series) and series.dropna().nunique() > CATEGORY_THRESHOLD


def detect_field_type(series):
    """返回字段数据类型：数值 / 日期 / 文本。"""
    if pd.api.types.is_bool_dtype(series):
        return "文本"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    non_null = series.dropna()
    if non_null.empty:
        return "文本"
    sample = non_null.astype(str).head(50)
    if sample.str.match(_NUMERIC_TEXT).all():
        return "文本"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
    except (ValueError, TypeError):
        return "文本"
    return "日期" if parsed.notna().all() else "文本"


def ask_columns(df, prompt, numeric_only=False, single=False, allow_all=False):
    """让用户通过编号选择字段，返回字段名列表。"""
    candidates = [c for c in df.columns if not numeric_only or is_numeric_column(df[c])]
    if not candidates:
        raise ValueError("没有可供选择的字段。")
    print(prompt)
    for i, col in enumerate(candidates, 1):
        print(f"  {i}. {col}")
    tip = "请输入字段编号（多个字段用逗号分隔）"
    if allow_all:
        tip += "，或输入 all 选择全部"
    while True:
        raw = ask(f"{tip}: ").lower()
        if allow_all and raw == "all":
            return list(candidates)
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        try:
            indexes = [int(p) for p in parts]
        except ValueError:
            print("输入无效：请输入字段编号。")
            continue
        if not indexes or any(i < 1 or i > len(candidates) for i in indexes):
            print("输入无效：字段编号超出范围。")
            continue
        unique = list(dict.fromkeys(indexes))
        if single and len(unique) != 1:
            print("输入无效：此处只能选择一个字段。")
            continue
        return [candidates[i - 1] for i in unique]


def sanitize_filename(name):
    cleaned = INVALID_FILE_CHARS.sub("_", str(name)).strip()
    return cleaned or "unnamed"
