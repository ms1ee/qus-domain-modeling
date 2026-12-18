"""命令行通用工具：输入读取与校验、选择菜单、表格与标题输出。"""

import math

import pandas as pd


class NavigateTo(Exception):
    """用户输入 #编号 或 #m 时抛出，用于在任意位置直接切换功能模块。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


MODULE_SHORTCUTS = {
    "1": "import",
    "2": "format",
    "3": "clean",
    "4": "stats",
    "5": "export",
    "6": "history",
}


def read_line(prompt: str = "") -> str:
    """读取一行输入；若以 # 开头则解析为模块跳转指令。"""
    while True:
        raw = input(prompt).strip()
        if not raw.startswith("#"):
            return raw
        code = raw[1:].strip().lower()
        if code == "m":
            raise NavigateTo("main")
        if code in MODULE_SHORTCUTS:
            raise NavigateTo(MODULE_SHORTCUTS[code])
        print("无效的跳转指令。可用指令：#1 数据导入，#2 数据格式操作，#3 数据内容清洗，"
              "#4 统计分析，#5 数据拆分与导出，#6 操作历史记录，#m 返回主菜单。")


def ask_text(prompt, default=None, allow_empty=False) -> str:
    """询问文本输入。default 非空时回车使用默认值；allow_empty 为 True 时允许返回空串。"""
    suffix = f"（默认：{default}）" if default is not None and default != "" else ""
    while True:
        text = read_line(f"{prompt}{suffix}: ")
        if text == "":
            if default is not None:
                return str(default)
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return text


def ask_int(prompt, default=None, min_value=None, max_value=None) -> int:
    """询问整数输入并校验范围。"""
    while True:
        text = ask_text(prompt, default=default)
        try:
            value = int(text)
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


def ask_float(prompt, default=None, min_value=None, strict=False) -> float:
    """询问浮点数输入。strict 为 True 时要求严格大于 min_value。"""
    while True:
        text = ask_text(prompt, default=default)
        try:
            value = float(text)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if min_value is not None:
            if strict and value <= min_value:
                print(f"输入无效：数值必须大于 {min_value}。")
                continue
            if not strict and value < min_value:
                print(f"输入无效：数值不能小于 {min_value}。")
                continue
        return value


def ask_yes_no(prompt, default=False) -> bool:
    """询问是/否。"""
    hint = "Y/n" if default else "y/N"
    while True:
        text = read_line(f"{prompt} [{hint}]: ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_choice(prompt, options):
    """显示带序号的选项列表，返回所选选项的值。options 为 (value, label) 列表。"""
    print(prompt)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        text = read_line("请输入序号: ")
        if text.isdigit() and 1 <= int(text) <= len(options):
            return options[int(text) - 1][0]
        print(f"输入无效：请输入 1~{len(options)} 之间的序号。")


def ask_index_list(count, prompt) -> list:
    """询问以逗号分隔的序号列表（从1开始），返回从0开始的去重索引列表。"""
    while True:
        text = ask_text(prompt)
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        try:
            indexes = [int(p) - 1 for p in parts]
        except ValueError:
            print("输入无效：请输入以逗号分隔的数字序号。")
            continue
        if not indexes:
            print("输入无效：至少选择一项。")
            continue
        if any(i < 0 or i >= count for i in indexes):
            print(f"输入无效：序号必须在 1~{count} 之间。")
            continue
        return list(dict.fromkeys(indexes))


def ask_column(columns, prompt) -> str:
    """显示字段列表，询问字段序号或字段名称，返回字段名。"""
    columns = list(columns)
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        text = ask_text(prompt)
        if text.isdigit() and 1 <= int(text) <= len(columns):
            return columns[int(text) - 1]
        if text in columns:
            return text
        print("输入无效：请输入字段序号或字段名称。")


def ask_columns(columns, prompt, min_count=1) -> list:
    """询问多个字段（序号或名称，逗号分隔），返回字段名列表。"""
    columns = list(columns)
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        text = ask_text(prompt)
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        chosen = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(columns):
                item = columns[int(part) - 1]
            elif part in columns:
                item = part
            else:
                print(f"输入无效：字段 {part} 不存在。")
                valid = False
                break
            if item not in chosen:
                chosen.append(item)
        if not valid:
            continue
        if len(chosen) < min_count:
            print(f"输入无效：至少需要选择 {min_count} 个字段。")
            continue
        return chosen


def print_title(text):
    """打印标题栏。"""
    print("\n" + "=" * 56)
    print(f" {text}")
    print("=" * 56)


def print_table(df: pd.DataFrame, max_rows=50):
    """以文本表格形式打印 DataFrame，超过 max_rows 时仅显示前 max_rows 行。"""
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 60):
        if len(df) > max_rows:
            print(df.head(max_rows).to_string(index=False))
            print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
        else:
            print(df.to_string(index=False))
