"""Input validation helpers and navigation commands for the CLI."""
import re

NAV_HELP = "导航命令：m=返回主菜单  h=操作历史  f1~f5=直接切换功能  q=退出程序"


class ReturnToMain(Exception):
    """用户请求返回主菜单。"""


class QuitProgram(Exception):
    """用户请求退出程序。"""


class SwitchFunction(Exception):
    """用户请求直接切换到某个功能（不返回主菜单）。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_input(prompt="", allow_commands=True):
    """Read a raw line from the user and process navigation commands."""
    raw = input(prompt).strip()
    if allow_commands:
        lowered = raw.lower()
        if lowered == "q":
            raise QuitProgram()
        if lowered == "m":
            raise ReturnToMain()
        if lowered == "h":
            raise SwitchFunction("h")
        match = re.fullmatch(r"f([1-5])", lowered)
        if match:
            raise SwitchFunction(match.group(1))
    return raw


def ask_text(prompt, default=None, allow_empty=False, allow_commands=True):
    """Ask for a text value. Empty input returns the default when provided."""
    hint = ""
    if default is not None and str(default) != "":
        hint = f"（默认：{default}）"
    while True:
        raw = read_input(f"{prompt}{hint}: ", allow_commands)
        if raw == "":
            if default is not None:
                return str(default)
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """Ask for an integer within optional bounds."""
    while True:
        raw = ask_text(prompt, default=default)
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


def ask_float(prompt, min_value=None, default=None, exclusive=False):
    """Ask for a float; ``exclusive`` makes ``min_value`` a strict lower bound."""
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if min_value is not None:
            if exclusive and value <= min_value:
                print(f"输入无效：数值必须大于 {min_value}。")
                continue
            if not exclusive and value < min_value:
                print(f"输入无效：数值不能小于 {min_value}。")
                continue
        return value


def ask_yes_no(prompt, default=False):
    """Ask a yes/no question."""
    default_text = "y" if default else "n"
    while True:
        raw = ask_text(f"{prompt} [y/n]", default=default_text).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_choice(prompt, items, default=None):
    """Show numbered items and return the 0-based index of the chosen one."""
    if not items:
        raise ValueError("没有可供选择的选项")
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")
    return ask_int(prompt, 1, len(items), default) - 1


def ask_column(columns, prompt="请选择字段"):
    """Let the user choose one column name from a list."""
    columns = list(columns)
    if not columns:
        raise ValueError("没有可用的字段")
    return columns[ask_choice(prompt, [str(c) for c in columns])]


def parse_index_selection(text, total):
    """Parse selections such as ``all``, ``1,3`` or ``2-4`` into 0-based indexes."""
    if total <= 0:
        raise ValueError("没有可选择的项目")
    text = text.strip().lower()
    if text in ("all", "全部"):
        return list(range(total))
    result = []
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
            raise ValueError(f"无法识别的编号：“{part}”")
        for number in numbers:
            if number < 1 or number > total:
                raise ValueError(f"编号超出范围（有效范围 1-{total}）")
            if number - 1 not in result:
                result.append(number - 1)
    if not result:
        raise ValueError("请至少选择一个编号")
    return result
