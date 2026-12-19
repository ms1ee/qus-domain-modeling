"""Console input helpers, input validation and menu navigation."""

import math
import os

import pandas as pd

MODULE_KEYS = ("1", "2", "3", "4", "5", "6")


class NavigationSignal(BaseException):
    """Base class for control-flow signals. These are not treated as operation errors."""


class ReturnToMain(NavigationSignal):
    """The user asked to return to the main menu."""


class SwitchModule(NavigationSignal):
    """The user asked to switch directly to another functional module."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class QuitProgram(NavigationSignal):
    """The user asked to quit the program."""


def print_title(title):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def ask(prompt, allow_empty=False):
    """Read a stripped line of input. Empty input is rejected unless allow_empty is True."""
    while True:
        try:
            value = input(prompt).strip()
        except EOFError as exc:
            raise QuitProgram() from exc
        if value or allow_empty:
            return value
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ", allow_empty=default is not None)
        if not raw and default is not None:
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
        raw = ask(f"{prompt}{hint}: ", allow_empty=default is not None)
        if not raw and default is not None:
            return float(default)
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


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ", allow_empty=True).lower()
        if not raw:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_from_list(prompt, items, default=None):
    """Let the user choose one item from a list by number or exact text."""
    if not items:
        raise ValueError("没有可选项。")
    texts = [str(item) for item in items]
    for idx, text in enumerate(texts, 1):
        print(f"  {idx}. {text}")
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ", allow_empty=default is not None)
        if not raw and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            return items[int(raw) - 1]
        if raw in texts:
            return items[texts.index(raw)]
        print("输入无效：请输入列表中的编号或名称。")


def ask_multi_from_list(prompt, items, min_count=1, allow_all=True):
    """Let the user choose several items (comma separated numbers or names, or 'all')."""
    if not items:
        raise ValueError("没有可选项。")
    texts = [str(item) for item in items]
    for idx, text in enumerate(texts, 1):
        print(f"  {idx}. {text}")
    hint = "（输入 all 选择全部，多个用逗号分隔）" if allow_all else "（多个用逗号分隔）"
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if allow_all and raw.lower() == "all":
            return list(items)
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        selected = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(items):
                item = items[int(part) - 1]
            elif part in texts:
                item = items[texts.index(part)]
            else:
                valid = False
                break
            if item not in selected:
                selected.append(item)
        if not valid:
            print("输入无效：包含不存在的编号或名称。")
            continue
        if len(selected) < min_count:
            print(f"输入无效：至少需要选择 {min_count} 项。")
            continue
        return selected


def select_columns(df, numeric_only=False):
    cols = list(df.columns)
    if numeric_only:
        cols = [c for c in cols
                if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    return cols


def ask_column(df, prompt, numeric_only=False):
    cols = [str(c) for c in select_columns(df, numeric_only)]
    if not cols:
        raise ValueError("没有符合要求的字段。")
    return ask_from_list(prompt, cols)


def ask_multi_columns(df, prompt, numeric_only=False, min_count=1):
    cols = [str(c) for c in select_columns(df, numeric_only)]
    if len(cols) < min_count:
        raise ValueError(f"符合要求的字段不足（至少需要 {min_count} 个）。")
    return ask_multi_from_list(prompt, cols, min_count=min_count, allow_all=False)


def ask_file_path(prompt, exts=None, must_exist=True):
    while True:
        raw = ask(f"{prompt}: ").strip().strip('"').strip("'")
        if must_exist and not os.path.isfile(raw):
            print("输入无效：文件不存在，请重新输入。")
            continue
        if exts and os.path.splitext(raw)[1].lower() not in exts:
            print(f"输入无效：仅支持 {', '.join(exts)} 格式。")
            continue
        return raw


def menu_choice(options):
    """Print a menu and return the selected key.

    Special inputs:
      m        -> return to main menu (raises ReturnToMain)
      q        -> quit program (raises QuitProgram)
      #1..#6   -> switch directly to a module (raises SwitchModule)
    """
    valid = {key for key, _ in options}
    for key, label in options:
        print(f"  {key}. {label}")
    print("  提示：输入 m 返回主菜单，输入 q 退出程序，输入 #编号(#1-#6) 直接切换模块")
    while True:
        raw = ask("请输入功能编号: ").lower()
        if raw == "m":
            raise ReturnToMain()
        if raw == "q":
            raise QuitProgram()
        if raw.startswith("#") and raw[1:] in MODULE_KEYS:
            raise SwitchModule(raw[1:])
        if raw in valid:
            return raw
        print("输入无效：请输入菜单中列出的功能编号。")
