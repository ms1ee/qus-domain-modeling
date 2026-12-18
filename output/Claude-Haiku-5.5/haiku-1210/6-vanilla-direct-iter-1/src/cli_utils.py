"""Command-line input helpers with validation. All user-facing text is in Chinese."""

import math


class BackSignal(Exception):
    """Raised when the user enters 'b' to cancel the current operation."""


class JumpSignal(Exception):
    """Raised when the user enters '@N' to jump directly to another module."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


JUMP_TARGETS = {
    "1": "import",
    "2": "format",
    "3": "clean",
    "4": "stats",
    "5": "export",
    "6": "history",
}


def ask(prompt):
    """Read one line. Handles global commands 'b' (back) and '@N' (jump)."""
    while True:
        raw = input(prompt).strip()
        if raw.lower() == "b":
            raise BackSignal()
        if raw.startswith("@"):
            key = raw[1:].strip()
            if key in JUMP_TARGETS:
                raise JumpSignal(JUMP_TARGETS[key])
            print("跳转指令无效。可用指令：@1 数据导入，@2 数据格式操作，@3 数据内容清洗，"
                  "@4 统计分析，@5 数据拆分与导出，@6 操作历史。")
            continue
        return raw


def ask_nonempty(prompt):
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None, max_value=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入无效，请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，请输入不小于 {min_value} 的数字。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，请输入不大于 {max_value} 的数字。")
            continue
        return value


def ask_yes_no(prompt, default=None):
    while True:
        raw = ask(f"{prompt} (y/n)：").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_choice(prompt, options):
    """options: list of (value, label). Returns the selected value."""
    print("可选项：")
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    index = ask_int(f"{prompt}（输入编号 1-{len(options)}）：", min_value=1, max_value=len(options))
    return options[index - 1][0]
