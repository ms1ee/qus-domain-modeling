"""命令行交互工具：统一的输入读取与校验，所有错误提示均为中文。"""
import re


class BackToMain(Exception):
    """用户请求返回主菜单。"""


class QuitProgram(Exception):
    """用户请求退出程序。"""


class SwitchFunction(Exception):
    """用户通过 #编号 直接切换到其他功能。"""

    def __init__(self, target: int):
        super().__init__(target)
        self.target = target


_SWITCH_PATTERN = re.compile(r"^#([1-6])$")


def ask(prompt: str, strip: bool = True) -> str:
    """读取一行输入。支持全局指令：b 返回主菜单，q 退出，#编号 直接切换功能。"""
    raw = input(prompt)
    stripped = raw.strip()
    lowered = stripped.lower()
    if lowered == "b":
        raise BackToMain()
    if lowered == "q":
        raise QuitProgram()
    match = _SWITCH_PATTERN.match(stripped)
    if match:
        raise SwitchFunction(int(match.group(1)))
    return stripped if strip else raw


def _parse_int(raw: str, minimum, maximum):
    try:
        value = int(raw)
    except ValueError:
        print("输入无效：请输入整数。")
        return None
    if minimum is not None and value < minimum:
        print(f"输入无效：数值不能小于 {minimum}。")
        return None
    if maximum is not None and value > maximum:
        print(f"输入无效：数值不能大于 {maximum}。")
        return None
    return value


def ask_int(prompt: str, default=None, minimum=None, maximum=None) -> int:
    """读取整数；直接回车返回 default（若提供）。"""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        value = _parse_int(raw, minimum, maximum)
        if value is not None:
            return value


def ask_optional_int(prompt: str, minimum=None, maximum=None):
    """读取可选整数；直接回车返回 None。"""
    while True:
        raw = ask(prompt)
        if raw == "":
            return None
        value = _parse_int(raw, minimum, maximum)
        if value is not None:
            return value


def ask_float(prompt: str, minimum=None, strict: bool = False) -> float:
    """读取浮点数；strict=True 时要求 value > minimum。"""
    while True:
        raw = ask(prompt)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数值。")
            continue
        if minimum is not None:
            if strict and value <= minimum:
                print(f"输入无效：数值必须大于 {minimum}。")
                continue
            if not strict and value < minimum:
                print(f"输入无效：数值不能小于 {minimum}。")
                continue
        return value


def ask_choice(prompt: str, choices: list, default=None):
    """显示选项列表并返回所选项的值。choices 为 [(值, 说明), ...]。"""
    for index, (_, label) in enumerate(choices, 1):
        print(f"  {index}. {label}")
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1][0]
        print("输入无效：请输入列表中的有效编号。")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    """读取是/否。直接回车使用默认值。"""
    while True:
        raw = ask(prompt).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_text(prompt: str, allow_empty: bool = False, strip: bool = True) -> str:
    """读取文本。allow_empty=False 时不允许空输入。"""
    while True:
        raw = ask(prompt, strip=strip)
        if raw == "" and not allow_empty:
            print("输入不能为空，请重新输入。")
            continue
        return raw


def print_table(df, max_rows=None) -> None:
    """以文本形式打印 DataFrame。"""
    if df is None:
        print("(无数据)")
        return
    if len(df.columns) == 0:
        print("(无字段)")
        return
    print(df.to_string(index=False, max_rows=max_rows))
