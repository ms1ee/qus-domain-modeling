"""Shared command-line helpers: input validation, menus and result display."""
import textwrap

import pandas as pd
from pandas.api import types as ptypes

MAX_DISPLAY_ROWS = 50

GLOBAL_HELP = (
    "全局命令：m=返回主菜单  h=历史记录  g1~g6=直接跳转功能  q=退出程序\n"
    "  (g1数据导入 g2数据格式操作 g3数据内容清洗 g4统计分析 g5数据拆分与导出 g6历史记录)"
)


class NavigationRequest(Exception):
    """Raised when the user asks to jump to another function or to the main menu."""

    def __init__(self, target):
        super().__init__(str(target))
        self.target = target


class QuitRequest(Exception):
    """Raised when the user asks to quit the program."""


def print_error(message):
    print(f"错误：{message}")


def ask(prompt=""):
    """Read one line of input and handle global navigation commands."""
    try:
        text = input(prompt).strip()
    except EOFError:
        raise QuitRequest()
    low = text.lower()
    if low == "q":
        raise QuitRequest()
    if low == "m":
        raise NavigationRequest("main")
    if low == "h":
        raise NavigationRequest("history")
    if len(low) == 2 and low[0] == "g" and low[1] in "123456":
        raise NavigationRequest(int(low[1]))
    return text


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print_error("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, min_value=None, max_value=None, default=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = float(text)
        except ValueError:
            print_error("输入无效，请输入数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt, default=True):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        text = ask(f"{prompt} {hint}: ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_text(prompt, default=None, allow_empty=False):
    while True:
        text = ask(prompt)
        if text == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空。")
            continue
        return text


def ask_choice(prompt, options):
    """Show numbered options and return the chosen 0-based index."""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    return ask_int(prompt, 1, len(options)) - 1


def ask_index_list(prompt, count):
    """Ask for comma-separated 1-based indices and return unique 0-based indices."""
    while True:
        text = ask(prompt)
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        try:
            indices = [int(p) for p in parts]
        except ValueError:
            print_error("请输入以逗号分隔的编号，例如 1,3。")
            continue
        if not indices:
            print_error("至少需要选择一项。")
            continue
        if any(i < 1 or i > count for i in indices):
            print_error(f"编号必须在 1 到 {count} 之间。")
            continue
        return list(dict.fromkeys(i - 1 for i in indices))


def ask_path(prompt, extensions=None, must_exist=True):
    while True:
        text = ask(prompt).strip().strip('"').strip("'")
        if not text:
            print_error("路径不能为空。")
            continue
        if must_exist and not os.path.exists(text):
            print_error("文件不存在，请重新输入。")
            continue
        if extensions and not text.lower().endswith(tuple(extensions)):
            print_error(f"文件格式不正确，仅支持：{', '.join(extensions)}")
            continue
        return text


def is_numeric_series(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def resolve_column(df, text):
    """Resolve a column by name or by 1-based index; raise ValueError if invalid."""
    t = text.strip()
    if t == "":
        raise ValueError("字段名不能为空。")
    names = {str(c): c for c in df.columns}
    if t in names:
        return names[t]
    if t.isdigit():
        idx = int(t)
        if 1 <= idx <= len(df.columns):
            return df.columns[idx - 1]
    raise ValueError(f"字段 '{t}' 不存在，请输入字段名或字段编号。")


def show_columns(df, numeric_only=False):
    print("当前数据字段：")
    for i, col in enumerate(df.columns, 1):
        kind = "数值型" if is_numeric_series(df[col]) else "非数值型"
        if numeric_only and kind != "数值型":
            continue
        print(f"  {i}. {col} ({kind})")


def ask_column(df, prompt, numeric_only=False):
    show_columns(df, numeric_only)
    while True:
        text = ask(prompt)
        try:
            col = resolve_column(df, text)
            if numeric_only and not is_numeric_series(df[col]):
                raise ValueError(f"字段 '{col}' 不是数值型字段。")
        except ValueError as e:
            print_error(str(e))
            continue
        return col


def ask_multi_columns(df, prompt, numeric_only=False, min_count=1):
    show_columns(df, numeric_only)
    while True:
        text = ask(prompt)
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        try:
            cols = []
            for part in parts:
                col = resolve_column(df, part)
                if numeric_only and not is_numeric_series(df[col]):
                    raise ValueError(f"字段 '{col}' 不是数值型字段。")
                if col not in cols:
                    cols.append(col)
            if len(cols) < min_count:
                raise ValueError(f"至少需要选择 {min_count} 个字段。")
        except ValueError as e:
            print_error(str(e))
            continue
        return cols


def _format_value(value):
    if isinstance(value, float):
        return str(round(value, 6))
    return str(value)


def show_result(result, indent=0):
    """Pretty-print a DataFrame, dict (possibly nested) or scalar result."""
    pad = "  " * indent
    if result is None:
        print(pad + "（无数据）")
    elif isinstance(result, pd.DataFrame):
        if result.empty:
            print(pad + "（空表）")
            return
        shown = result.head(MAX_DISPLAY_ROWS)
        print(textwrap.indent(shown.to_string(index=False), pad))
        if len(result) > MAX_DISPLAY_ROWS:
            print(f"{pad}……共 {len(result)} 行，仅显示前 {MAX_DISPLAY_ROWS} 行")
    elif isinstance(result, dict):
        for key, value in result.items():
            if isinstance(value, (pd.DataFrame, dict)):
                print(f"{pad}[{key}]")
                show_result(value, indent + 1)
            else:
                print(f"{pad}{key}: {_format_value(value)}")
    else:
        print(pad + _format_value(result))


def run_menu(title, options):
    """Show a numbered sub-menu. options: list of (label, callable). 0 returns."""
    while True:
        print(f"\n=== {title} ===")
        for i, (label, _) in enumerate(options, 1):
            print(f"{i}. {label}")
        print("0. 返回上一级")
        print(GLOBAL_HELP)
        choice = ask_int("请输入功能编号：", 0, len(options))
        if choice == 0:
            return
        try:
            options[choice - 1][1]()
        except (NavigationRequest, QuitRequest):
            raise
        except KeyboardInterrupt:
            raise
        except Exception as e:  # operation errors are reported in Chinese, menu continues
            print_error(f"操作失败：{e}")
