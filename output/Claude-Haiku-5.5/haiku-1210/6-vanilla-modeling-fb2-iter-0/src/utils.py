"""通用工具：导航指令、输入校验与业务异常类型。"""
import math
import re
from typing import Callable, List, Sequence


class NavigationSignal(Exception):
    """用户输入导航指令时抛出：target 为 'main'（返回主菜单）、'quit'（退出）或 int（直接跳转到主菜单编号）。"""

    def __init__(self, target):
        super().__init__(str(target))
        self.target = target


class OperationError(Exception):
    """可恢复的业务操作错误，错误信息以中文提示给用户。"""


def read_line(prompt: str, allow_nav: bool = True) -> str:
    """读取一行输入。allow_nav 为 True 时识别导航指令：m / q / #编号。"""
    raw = input(prompt).strip()
    if allow_nav:
        lowered = raw.lower()
        if lowered == "m":
            raise NavigationSignal("main")
        if lowered == "q":
            raise NavigationSignal("quit")
        match = re.fullmatch(r"#(\d+)", raw)
        if match:
            raise NavigationSignal(int(match.group(1)))
    return raw


def prompt_text(prompt: str, allow_empty: bool = True, allow_nav: bool = False, default=None) -> str:
    """读取文本。allow_empty=False 时空输入会要求重新输入；有 default 时空输入返回默认值。"""
    while True:
        raw = read_line(prompt, allow_nav)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def prompt_int(prompt: str, default=None, min_value=None, max_value=None, allow_nav: bool = True) -> int:
    """读取整数并校验范围。"""
    while True:
        raw = read_line(prompt, allow_nav)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：请输入不大于 {max_value} 的整数。")
            continue
        return value


def prompt_float(prompt: str, default=None, min_value=None, allow_nav: bool = True) -> float:
    """读取有限浮点数并校验下限。"""
    while True:
        raw = read_line(prompt, allow_nav)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：数值必须为有限数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的数字。")
            continue
        return value


def prompt_yes_no(prompt: str, default: bool = False, allow_nav: bool = True) -> bool:
    """读取是/否选择。"""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_line(f"{prompt} {hint}: ", allow_nav).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("输入无效：请输入 y 或 n。")


def prompt_choice(prompt: str, options: Sequence[str], allow_nav: bool = True) -> int:
    """展示编号选项并返回所选项的 0 基索引。"""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    idx = prompt_int(prompt, min_value=1, max_value=len(options), allow_nav=allow_nav)
    return idx - 1


def prompt_path(prompt: str, allow_nav: bool = True) -> str:
    """读取文件路径（去除首尾引号）。"""
    raw = prompt_text(prompt, allow_empty=False, allow_nav=allow_nav)
    return raw.strip().strip('"').strip("'")


def parse_index_list(text: str, n: int) -> List[int]:
    """解析编号输入，如 '1,3'、'1-3'、'all'，返回 0 基索引列表（保持输入顺序且去重）。"""
    text = text.strip().lower()
    if text in ("all", "全部"):
        return list(range(n))
    result: List[int] = []
    for part in re.split(r"[,，\s]+", text):
        if not part:
            continue
        match = re.fullmatch(r"(\d+)-(\d+)", part)
        if match:
            start, end = int(match.group(1)), int(match.group(2))
            if start > end:
                start, end = end, start
            numbers = list(range(start, end + 1))
        elif part.isdigit():
            numbers = [int(part)]
        else:
            raise OperationError(f"无法识别的编号：{part}")
        for number in numbers:
            if not 1 <= number <= n:
                raise OperationError(f"编号 {number} 超出范围（有效范围 1-{n}）。")
            if number - 1 not in result:
                result.append(number - 1)
    if not result:
        raise OperationError("未输入有效的编号。")
    return result


def ask_valid(prompt: str, parser: Callable, allow_nav: bool = True):
    """循环读取输入，直到 parser 解析成功为止；解析失败时输出中文提示并重新输入。"""
    while True:
        text = prompt_text(prompt, allow_empty=False, allow_nav=allow_nav)
        try:
            return parser(text)
        except OperationError as exc:
            print(f"输入无效：{exc}")
