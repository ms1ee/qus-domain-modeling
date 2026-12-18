"""公共工具：菜单导航控制信号、输入校验、终端输出与数值字段判断。"""

import math
import os
import re

import pandas as pd

CATEGORICAL_DISTINCT_LIMIT = 10
NAV_HINT = "（提示：m 返回主菜单，g+编号（如 g3）直接切换模块，q 退出程序）"


class ControlFlow(BaseException):
    """菜单导航控制信号；继承 BaseException，避免被普通异常处理捕获。"""


class BackToMain(ControlFlow):
    """返回主菜单。"""


class ExitApp(ControlFlow):
    """退出程序。"""


class JumpRequest(ControlFlow):
    """直接切换到指定功能模块。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class InputError(ValueError):
    """输入或操作参数不合法（提示信息为中文）。"""


def read_input(prompt=""):
    """读取一行输入，并处理全局导航指令 m / q / g<编号>。"""
    try:
        raw = input(prompt).strip()
    except EOFError as exc:
        raise ExitApp() from exc
    lowered = raw.lower()
    if lowered == "q":
        raise ExitApp()
    if lowered == "m":
        raise BackToMain()
    jump = re.fullmatch(r"g(\d+)", lowered)
    if jump:
        raise JumpRequest(int(jump.group(1)))
    return raw


def ask_text(prompt, allow_empty=False):
    raw = read_input(f"{prompt}: ")
    if not raw and not allow_empty:
        raise InputError("输入不能为空，请重新输入")
    return raw


def _check_range(value, low, high):
    if low is not None and value < low:
        raise InputError(f"输入值不能小于 {low}")
    if high is not None and value > high:
        raise InputError(f"输入值不能大于 {high}")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    suffix = f"（默认 {default}）" if default is not None else ""
    raw = read_input(f"{prompt}{suffix}: ")
    if raw == "" and default is not None:
        return int(default)
    try:
        value = int(raw)
    except ValueError as exc:
        raise InputError("请输入有效的整数") from exc
    _check_range(value, min_value, max_value)
    return value


def ask_float(prompt, default=None, min_value=None, max_value=None):
    suffix = f"（默认 {default}）" if default is not None else ""
    raw = read_input(f"{prompt}{suffix}: ")
    if raw == "" and default is not None:
        return float(default)
    try:
        value = float(raw)
    except ValueError as exc:
        raise InputError("请输入有效的数字") from exc
    if not math.isfinite(value):
        raise InputError("请输入有限的数字")
    _check_range(value, min_value, max_value)
    return value


def ask_yes_no(prompt, default=False):
    hint = "y/n，默认 y" if default else "y/n，默认 n"
    raw = read_input(f"{prompt}［{hint}］: ").lower()
    if raw == "":
        return default
    if raw in ("y", "yes", "是"):
        return True
    if raw in ("n", "no", "否"):
        return False
    raise InputError("请输入 y 或 n")


def choose_from_list(title, options):
    """展示编号列表并返回用户选择的索引（从 0 开始）。"""
    if not options:
        raise InputError("没有可选项")
    print(title)
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    raw = read_input("请输入编号: ")
    if not raw.isdigit() or not 1 <= int(raw) <= len(options):
        raise InputError(f"编号无效，请输入 1 到 {len(options)} 之间的数字")
    return int(raw) - 1


def parse_index_list(text, count):
    """解析形如 "1,3 5" 的编号列表，返回去重后的从 0 开始的索引列表。"""
    parts = [p for p in re.split(r"[,，\s]+", text.strip()) if p]
    if not parts:
        raise InputError("请输入至少一个编号")
    result = []
    for part in parts:
        if not part.isdigit() or not 1 <= int(part) <= count:
            raise InputError(f"编号无效：{part}，有效范围为 1 到 {count}")
        index = int(part) - 1
        if index not in result:
            result.append(index)
    return result


def print_title(text):
    print()
    print("=" * 60)
    print(f" {text}")
    print("=" * 60)


def print_frame(df, max_rows=100):
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.to_string(index=False, max_rows=max_rows))


def ensure_dir(path):
    if path:
        os.makedirs(path, exist_ok=True)


def coerce_numeric(series):
    """若字段可视为数值则返回 float 类型的 Series，否则返回 None。"""
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    if pd.api.types.is_datetime64_any_dtype(series) or pd.api.types.is_timedelta64_dtype(series):
        return None
    if series.dropna().empty:
        return None
    try:
        return pd.to_numeric(series, errors="raise").astype(float)
    except (ValueError, TypeError):
        return None


def is_numerical_field(series):
    """数值字段：可转换为数值且唯一值数量多于 10。"""
    numeric = coerce_numeric(series)
    return numeric is not None and int(numeric.dropna().nunique()) > CATEGORICAL_DISTINCT_LIMIT


def is_categorical_field(series):
    """分类字段：非数值字段（文本、日期）或唯一值数量不超过 10 的数值字段。"""
    return not is_numerical_field(series)


def require_numeric(df, column):
    if column not in df.columns:
        raise InputError(f"字段不存在：{column}")
    numeric = coerce_numeric(df[column])
    if numeric is None:
        raise InputError(f"字段「{column}」不是数值字段")
    return numeric
