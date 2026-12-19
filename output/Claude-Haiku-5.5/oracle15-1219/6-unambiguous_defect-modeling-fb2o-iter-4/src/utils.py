"""命令行输入输出与输入校验工具函数（所有提示信息均为中文）。"""
import os
import re

NAV_MAIN = "main"
NAV_QUIT = "quit"


class NavigationSignal(Exception):
    """用户输入导航指令（m / q / @编号）时抛出，由主循环捕获并处理。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def ask(prompt, allow_empty=False, nav=True):
    """读取一行输入（去除首尾空白）。nav=True 时识别导航指令。"""
    while True:
        raw = input(prompt).strip()
        if nav:
            lowered = raw.lower()
            if lowered == "m":
                raise NavigationSignal(NAV_MAIN)
            if lowered == "q":
                raise NavigationSignal(NAV_QUIT)
            if raw.startswith("@") and raw[1:].isdigit():
                raise NavigationSignal(raw[1:])
        if raw == "" and not allow_empty:
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_text(prompt, allow_empty=False):
    """读取自由文本（不识别导航指令，允许输入 m/q 等文字）。"""
    return ask(prompt, allow_empty=allow_empty, nav=False)


def ask_int(prompt, default=None, min_value=None, max_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ", allow_empty=default is not None)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None, max_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ", allow_empty=default is not None)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "默认 y" if default else "默认 n"
    while True:
        raw = ask(f"{prompt}（y/n，{hint}）: ", allow_empty=True).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_choice(title, options, prompt="请输入编号"):
    """options: [(value, label), ...]；返回选中项的 value。"""
    if not options:
        raise ValueError("没有可选项。")
    print(f"\n{title}")
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        raw = ask(f"{prompt}: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print("编号无效，请重新输入。")


def ask_multi_columns(columns, title, min_count=1, max_count=None,
                      prompt="请输入字段编号或字段名（多个用逗号分隔）"):
    names = [str(c) for c in columns]
    if not names:
        raise ValueError("没有可选字段。")
    print(f"\n{title}")
    for index, name in enumerate(names, 1):
        print(f"  {index}. {name}")
    while True:
        raw = ask(f"{prompt}: ")
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        chosen = []
        error = None
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            elif token in names:
                name = token
            else:
                error = f"字段 '{token}' 不存在。"
                break
            if name not in chosen:
                chosen.append(name)
        if error:
            print(error)
            continue
        if len(chosen) < min_count:
            print(f"请至少选择 {min_count} 个字段。")
            continue
        if max_count is not None and len(chosen) > max_count:
            print(f"最多只能选择 {max_count} 个字段。")
            continue
        return chosen


def ask_column(columns, title="可选字段", prompt="请选择字段（输入编号或字段名）"):
    return ask_multi_columns(columns, title, min_count=1, max_count=1, prompt=prompt)[0]


def ask_path(prompt, must_exist=True):
    while True:
        raw = ask(f"{prompt}: ").strip().strip('"').strip("'")
        if must_exist and not os.path.exists(raw):
            print("路径不存在，请重新输入。")
            continue
        return raw


def print_section(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("-" * 60)


def print_df(df, max_rows=50):
    if df is None:
        print("（无数据）")
        return
    if len(df) == 0:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
