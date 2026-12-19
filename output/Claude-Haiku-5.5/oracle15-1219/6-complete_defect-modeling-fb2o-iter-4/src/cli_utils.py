"""Command-line interaction helpers: menus, validated input and printing."""

import math
import os

import pandas as pd

COMMAND_PREFIX = "/"
JUMP_COMMANDS = {
    "i": "import",
    "f": "format",
    "c": "clean",
    "s": "stats",
    "e": "export",
    "h": "history",
}


class BackToMain(Exception):
    """Return to the main menu."""


class QuitProgram(Exception):
    """Quit the program."""


class JumpTo(Exception):
    """Jump directly to another function menu."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_input(message):
    """Read a line of input, handling global navigation commands.

    /m  return to main menu
    /i /f /c /s /e /h  jump to Import / Format / Clean / Stats / Export / History
    /q  quit the program
    """
    text = input(message).strip()
    if text.startswith(COMMAND_PREFIX):
        command = text[len(COMMAND_PREFIX):].strip().lower()
        if command == "m":
            raise BackToMain()
        if command == "q":
            raise QuitProgram()
        if command in JUMP_COMMANDS:
            raise JumpTo(JUMP_COMMANDS[command])
    return text


def print_title(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def ask_menu_choice(title, options, back_label="返回上级"):
    """Show a numbered menu. Returns 0 for the back option, else 1-based index."""
    print_title(title)
    for index, label in enumerate(options, start=1):
        print(f"  {index}. {label}")
    print(f"  0. {back_label}")
    print("  提示：/m 返回主菜单  /i /f /c /s /e /h 快速跳转  /q 退出程序")
    while True:
        text = read_input("请输入选项编号：")
        if text.isdigit() and int(text) <= len(options):
            return int(text)
        print(f"输入无效，请输入 0 至 {len(options)} 之间的整数。")


def ask_select(message, options):
    """Pick one option from a list of (value, label). Returns the value."""
    print(message)
    for index, (_, label) in enumerate(options, start=1):
        print(f"  {index}. {label}")
    while True:
        text = read_input("请输入编号：")
        if text.isdigit() and 1 <= int(text) <= len(options):
            return options[int(text) - 1][0]
        print(f"输入无效，请输入 1 至 {len(options)} 之间的编号。")


def _ask_number(message, cast, min_value, max_value, default):
    hint = "" if default is None else f"（默认 {default}）"
    while True:
        text = read_input(f"{message}{hint}：")
        if text == "" and default is not None:
            return default
        try:
            value = cast(text)
        except ValueError:
            print("输入格式不正确，请重新输入。")
            continue
        if isinstance(value, float) and not math.isfinite(value):
            print("请输入有效的数值。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_int(message, min_value=None, max_value=None, default=None):
    return _ask_number(message, int, min_value, max_value, default)


def ask_float(message, min_value=None, max_value=None, default=None):
    return _ask_number(message, float, min_value, max_value, default)


def ask_text(message, allow_empty=False, default=None):
    hint = "" if default is None else f"（默认 {default}）"
    while True:
        text = read_input(f"{message}{hint}：")
        if text == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return text


def ask_yes_no(message, default=False):
    hint = "（y/n，默认 {}）".format("y" if default else "n")
    while True:
        text = read_input(f"{message}{hint}：").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是", "1"):
            return True
        if text in ("n", "no", "否", "0"):
            return False
        print("请输入 y 或 n。")


def ask_path(message, must_exist=False):
    while True:
        text = read_input(message).strip().strip('"').strip("'")
        if not text:
            print("路径不能为空，请重新输入。")
            continue
        if must_exist and not os.path.exists(text):
            print("文件不存在，请重新输入。")
            continue
        return text


def _resolve_column(columns, text):
    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(columns):
            return columns[index - 1]
    for column in columns:
        if str(column) == text:
            return column
    return None


def _print_columns(columns):
    for index, column in enumerate(columns, start=1):
        print(f"  {index}. {column}")


def ask_column(columns, message, allow_empty=False):
    """Select one field by number or name. Returns the column label (or None)."""
    columns = list(columns)
    print("可选字段：")
    _print_columns(columns)
    while True:
        text = read_input(message)
        if text == "" and allow_empty:
            return None
        column = _resolve_column(columns, text)
        if column is not None:
            return column
        print("字段不存在，请输入正确的编号或字段名。")


def ask_columns(columns, message, min_count=1):
    """Select multiple fields separated by commas (numbers or names)."""
    columns = list(columns)
    print("可选字段：")
    _print_columns(columns)
    while True:
        text = read_input(message).replace("，", ",")
        parts = [p.strip() for p in text.split(",") if p.strip()]
        if not parts:
            print("请至少输入一个字段。")
            continue
        selected = []
        invalid = None
        for part in parts:
            column = _resolve_column(columns, part)
            if column is None:
                invalid = part
                break
            if column not in selected:
                selected.append(column)
        if invalid is not None:
            print(f"字段不存在：{invalid}，请重新输入。")
            continue
        if len(selected) < min_count:
            print(f"至少需要选择 {min_count} 个字段。")
            continue
        return selected


def ask_index_list(count, message, allow_all=False):
    """Select 1-based indices like '1,3' or '2-4' or 'all'. Returns 0-based indices."""
    while True:
        text = read_input(message).replace("，", ",").strip()
        if allow_all and text.lower() in ("all", "全部"):
            return list(range(count))
        indices = []
        valid = True
        for part in [p.strip() for p in text.split(",") if p.strip()]:
            if "-" in part:
                pieces = [x.strip() for x in part.split("-")]
                if len(pieces) != 2 or not all(x.isdigit() for x in pieces):
                    valid = False
                    break
                start, end = int(pieces[0]), int(pieces[1])
                if start > end:
                    valid = False
                    break
                candidates = range(start, end + 1)
            elif part.isdigit():
                candidates = [int(part)]
            else:
                valid = False
                break
            for number in candidates:
                if not 1 <= number <= count:
                    valid = False
                    break
                if number - 1 not in indices:
                    indices.append(number - 1)
            if not valid:
                break
        if not valid or not indices:
            print(f"请输入 1 至 {count} 之间的有效编号（如 1,3 或 2-4）。")
            continue
        return indices


def print_dataframe(df, max_rows=None):
    if df is None or df.empty:
        print("（无数据）")
        return
    data = df if max_rows is None else df.head(max_rows)
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(data.to_string(index=False))
    if max_rows is not None and len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")
