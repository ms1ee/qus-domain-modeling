"""命令行交互工具：输入校验、菜单选择与结果展示。"""
import os
import re

import pandas as pd

MODULE_COUNT = 6


class NavigateMain(Exception):
    """用户输入 m，返回主菜单。"""


class NavigateTo(Exception):
    """用户输入 @编号，直接跳转到指定功能模块。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def ask(prompt):
    """统一输入入口，处理全局导航指令（m / @编号）。"""
    while True:
        text = input(prompt).strip()
        if text.lower() == "m":
            raise NavigateMain()
        if text.startswith("@"):
            number = text[1:]
            if number.isdigit() and 1 <= int(number) <= MODULE_COUNT:
                raise NavigateTo(int(number))
            print(f"无效的模块编号，请输入 @1 到 @{MODULE_COUNT} 之间的数字。")
            continue
        return text


def print_title(title):
    line = "=" * 60
    print(f"\n{line}\n{title}\n{line}")


def choose_option(title, options, back_text="返回上一级"):
    """显示编号菜单，返回所选选项的 0 基索引；选择 0 时返回 None。"""
    print_title(title)
    for i, option in enumerate(options, start=1):
        print(f"  {i}. {option}")
    print(f"  0. {back_text}")
    print("  提示：输入 m 返回主菜单；输入 @编号 跳转到功能模块（@1 至 @6）")
    while True:
        text = ask("请输入选项编号: ")
        if text.isdigit():
            number = int(text)
            if number == 0:
                return None
            if 1 <= number <= len(options):
                return number - 1
        print(f"输入无效，请输入 0 到 {len(options)} 之间的编号。")


def prompt_int(prompt, min_value=None, max_value=None, default=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        text = ask(f"{prompt}{hint}: ")
        if text == "" and default is not None:
            return default
        if not re.fullmatch(r"-?\d+", text):
            print("输入无效，请输入整数。")
            continue
        value = int(text)
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}。")
            continue
        return value


def prompt_yes_no(prompt, default=False):
    hint = "[y/n，默认 {}]".format("y" if default else "n")
    while True:
        text = ask(f"{prompt} {hint}: ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def prompt_text(prompt, default="", allow_empty=True):
    hint = f"（默认：{default}）" if default else ""
    while True:
        text = ask(f"{prompt}{hint}: ")
        if text == "":
            if default:
                return default
            if allow_empty:
                return ""
            print("输入不能为空。")
            continue
        return text


def prompt_file_path(prompt, extensions=None):
    while True:
        path = ask(prompt).strip().strip('"').strip("'")
        if not path:
            print("路径不能为空，请重新输入。")
            continue
        if not os.path.isfile(path):
            print("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(path)[1].lower() not in extensions:
            print(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return path


def prompt_output_path(prompt, default, extension):
    while True:
        text = prompt_text(prompt, default=default, allow_empty=False).strip().strip('"').strip("'")
        if not text.lower().endswith(extension):
            text += extension
        directory = os.path.dirname(os.path.abspath(text))
        if not os.path.isdir(directory):
            print("输出目录不存在，请重新输入。")
            continue
        return text


def show_columns(columns):
    print("可选字段：")
    for i, col in enumerate(columns, start=1):
        print(f"  {i}. {col}")


def prompt_column(df, prompt="请选择字段（编号或名称）", numeric_only=False):
    columns = list(df.columns)
    lookup = {str(c): c for c in columns}
    show_columns(columns)
    while True:
        text = ask(prompt + ": ")
        if text.isdigit() and 1 <= int(text) <= len(columns):
            col = columns[int(text) - 1]
        elif text in lookup:
            col = lookup[text]
        else:
            print("字段不存在，请输入正确的编号或字段名称。")
            continue
        if numeric_only and not pd.api.types.is_numeric_dtype(df[col]):
            print("该字段不是数值型字段，请重新选择。")
            continue
        return col


def prompt_columns(df, prompt="请选择字段（多个用逗号分隔）", exclude=None, numeric_only=False):
    exclude = exclude or []
    columns = [c for c in df.columns if c not in exclude]
    lookup = {str(c): c for c in columns}
    show_columns(columns)
    while True:
        text = ask(prompt + ": ")
        tokens = [t.strip() for t in re.split(r"[,，]", text) if t.strip()]
        if not tokens:
            print("输入不能为空。")
            continue
        selected = []
        ok = True
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(columns):
                col = columns[int(token) - 1]
            elif token in lookup:
                col = lookup[token]
            else:
                print(f"字段不存在：{token}")
                ok = False
                break
            if numeric_only and not pd.api.types.is_numeric_dtype(df[col]):
                print(f"字段 {col} 不是数值型字段，请重新选择。")
                ok = False
                break
            if col not in selected:
                selected.append(col)
        if ok:
            return selected


def prompt_index_list(options, prompt, single=False):
    """返回 0 基索引列表。"""
    while True:
        text = ask(prompt + ": ")
        tokens = [t for t in re.split(r"[,，\s]+", text) if t]
        if not tokens:
            print("输入不能为空。")
            continue
        if not all(t.isdigit() for t in tokens):
            print("输入无效，请输入编号（多个编号用逗号分隔）。")
            continue
        numbers = [int(t) for t in tokens]
        if any(n < 1 or n > len(options) for n in numbers):
            print(f"编号超出范围，请输入 1 到 {len(options)} 之间的编号。")
            continue
        if single and len(numbers) != 1:
            print("只能选择一个编号。")
            continue
        result = []
        for n in numbers:
            if n - 1 not in result:
                result.append(n - 1)
        return result


def print_df(df, max_rows=20):
    if df is None:
        print("（无数据）")
        return
    if len(df.columns) == 0:
        print("（无数据）")
        return
    shown = df.head(max_rows)
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 40):
        print(shown.to_string())
    if len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")
