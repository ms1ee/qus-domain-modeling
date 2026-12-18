"""命令行输入读取与校验工具（所有提示信息使用中文）。"""
import math
import os
import re


class NavigationSignal(Exception):
    """菜单导航信号基类，不视为错误。"""


class MainMenuRequest(NavigationSignal):
    """返回主菜单。"""


class HistoryRequest(NavigationSignal):
    """打开操作历史菜单。"""


class ExitRequest(NavigationSignal):
    """退出程序。"""


class SectionJump(NavigationSignal):
    """直接切换到某个功能模块（输入 s1~s5）。"""

    def __init__(self, section):
        super().__init__(section)
        self.section = section


def ask(prompt, choice_mode=False, keep_spaces=False):
    """读取一行输入，并处理全局命令：q 退出，m 主菜单，h 历史；菜单中 s1~s5 直接切换。"""
    raw = input(prompt)
    text = raw.strip()
    lowered = text.lower()
    if lowered == "q":
        raise ExitRequest()
    if lowered == "m":
        raise MainMenuRequest()
    if lowered == "h":
        raise HistoryRequest()
    if choice_mode:
        match = re.fullmatch(r"s([1-5])", lowered)
        if match:
            raise SectionJump(int(match.group(1)))
    return raw if keep_spaces else text


def ask_choice(labels, prompt="请输入功能编号"):
    """显示编号菜单并返回所选编号（从 1 开始）。"""
    for index, label in enumerate(labels, 1):
        print(f"  {index}. {label}")
    while True:
        raw = ask(f"{prompt}: ", choice_mode=True)
        if raw.isdigit() and 1 <= int(raw) <= len(labels):
            return int(raw)
        print(f"输入无效：请输入 1 到 {len(labels)} 之间的编号。")


def ask_option(prompt, options):
    """从 (值, 标签) 列表中选择，返回所选值。"""
    if not options:
        raise ValueError("没有可选项")
    print(f"{prompt}：")
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        raw = ask("请输入编号: ", choice_mode=True)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print(f"输入无效：请输入 1 到 {len(options)} 之间的编号。")


def ask_multi_option(prompt, options):
    """多选：输入逗号分隔的编号，或 all/全部。返回所选值列表。"""
    if not options:
        raise ValueError("没有可选项")
    print(f"{prompt}：")
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        raw = ask("请输入编号（多个用逗号分隔，输入 all 选择全部）: ")
        if raw.lower() in ("all", "全部"):
            return [value for value, _ in options]
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if parts and all(p.isdigit() and 1 <= int(p) <= len(options) for p in parts):
            chosen = []
            for part in parts:
                value = options[int(part) - 1][0]
                if value not in chosen:
                    chosen.append(value)
            return chosen
        print("输入无效：请输入列表中有效的编号。")


def ask_column(df, prompt="请选择字段"):
    """选择 DataFrame 中的字段（支持编号或字段名）。"""
    columns = list(df.columns)
    if not columns:
        raise ValueError("当前数据没有字段")
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")
    while True:
        raw = ask(f"{prompt}（输入编号或字段名）: ")
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        for column in columns:
            if str(column) == raw:
                return column
        print("输入无效：请输入有效的字段编号或字段名。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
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
            print(f"输入无效：不能小于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_text(prompt, default=None, allow_empty=False):
    hint = f"（默认：{default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空。")
            continue
        return raw


def ask_raw_text(prompt, default=""):
    """读取原始文本（保留首尾空格，用于连接符、前缀、后缀）。"""
    raw = ask(f"{prompt}: ", keep_spaces=True)
    return default if raw == "" else raw


def ask_file_path(prompt, extensions=None):
    while True:
        raw = ask(f"{prompt}: ").strip('"').strip("'")
        if raw == "":
            print("路径不能为空。")
            continue
        if not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return os.path.abspath(raw)
