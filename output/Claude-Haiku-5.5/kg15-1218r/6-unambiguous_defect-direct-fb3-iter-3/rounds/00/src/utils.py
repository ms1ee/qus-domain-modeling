"""通用交互输入与校验工具函数。"""

import math
from typing import Any, List, Optional, Sequence, Tuple

import pandas as pd


def ask(prompt: str) -> str:
    """读取一行用户输入并去除首尾空白。"""
    return input(prompt).strip()


def print_error(message: str) -> None:
    """输出中文错误提示。"""
    print(f"错误：{message}")


def print_info(message: str) -> None:
    """输出普通提示信息。"""
    print(message)


def print_title(title: str) -> None:
    """输出分节标题。"""
    print()
    print("=" * 60)
    print(f" {title}")
    print("=" * 60)


def clean_path(raw: str) -> str:
    """去除用户输入路径两端的空白及成对引号。"""
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1]
    return text.strip()


def ask_text(prompt: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    """读取文本输入，可选默认值或允许为空。"""
    while True:
        hint = f" [默认: {default}]" if default is not None else ""
        raw = ask(f"{prompt}{hint}: ")
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print_error("输入不能为空，请重新输入。")


def ask_int(
    prompt: str,
    default: Optional[int] = None,
    min_value: Optional[int] = None,
    max_value: Optional[int] = None,
) -> int:
    """读取整数并校验范围。"""
    while True:
        hint = f" [默认: {default}]" if default is not None else ""
        raw = ask(f"{prompt}{hint}: ")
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


def ask_float(
    prompt: str,
    default: Optional[float] = None,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> float:
    """读取浮点数并校验范围。"""
    while True:
        hint = f" [默认: {default}]" if default is not None else ""
        raw = ask(f"{prompt}{hint}: ")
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
    """读取是/否选择。"""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y(是) 或 n(否)。")


def ask_choice(prompt: str, options: Sequence[Tuple[str, Any]]) -> Any:
    """展示编号选项列表，返回用户所选选项的值。"""
    if not options:
        raise ValueError("没有可选的选项。")
    print(prompt)
    for idx, (label, _) in enumerate(options, 1):
        print(f"  {idx}. {label}")
    while True:
        raw = ask("请输入序号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][1]
        print_error(f"请输入 1 到 {len(options)} 之间的序号。")


def print_columns(columns: Sequence[str]) -> None:
    """列出可选字段。"""
    print("可选字段：")
    for idx, col in enumerate(columns, 1):
        print(f"  {idx}. {col}")


def resolve_column(raw: str, columns: Sequence[str]) -> Optional[str]:
    """将用户输入（序号或字段名）解析为字段名，失败返回 None。"""
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(columns):
            return columns[idx - 1]
        return None
    if raw in columns:
        return raw
    return None


def ask_column(prompt: str, columns: Sequence[str], allow_empty: bool = False) -> str:
    """读取单个字段（序号或名称）。"""
    if not columns:
        raise ValueError("没有可选的字段。")
    print_columns(columns)
    while True:
        raw = ask(f"{prompt}（输入序号或字段名）: ")
        if raw == "" and allow_empty:
            return ""
        col = resolve_column(raw, columns)
        if col is not None:
            return col
        print_error("字段不存在，请输入正确的序号或字段名。")


def ask_columns(prompt: str, columns: Sequence[str], min_count: int = 1) -> List[str]:
    """读取多个字段（逗号分隔的序号或名称）。"""
    if not columns:
        raise ValueError("没有可选的字段。")
    print_columns(columns)
    while True:
        raw = ask(f"{prompt}（多个用逗号分隔，输入序号或字段名）: ")
        items = [x.strip() for x in raw.replace("，", ",").split(",") if x.strip()]
        if not items:
            print_error("输入不能为空，请重新输入。")
            continue
        resolved: List[str] = []
        bad_item = None
        for item in items:
            col = resolve_column(item, columns)
            if col is None:
                bad_item = item
                break
            if col not in resolved:
                resolved.append(col)
        if bad_item is not None:
            print_error(f"字段 '{bad_item}' 不存在，请重新输入。")
            continue
        if len(resolved) < min_count:
            print_error(f"至少需要选择 {min_count} 个字段。")
            continue
        return resolved


def print_dataframe(df: pd.DataFrame, max_rows: Optional[int] = None) -> None:
    """以文本形式打印 DataFrame，可限制显示行数。"""
    data = df if max_rows is None else df.head(max_rows)
    with pd.option_context(
        "display.max_columns", None, "display.width", 200, "display.max_colwidth", 40
    ):
        print(data.to_string())
    if max_rows is not None and len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")
