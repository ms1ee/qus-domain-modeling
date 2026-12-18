"""命令行交互与输出辅助函数：输入校验、菜单、表格与结果打印。"""
import re
import sys

import pandas as pd

JUMP_PATTERN = re.compile(r"^[jJ](\d+)$")


class JumpTo(Exception):
    """用户输入 j+功能编号 时抛出，用于在主功能之间直接切换而无需返回主菜单。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def prompt(text=""):
    """读取一行输入并去除首尾空白；输入流结束或中断时安全退出。"""
    try:
        return input(text).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        print("检测到输入中断，程序已退出。")
        sys.exit(0)


def read_input(text):
    """读取输入；若为跳转指令（如 j3）则抛出 JumpTo。"""
    raw = prompt(text)
    match = JUMP_PATTERN.match(raw)
    if match:
        raise JumpTo(int(match.group(1)))
    return raw


def ask_menu(title, labels, back_label="返回上级菜单"):
    """显示编号菜单并返回用户选择的编号（1..n），返回 0 表示返回/退出。"""
    print(f"\n=== {title} ===")
    for index, label in enumerate(labels, 1):
        print(f"  {index}. {label}")
    print(f"  0. {back_label}")
    print("  提示：输入 j+功能编号 可直接跳转到其他主功能（例如 j2）")
    while True:
        raw = read_input("请输入选项编号: ")
        if raw.isdigit():
            number = int(raw)
            if 0 <= number <= len(labels):
                return number
        print("输入无效：请输入菜单中列出的编号。")


def ask_int(text, default=None, min_value=None, max_value=None):
    """读取整数并校验范围。"""
    while True:
        hint = f"[默认: {default}]" if default is not None else ""
        raw = read_input(f"{text}{hint}: ")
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


def ask_float(text, default=None, min_value=None):
    """读取浮点数并校验下限。"""
    while True:
        hint = f"[默认: {default}]" if default is not None else ""
        raw = read_input(f"{text}{hint}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        return value


def ask_text(text, default=None, allow_empty=False):
    """读取文本。空输入时使用默认值；允许为空时返回空字符串。"""
    while True:
        hint = f"[默认: {default}]" if default not in (None, "") else ""
        raw = read_input(f"{text}{hint}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(text, default=False):
    """读取是/否选择。"""
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{text} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_choice(title, items):
    """从列表中选择一项，可输入编号或名称。"""
    items = [str(item) for item in items]
    if not items:
        raise ValueError("没有可选项")
    print(f"\n{title}")
    for index, item in enumerate(items, 1):
        print(f"  {index}. {item}")
    while True:
        raw = read_input("请输入编号或名称: ")
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            return items[int(raw) - 1]
        if raw in items:
            return raw
        print("输入无效：请输入列表中的有效编号或名称。")


def ask_multi_select(title, items, allow_all=True):
    """多选：输入逗号分隔的编号或名称，可选输入 all/全部 选择全部。"""
    items = [str(item) for item in items]
    if not items:
        raise ValueError("没有可选项")
    print(f"\n{title}")
    for index, item in enumerate(items, 1):
        print(f"  {index}. {item}")
    hint = "（输入 all 或 全部 可选择全部）" if allow_all else ""
    while True:
        raw = read_input(f"请输入编号（多个用逗号分隔）{hint}: ")
        if allow_all and raw.lower() in ("all", "全部"):
            return list(items)
        parts = [part.strip() for part in re.split(r"[,，]", raw) if part.strip()]
        if not parts:
            print("输入不能为空，请重新输入。")
            continue
        selected = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(items):
                name = items[int(part) - 1]
            elif part in items:
                name = part
            else:
                valid = False
                break
            if name not in selected:
                selected.append(name)
        if valid and selected:
            return selected
        print("输入无效：请输入列表中的有效编号或名称。")


def print_frame(df, max_rows=50):
    """打印 DataFrame（最多 max_rows 行）。"""
    if df is None:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


def _format_value(value):
    if isinstance(value, float):
        if pd.isna(value):
            return "NaN"
        return f"{value:.4f}"
    return str(value)


def print_mapping(mapping, indent=2):
    """递归打印字典内容。"""
    for key, value in mapping.items():
        if isinstance(value, dict):
            print(" " * indent + f"{key}:")
            print_mapping(value, indent + 2)
        else:
            print(" " * indent + f"{key}: {_format_value(value)}")
