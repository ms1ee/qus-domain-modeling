"""Input validation helpers. All error prompts are in Chinese."""
import math
import os

import pandas as pd


def input_text(prompt_text, default=None, allow_empty=False, keep_spaces=False):
    """Read a non-empty text value; returns default when the user presses Enter."""
    suffix = f"（默认: {default}）" if default not in (None, "") else ""
    while True:
        raw = input(f"{prompt_text}{suffix}: ")
        if not keep_spaces:
            raw = raw.strip()
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def input_int(prompt_text, default=None, min_value=None, max_value=None):
    """Read an integer within an optional range."""
    while True:
        raw = input_text(prompt_text, default=None if default is None else str(default))
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def input_optional_int(prompt_text, min_value=None, max_value=None):
    """Read an optional integer; empty input returns None."""
    while True:
        raw = input(f"{prompt_text}（直接回车跳过）: ").strip()
        if raw == "":
            return None
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def input_float(prompt_text, default=None, min_value=None):
    """Read a finite float not smaller than min_value."""
    while True:
        raw = input_text(prompt_text, default=None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        return value


def input_choice(prompt_text, options):
    """Show numbered options (list of (value, label)) and return the chosen value."""
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = input(f"{prompt_text}（输入编号）: ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print("无效的选项编号，请重新输入。")


def input_yes_no(prompt_text, default=False):
    """Read a yes/no answer."""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt_text} {hint}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y(是) 或 n(否)。")


def input_existing_file(prompt_text, extensions=None):
    """Read a path to an existing file, optionally restricted by extension."""
    while True:
        raw = input_text(prompt_text).strip('"').strip("'")
        if not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件格式不受支持，仅支持：{', '.join(extensions)}")
            continue
        return os.path.abspath(raw)


def pick_column(df, prompt_text, numeric=False):
    """Let the user choose a column by number or by name."""
    columns = [c for c in df.columns if not numeric or pd.api.types.is_numeric_dtype(df[c])]
    if not columns:
        raise ValueError("当前数据中没有符合条件的字段。")
    names = {str(c): c for c in columns}
    for i, c in enumerate(columns, 1):
        print(f"  {i}. {c}")
    while True:
        raw = input_text(f"{prompt_text}（输入编号或字段名）")
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        if raw in names:
            return names[raw]
        print("字段选择无效，请重新输入。")
