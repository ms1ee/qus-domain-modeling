"""命令行交互工具：输入校验、选项选择与导航控制。"""
import pandas as pd  # noqa: F401  (保留以便类型扩展)

SHORTCUTS = {
    "1": "import",
    "2": "format",
    "3": "clean",
    "4": "stats",
    "5": "export",
    "6": "history",
}


class NavigationRequest(Exception):
    """用户通过快捷指令请求切换到其他菜单。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


class QuitProgram(Exception):
    """用户请求退出程序。"""


def prompt(text: str = "") -> str:
    """读取一行输入并处理全局指令：q 退出，m 返回主菜单，#编号 直接切换功能。"""
    raw = input(text).strip()
    lowered = raw.lower()
    if lowered == "q":
        raise QuitProgram()
    if lowered == "m":
        raise NavigationRequest("main")
    if raw.startswith("#") and raw[1:] in SHORTCUTS:
        raise NavigationRequest(SHORTCUTS[raw[1:]])
    return raw


def print_title(text: str) -> None:
    print(f"\n{'=' * 50}\n{text}\n{'=' * 50}")


def print_df(df, index: bool = False) -> None:
    if df is None or df.empty:
        print("（无数据）")
        return
    print(df.to_string(index=index))


def ask_choice(text: str, options) -> str:
    valid = [str(o) for o in options]
    while True:
        value = prompt(text)
        if value in valid:
            return value
        print(f"输入无效，请输入以下选项之一：{'、'.join(valid)}")


def ask_int(text: str, min_value=None, max_value=None, default=None) -> int:
    while True:
        raw = prompt(text)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，数值不能大于 {max_value}。")
            continue
        return value


def ask_text(text: str, allow_empty: bool = False, default=None) -> str:
    while True:
        raw = prompt(text)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_yes_no(text: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = prompt(f"{text} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_option(title: str, options: dict, default_key=None):
    """从字典选项中选择，返回对应的值。可输入编号或名称。"""
    keys = list(options)
    print(title)
    for index, key in enumerate(keys, 1):
        print(f"  {index}. {key}")
    hint = f"（默认：{default_key}）" if default_key is not None else ""
    while True:
        raw = prompt(f"请输入编号或名称{hint}: ")
        if raw == "" and default_key is not None:
            return options[default_key]
        if raw.isdigit() and 1 <= int(raw) <= len(keys):
            return options[keys[int(raw) - 1]]
        if raw in options:
            return options[raw]
        print("输入无效，请输入列表中的编号或名称。")


def ask_column(text: str, columns):
    cols = list(columns)
    if not cols:
        raise ValueError("当前数据没有可选字段")
    names = {str(c): c for c in cols}
    print("可选字段：" + "、".join(f"{i}.{c}" for i, c in enumerate(cols, 1)))
    while True:
        raw = prompt(text)
        if raw.isdigit() and 1 <= int(raw) <= len(cols):
            return cols[int(raw) - 1]
        if raw in names:
            return names[raw]
        print("字段不存在，请输入字段名称或序号。")


def ask_multi_columns(text: str, columns, default_all: bool = False) -> list:
    cols = list(columns)
    if not cols:
        raise ValueError("当前数据没有可选字段")
    names = {str(c): c for c in cols}
    print("可选字段：" + "、".join(f"{i}.{c}" for i, c in enumerate(cols, 1)))
    while True:
        raw = prompt(text)
        if raw == "" and default_all:
            return cols
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        selected = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(cols):
                column = cols[int(part) - 1]
            elif part in names:
                column = names[part]
            else:
                print(f"字段不存在：{part}")
                valid = False
                break
            if column not in selected:
                selected.append(column)
        if valid and selected:
            return selected
        if valid and not selected:
            print("请至少选择一个字段。")
