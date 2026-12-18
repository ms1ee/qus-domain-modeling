"""Interactive command-line helpers with Chinese validation messages and global commands."""
import re

MODULE_COUNT = 6
GLOBAL_HELP = "提示：输入 m 返回主菜单，输入 #1~#6 直接切换模块，输入 q 退出程序。"


class BackToMain(Exception):
    """Raised when the user wants to return to the main menu."""


class JumpTo(Exception):
    """Raised when the user directly switches to another module."""

    def __init__(self, target):
        super().__init__(f"jump to {target}")
        self.target = target


class ExitApp(Exception):
    """Raised when the user wants to exit the program."""


def prompt(text, default=None):
    """Read one line from the user, handling global commands and empty input."""
    while True:
        hint = ""
        if default is not None and str(default) != "":
            hint = f" (默认: {default})"
        try:
            raw = input(f"{text}{hint}: ")
        except (EOFError, KeyboardInterrupt):
            raise ExitApp()
        s = raw.strip()
        low = s.lower()
        if low == "q":
            raise ExitApp()
        if low == "m":
            raise BackToMain()
        if low.startswith("#"):
            if low[1:].isdigit() and 1 <= int(low[1:]) <= MODULE_COUNT:
                raise JumpTo(int(low[1:]))
            print(f"输入错误：模块编号应为 #1 到 #{MODULE_COUNT}。")
            continue
        if s == "":
            if default is not None:
                return str(default)
            print("输入不能为空，请重新输入。")
            continue
        return s


def prompt_int(text, default=None, min_value=None, max_value=None):
    while True:
        s = prompt(text, default)
        try:
            value = int(s)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：请输入不大于 {max_value} 的整数。")
            continue
        return value


def prompt_float(text, default=None, min_value=None, max_value=None):
    while True:
        s = prompt(text, default)
        try:
            value = float(s)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：请输入不小于 {min_value} 的数字。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：请输入不大于 {max_value} 的数字。")
            continue
        return value


def prompt_yes_no(text, default=False):
    default_text = "y" if default else "n"
    while True:
        s = prompt(f"{text} (y/n)", default_text).strip().lower()
        if s in ("y", "yes", "是"):
            return True
        if s in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def prompt_select(title, options, default=None):
    """Show numbered options and return the 0-based index of the chosen one."""
    print(title)
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    default_no = None if default is None else default + 1
    n = prompt_int("请输入编号", default=default_no, min_value=1, max_value=len(options))
    return n - 1


def prompt_multi_select(text, options):
    """Return a list of 0-based indices; accepts 'all' or comma-separated numbers."""
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        s = prompt(f"{text}（输入编号，多个用逗号分隔，或输入 all 全选）").strip().lower()
        if s in ("all", "全部"):
            return list(range(len(options)))
        parts = [p for p in re.split(r"[,，\s]+", s) if p]
        if not parts:
            print("输入错误：请至少选择一项。")
            continue
        try:
            indices = [int(p) - 1 for p in parts]
        except ValueError:
            print("输入错误：请输入编号。")
            continue
        if any(i < 0 or i >= len(options) for i in indices):
            print("输入错误：编号超出范围。")
            continue
        result = []
        for i in indices:
            if i not in result:
                result.append(i)
        return result


def prompt_column(text, columns, default=None):
    """Prompt for a column by number or by exact name; returns the original column label."""
    cols = list(columns)
    if not cols:
        raise ValueError("没有可选字段。")
    print("可选字段:")
    for i, c in enumerate(cols, 1):
        print(f"  {i}. {c}")
    lookup = {str(c): c for c in cols}
    while True:
        s = prompt(text, default)
        if s.isdigit() and 1 <= int(s) <= len(cols):
            return cols[int(s) - 1]
        if s in lookup:
            return lookup[s]
        print("输入错误：请输入字段编号或正确的字段名。")
