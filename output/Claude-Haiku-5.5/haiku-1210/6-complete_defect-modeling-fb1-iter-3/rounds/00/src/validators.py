"""命令行输入校验工具，所有提示信息均为中文。"""

import os
from typing import Dict, Iterable, List, Optional

BACK_TOKEN = "/m"
QUIT_TOKEN = "/q"


class BackToMenu(Exception):
    """用户输入 /m，请求返回主菜单。"""


class ExitProgram(Exception):
    """用户输入 /q，请求退出程序。"""


def ask(prompt: str) -> str:
    """读取一行输入并去除首尾空白；识别返回主菜单与退出指令。"""
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered == BACK_TOKEN:
        raise BackToMenu()
    if lowered == QUIT_TOKEN:
        raise ExitProgram()
    return raw


def ask_text(prompt: str, default: str = "") -> str:
    """读取文本，直接回车时返回默认值。"""
    raw = ask(prompt)
    return raw if raw else default


def ask_required_text(prompt: str) -> str:
    """读取非空文本。"""
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        print("输入不能为空，请重新输入。")


def parse_separator(raw: str) -> str:
    """解析分隔符：\\t 表示制表符，\\s 表示空格。"""
    return raw.replace("\\t", "\t").replace("\\s", " ")


def ask_int(prompt: str, minimum: Optional[int] = None,
            maximum: Optional[int] = None, default: Optional[int] = None) -> int:
    """读取整数并校验范围。"""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入无效：请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入无效：请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_choice(prompt: str, options: Dict[str, str]) -> str:
    """显示选项并返回用户选择的编号（键）。"""
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(prompt)
        if raw in options:
            return raw
        print("输入无效：请输入列表中的编号。")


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
        print("输入无效：请输入 y 或 n。")


def ask_index_list(prompt: str, items: List[str], allow_all: bool = True) -> List[str]:
    """显示列表后读取多个编号（逗号分隔），支持 all 选择全部。"""
    items = list(items)
    if not items:
        raise ValueError("没有可选项。")
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")
    while True:
        raw = ask(prompt)
        if allow_all and raw.lower() in ("all", "全部"):
            return items
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        if not parts:
            print("输入不能为空，请输入编号。")
            continue
        try:
            indexes = [int(p) for p in parts]
        except ValueError:
            print("输入无效：请输入编号（多个编号用逗号分隔）。")
            continue
        if any(i < 1 or i > len(items) for i in indexes):
            print("输入无效：编号超出范围。")
            continue
        chosen: List[str] = []
        for i in indexes:
            if items[i - 1] not in chosen:
                chosen.append(items[i - 1])
        return chosen


def ask_column(columns: Iterable, prompt: str):
    """显示字段列表，读取字段编号或字段名称，返回原始字段对象。"""
    columns = list(columns)
    if not columns:
        raise ValueError("没有可选字段。")
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        raw = ask(prompt)
        for col in columns:
            if str(col) == raw:
                return col
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        print("输入无效：请输入列表中的字段编号或字段名称。")


def ask_file_path(prompt: str) -> str:
    """读取已存在的文件路径（自动去除首尾引号）。"""
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        if not os.path.isfile(raw):
            print(f"输入无效：文件不存在：{raw}")
            continue
        return os.path.abspath(raw)


def ask_output_path(prompt: str, default_name: str) -> str:
    """读取输出文件路径；目录必须存在，缺少扩展名时自动补充。"""
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if not raw:
            raw = default_name
        path = os.path.abspath(raw)
        directory = os.path.dirname(path)
        if not os.path.isdir(directory):
            print(f"输入无效：目录不存在：{directory}")
            continue
        ext = os.path.splitext(default_name)[1]
        if ext and not path.lower().endswith(ext.lower()):
            path += ext
        return path


def ask_output_dir(prompt: str) -> str:
    """读取输出目录（不存在时由调用方创建）。"""
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        path = os.path.abspath(raw)
        if os.path.exists(path) and not os.path.isdir(path):
            print("输入无效：该路径已存在且不是目录。")
            continue
        return path
