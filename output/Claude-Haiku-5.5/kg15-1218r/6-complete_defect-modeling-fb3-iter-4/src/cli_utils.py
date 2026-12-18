"""命令行交互工具：统一的输入校验、菜单选择、导航信号与表格输出。"""
import pandas as pd


class NavigationSignal(Exception):
    """导航信号基类，用于在菜单与功能之间跳转。"""


class BackToMain(NavigationSignal):
    """返回主菜单。"""


class JumpTo(NavigationSignal):
    """直接切换到指定编号的功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class ExitProgram(NavigationSignal):
    """退出程序。"""


NAV_BACK = "/m"
NAV_EXIT = "/q"
MAX_FUNCTION_INDEX = 6

YES_WORDS = ("y", "yes", "是", "确认")
NO_WORDS = ("n", "no", "否", "取消")


def print_error(message):
    print(f"[错误] {message}")


def print_info(message):
    print(f"[提示] {message}")


def ask(prompt, allow_empty=False):
    """读取一行用户输入并处理全局导航指令。

    /m 返回主菜单，/1~/6 直接切换功能，/q 退出程序。
    """
    while True:
        try:
            raw = input(prompt)
        except EOFError:
            raise ExitProgram()
        except KeyboardInterrupt:
            print()
            raise ExitProgram()
        text = raw.strip()
        if text == NAV_BACK:
            raise BackToMain()
        if text == NAV_EXIT:
            raise ExitProgram()
        if text.startswith("/") and text[1:].isdigit():
            index = int(text[1:])
            if 1 <= index <= MAX_FUNCTION_INDEX:
                raise JumpTo(index)
        if text == "" and not allow_empty:
            print_error("输入不能为空，请重新输入。")
            continue
        return text


def ask_int(prompt, min_value=None, max_value=None, default=None, optional=False):
    """读取整数，支持默认值与可选跳过（返回 None）。"""
    allow_empty = default is not None or optional
    while True:
        text = ask(prompt, allow_empty=allow_empty)
        if text == "":
            if default is not None:
                return default
            if optional:
                return None
        try:
            value = int(text)
        except ValueError:
            print_error("请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt, default=None):
    """读取是/否选择，返回布尔值。"""
    suffix = " [是/否]"
    if default is True:
        suffix = " [是(默认)/否]"
    elif default is False:
        suffix = " [是/否(默认)]"
    while True:
        text = ask(prompt + suffix + ": ", allow_empty=default is not None).lower()
        if text == "" and default is not None:
            return default
        if text in YES_WORDS:
            return True
        if text in NO_WORDS:
            return False
        print_error("请输入 是/否（或 y/n）。")


def ask_option(title, options, prompt="请输入编号: "):
    """显示编号选项列表，返回用户所选项的 0 起始下标。"""
    print(f"\n{title}")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        text = ask(prompt)
        if text.isdigit() and 1 <= int(text) <= len(options):
            return int(text) - 1
        print_error(f"请输入 1 到 {len(options)} 之间的编号。")


def choose_column(names, prompt="请选择字段"):
    """选择单个字段，支持编号或字段名输入。"""
    names = list(names)
    if not names:
        raise ValueError("没有可选的字段。")
    print("可选字段：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    while True:
        text = ask(f"{prompt}（输入编号或字段名）: ")
        if text.isdigit() and 1 <= int(text) <= len(names):
            return names[int(text) - 1]
        if text in names:
            return text
        print_error("字段不存在，请输入列表中的编号或字段名。")


def choose_multi_columns(names, prompt="请选择字段", allow_all=True):
    """选择多个字段，多个字段以逗号分隔；allow_all 时留空表示全部字段。"""
    names = list(names)
    if not names:
        raise ValueError("没有可选的字段。")
    print("可选字段：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    hint = "，留空表示全部" if allow_all else ""
    while True:
        text = ask(f"{prompt}（多个字段用逗号分隔，可输入编号或字段名{hint}）: ",
                   allow_empty=allow_all)
        if text == "":
            return names
        tokens = [t.strip() for t in text.replace("，", ",").split(",") if t.strip()]
        selected = []
        bad_token = None
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(names):
                column = names[int(token) - 1]
            elif token in names:
                column = token
            else:
                bad_token = token
                break
            if column not in selected:
                selected.append(column)
        if bad_token is not None:
            print_error(f"字段 '{bad_token}' 不存在，请重新输入。")
            continue
        if not selected:
            print_error("请至少选择一个字段。")
            continue
        return selected


def print_table(df, max_rows=30):
    """打印 DataFrame，超过 max_rows 时截断显示。"""
    if df is None or df.empty:
        print_info("结果为空。")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print_info(f"仅显示前 {max_rows} 行，共 {len(df)} 行。")


def run_submenu(session, title, options):
    """运行子菜单。options 为 (标签, 处理函数) 列表，处理函数接收 session 参数。"""
    while True:
        print(f"\n===== {title} =====")
        for i, (label, _) in enumerate(options, 1):
            print(f"{i}. {label}")
        print("0. 返回主菜单")
        choice = ask("请选择操作编号: ")
        if choice == "0":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(options):
            print_error("请输入菜单中的有效编号。")
            continue
        handler = options[int(choice) - 1][1]
        try:
            handler(session)
        except NavigationSignal:
            raise
        except ValueError as exc:
            print_error(str(exc))
        except Exception as exc:  # 兜底：保证异常不会导致程序崩溃
            print_error(f"操作失败：{exc}")
