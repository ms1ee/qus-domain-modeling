"""Interactive input helpers with validation and Chinese prompts."""
import codecs
import math
import os

import pandas as pd

from src.data_import import NUMERIC_TYPE, infer_column_type


class BackToMain(Exception):
    """Raised when the user types 'q' to return to the main menu."""


def prompt(message: str, allow_empty: bool = False) -> str:
    while True:
        raw = input(message).strip()
        if raw.lower() == "q":
            raise BackToMain()
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def prompt_int(message: str, default=None, min_value=None, max_value=None) -> int:
    while True:
        raw = prompt(message, allow_empty=default is not None)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，取值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，取值不能大于 {max_value}。")
            continue
        return value


def prompt_float(message: str, default=None, min_value=None, max_value=None) -> float:
    while True:
        raw = prompt(message, allow_empty=default is not None)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效，请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，取值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，取值不能大于 {max_value}。")
            continue
        return value


def prompt_yes_no(message: str, default=None) -> bool:
    while True:
        hint = " [y/n]"
        if default is not None:
            hint += f"(默认{'y' if default else 'n'})"
        raw = prompt(f"{message}{hint}: ", allow_empty=True).lower()
        if raw == "" and default is not None:
            return bool(default)
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def choose(title: str, options: list) -> int:
    """Show a numbered menu. Returns the selected 1-based index, or 0 for back."""
    print(f"\n===== {title} =====")
    for i, option in enumerate(options, 1):
        print(f"{i}. {option}")
    print("0. 返回上级菜单    (输入 q 直接返回主菜单)")
    while True:
        raw = prompt("请输入选项编号: ")
        if raw.isdigit() and 0 <= int(raw) <= len(options):
            return int(raw)
        print("无效选项，请输入菜单中列出的编号。")


def prompt_file_path(message: str, extensions=(".xlsx", ".xls")) -> str:
    while True:
        raw = prompt(message).strip('"').strip("'")
        if not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        ext = os.path.splitext(raw)[1].lower()
        if extensions and ext not in extensions:
            print(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return os.path.abspath(raw)


def prompt_output_path(message: str, default: str, extension=None) -> str:
    raw = prompt(message, allow_empty=True).strip('"').strip("'") or default
    if extension and not raw.lower().endswith(extension):
        raw += extension
    return os.path.abspath(raw)


def prompt_encoding(message: str, default: str = "utf-8-sig") -> str:
    while True:
        raw = prompt(message, allow_empty=True) or default
        try:
            codecs.lookup(raw)
            return raw
        except LookupError:
            print("编码名称无效，请重新输入（例如 utf-8、utf-8-sig、gbk）。")


def _split_items(raw: str) -> list:
    return [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]


def prompt_columns(df: pd.DataFrame, message: str, numeric_only=False,
                   multiple=False, allow_all=False):
    """Prompt the user to choose column(s). Returns a list, or None if no candidates."""
    columns = list(df.columns)
    if numeric_only:
        columns = [c for c in columns if infer_column_type(df[c]) == NUMERIC_TYPE]
    if not columns:
        print("没有符合条件的字段。")
        return None
    str_map = {str(c): c for c in columns}
    print("可选字段：")
    for i, c in enumerate(columns, 1):
        print(f"  {i}. {c}  [{infer_column_type(df[c])}]")
    while True:
        raw = prompt(message)
        if allow_all and raw.lower() == "all":
            return list(columns)
        items = _split_items(raw)
        valid = bool(items)
        chosen = []
        for item in items:
            if item.isdigit() and 1 <= int(item) <= len(columns):
                chosen.append(columns[int(item) - 1])
            elif item in str_map:
                chosen.append(str_map[item])
            else:
                valid = False
                break
        if not valid:
            print("字段输入无效，请输入列表中的编号或字段名。")
            continue
        chosen = list(dict.fromkeys(chosen))
        if not multiple and len(chosen) != 1:
            print("请只选择一个字段。")
            continue
        return chosen


def prompt_sheet_selection(names: list, multiple: bool = False) -> list:
    """Prompt the user to choose item(s) from a list of names (by index or name)."""
    if not names:
        return []
    print("可选项：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    hint = "（多个用逗号分隔）" if multiple else ""
    while True:
        raw = prompt(f"请输入编号或名称{hint}：")
        items = _split_items(raw)
        valid = bool(items)
        chosen = []
        for item in items:
            if item.isdigit() and 1 <= int(item) <= len(names):
                chosen.append(names[int(item) - 1])
            elif item in names:
                chosen.append(item)
            else:
                valid = False
                break
        if not valid:
            print("输入无效，请输入列表中的编号或名称。")
            continue
        chosen = list(dict.fromkeys(chosen))
        if not multiple and len(chosen) != 1:
            print("请只选择一个选项。")
            continue
        return chosen


def print_title(text: str) -> None:
    print(f"\n--- {text} ---")


def print_df(df: pd.DataFrame, max_rows: int = 20) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
