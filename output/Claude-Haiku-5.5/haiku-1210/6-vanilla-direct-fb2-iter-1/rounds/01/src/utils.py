"""通用工具：业务异常、输入校验（中文提示）与控制台输出。"""
import re

import pandas as pd


class AppError(ValueError):
    """可预期的业务错误，会以中文提示展示给用户。"""


def ask(prompt: str = "") -> str:
    """读取一行输入并去除首尾空白。"""
    try:
        return input(prompt).strip()
    except EOFError as exc:
        raise SystemExit("\n检测到输入结束，程序退出。") from exc


def ask_text(prompt: str, default=None, allow_empty: bool = False) -> str:
    """读取文本输入。留空时使用默认值；无默认值且不允许为空时要求重新输入。"""
    hint = f"（默认：{default}）" if default not in (None, "") else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return str(default)
            if allow_empty:
                return ""
            print("输入错误：内容不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt: str, default=None, min_value=None, max_value=None) -> int:
    """读取整数并校验范围。"""
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default=None, min_value=None, max_value=None) -> float:
    """读取浮点数并校验范围。"""
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print("输入错误：请输入有效的有限数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    """读取是/否选择。"""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = ask(f"{prompt} [{hint}]: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_choice(prompt: str, options: list, default=None) -> int:
    """展示编号选项，返回用户所选选项的下标（从 0 开始）。"""
    print(prompt)
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    default_text = None if default is None else default + 1
    while True:
        raw = ask_text("请输入编号", default=default_text)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print(f"输入错误：请输入 1 到 {len(options)} 之间的编号。")


def _candidate_columns(df: pd.DataFrame, numeric_only: bool) -> list:
    cols = list(df.columns)
    if numeric_only:
        cols = [
            c for c in cols
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]
    if not cols:
        raise AppError("当前数据中没有符合要求的字段。")
    return cols


def _resolve_column(raw: str, cols: list):
    """按字段名或编号解析字段，失败返回 None。"""
    for col in cols:
        if str(col) == raw:
            return col
    if raw.isdigit() and 1 <= int(raw) <= len(cols):
        return cols[int(raw) - 1]
    return None


def _show_columns(cols: list) -> None:
    print("可选字段：")
    for i, col in enumerate(cols, 1):
        print(f"  {i}. {col}")


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    """选择单个字段（支持编号或字段名）。"""
    cols = _candidate_columns(df, numeric_only)
    _show_columns(cols)
    while True:
        raw = ask_text(prompt)
        found = _resolve_column(raw, cols)
        if found is not None:
            return found
        print("输入错误：字段不存在或不符合要求，请输入字段编号或名称。")


def ask_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> list:
    """选择多个字段（逗号分隔，支持编号或字段名）。"""
    cols = _candidate_columns(df, numeric_only)
    _show_columns(cols)
    while True:
        raw = ask_text(prompt)
        single = _resolve_column(raw, cols)
        if single is not None:
            return [single]
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        resolved = []
        bad = None
        for token in tokens:
            found = _resolve_column(token, cols)
            if found is None:
                bad = token
                break
            if found not in resolved:
                resolved.append(found)
        if bad is not None:
            print(f"输入错误：字段“{bad}”不存在或不符合要求。")
            continue
        if not resolved:
            print("输入错误：至少需要选择一个字段。")
            continue
        return resolved


def print_table(df: pd.DataFrame, index: bool = False) -> None:
    """以文本形式打印表格。"""
    if df is None or len(df) == 0:
        print("（结果为空）")
        return
    print(df.to_string(index=index))
