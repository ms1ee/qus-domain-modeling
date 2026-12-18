"""命令行输入与交互辅助函数：统一的输入校验与中文错误提示。"""

import re

MODULE_SWITCH_HINT = "（提示：任意输入处可输入 /1~/6 直接切换功能，/m 返回主菜单，/q 退出程序）"


class SwitchModule(Exception):
    """用户请求直接切换到某个功能模块（target 为 1~6，None 表示主菜单）。"""

    def __init__(self, target=None):
        super().__init__(f"切换到模块 {target}")
        self.target = target


class ExitProgram(Exception):
    """用户请求退出程序。"""


def ask(prompt=""):
    """统一输入入口，识别全局切换命令 /1~/6、/m、/q。"""
    raw = input(prompt).strip()
    if raw.startswith("/"):
        cmd = raw[1:].strip().lower()
        if cmd in {"1", "2", "3", "4", "5", "6"}:
            raise SwitchModule(int(cmd))
        if cmd == "m":
            raise SwitchModule(None)
        if cmd == "q":
            raise ExitProgram()
    return raw


def print_menu(title, items, zero_label="返回上级"):
    print(f"\n========== {title} ==========")
    for i, item in enumerate(items, 1):
        print(f"{i}. {item}")
    print(f"0. {zero_label}")


def ask_option(prompt, max_value):
    """读取 0~max_value 的菜单选项。"""
    while True:
        raw = ask(f"{prompt} [0-{max_value}]: ")
        if raw.isdigit() and 0 <= int(raw) <= max_value:
            return int(raw)
        print(f"输入无效，请输入 0 到 {max_value} 之间的整数。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """读取整数，支持范围校验与默认值（直接回车）。"""
    hint = ""
    if min_value is not None and max_value is not None:
        hint = f"（{min_value}~{max_value}）"
    elif min_value is not None:
        hint = f"（≥{min_value}）"
    elif max_value is not None:
        hint = f"（≤{max_value}）"
    if default is not None:
        hint += f"[默认 {default}]"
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
            print(f"输入无效：取值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：取值不能大于 {max_value}。")
            continue
        return value


def ask_text(prompt, allow_empty=False, default=None):
    """读取文本。allow_empty 为 True 时允许返回空字符串；提供 default 时空输入返回默认值。"""
    while True:
        suffix = f"[默认 {default}]" if default is not None else ""
        raw = ask(f"{prompt}{suffix}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(prompt, default=None):
    """读取是/否。"""
    hint = "(y/n)"
    if default is True:
        hint = "(Y/n)"
    elif default is False:
        hint = "(y/N)"
    yes = {"y", "yes", "是", "1"}
    no = {"n", "no", "否", "0"}
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "" and default is not None:
            return default
        if raw in yes:
            return True
        if raw in no:
            return False
        print("输入无效，请输入 y（是）或 n（否）。")


def choose(title, options):
    """展示编号选项并返回所选项的值。options 为 [(标签, 值), ...]。"""
    print(f"\n{title}：")
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}. {label}")
    idx = ask_int("请输入序号", 1, len(options))
    return options[idx - 1][1]


def parse_index_list(raw, total):
    """解析序号输入（如 '1,3' 或 '1-3'），返回 0 起始下标列表。"""
    text = raw.strip()
    if not text:
        raise ValueError("输入不能为空。")
    result = []
    for part in re.split(r"[,，\s]+", text):
        if not part:
            continue
        if "-" in part:
            left, right = part.split("-", 1)
            if not (left.isdigit() and right.isdigit()):
                raise ValueError(f"无效的序号范围：{part}")
            lo, hi = int(left), int(right)
            if lo > hi:
                raise ValueError(f"序号范围起止颠倒：{part}")
            numbers = range(lo, hi + 1)
        elif part.isdigit():
            numbers = [int(part)]
        else:
            raise ValueError(f"无效的序号：{part}")
        for number in numbers:
            if not 1 <= number <= total:
                raise ValueError(f"序号超出范围：{number}（有效范围 1~{total}）")
            if number - 1 not in result:
                result.append(number - 1)
    if not result:
        raise ValueError("未解析到有效序号。")
    return result
