"""输入校验与交互辅助函数。

所有交互输入都经过此模块读取：支持全局指令（m 返回主菜单、j1~j6 直接切换功能、q 退出），
并对整数、小数、选项、是/否等输入进行校验，错误时给出中文提示。
"""
import math
import re


class JumpTo(Exception):
    """用于在功能之间直接切换（target 为 None 表示返回主菜单）。"""

    def __init__(self, target=None):
        super().__init__(target)
        self.target = target


class ExitProgram(Exception):
    """用户请求退出程序。"""


_JUMP_PATTERN = re.compile(r"^j([1-6])$", re.IGNORECASE)


def read_input(prompt: str, strip: bool = True) -> str:
    """读取一行输入并处理全局指令。

    Args:
        prompt: 提示文本。
        strip: 是否去除首尾空白并返回。

    Returns:
        用户输入的字符串。

    Raises:
        JumpTo: 输入 m（返回主菜单）或 j1~j6（切换功能）。
        ExitProgram: 输入 q（退出程序）。
    """
    raw = input(prompt)
    stripped = raw.strip()
    lowered = stripped.lower()
    if lowered == "m":
        raise JumpTo(None)
    if lowered == "q":
        raise ExitProgram()
    match = _JUMP_PATTERN.match(stripped)
    if match:
        raise JumpTo(int(match.group(1)))
    return stripped if strip else raw


def prompt_int(prompt, minimum=None, maximum=None, default=None) -> int:
    """读取整数并校验范围。空输入且提供 default 时返回 default。"""
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入错误：请输入不大于 {maximum} 的整数。")
            continue
        return value


def prompt_float(prompt, strictly_positive=False) -> float:
    """读取有限小数，可选要求必须大于 0。"""
    while True:
        raw = read_input(prompt)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数值。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入错误：请输入有限的数值。")
            continue
        if strictly_positive and value <= 0:
            print("输入错误：请输入大于 0 的数值。")
            continue
        return value


def prompt_text(prompt, allow_empty=False, default=None, keep_spaces=False) -> str:
    """读取文本。空输入时按 default / allow_empty 处理。"""
    while True:
        raw = read_input(prompt, strip=not keep_spaces)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入错误：内容不能为空，请重新输入。")
            continue
        return raw


def prompt_yes_no(prompt, default=False) -> bool:
    """读取是/否。接受 y/n、yes/no、是/否。"""
    hint = " [Y/n]：" if default else " [y/N]："
    while True:
        raw = read_input(prompt + hint).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def prompt_choice(prompt, options: dict):
    """从选项字典中读取选择。options 的键为用户输入，值为返回值。"""
    while True:
        raw = read_input(prompt)
        if raw in options:
            return options[raw]
        print(f"输入错误：请输入有效编号（可选：{'、'.join(options.keys())}）。")
