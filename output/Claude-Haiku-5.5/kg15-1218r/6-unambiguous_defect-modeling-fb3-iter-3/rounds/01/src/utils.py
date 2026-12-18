"""命令行输入校验与输出辅助函数。"""
import math
import os


class BackToMenu(Exception):
    """用户输入返回指令（q / 返回）时抛出，用于取消当前操作并返回上一级。"""


BACK_COMMANDS = ("q", "Q", "返回")


def read_line(prompt=""):
    """读取一行原始输入；输入流结束时安全退出程序。"""
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n检测到输入结束，程序已退出。")


def ask(prompt=""):
    """读取用户输入；若输入返回指令则抛出 BackToMenu。"""
    value = read_line(prompt)
    if value in BACK_COMMANDS:
        raise BackToMenu()
    return value


def print_title(text):
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)


def print_info(text):
    print(text)


def print_error(text):
    print(f"【错误】{text}")


def print_success(text):
    print(f"【成功】{text}")


def print_dataframe(df, max_rows=50):
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.to_string(index=False, max_rows=max_rows))


def ask_text(prompt, default=None, allow_empty=False):
    """读取文本输入。default 非空时回车使用默认值；allow_empty 为 True 时允许空字符串。"""
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        if raw == "" and not allow_empty:
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def _ask_number(prompt, cast, default=None, min_value=None, max_value=None):
    hint = f"（默认 {default}）" if default is not None else ""
    type_name = "整数" if cast is int else "数字"
    while True:
        raw = ask(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return default
        try:
            value = cast(raw)
        except ValueError:
            print_error(f"请输入有效的{type_name}。")
            continue
        if cast is float and not math.isfinite(value):
            print_error(f"请输入有效的{type_name}。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_int(prompt, default=None, min_value=None, max_value=None):
    return _ask_number(prompt, int, default, min_value, max_value)


def ask_float(prompt, default=None, min_value=None, max_value=None):
    return _ask_number(prompt, float, default, min_value, max_value)


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_option(prompt, options):
    """单项选择。options 为 (值, 显示名称) 列表，返回所选值。可输入编号。"""
    print(prompt)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print_error(f"请输入 1 到 {len(options)} 之间的编号。")


def ask_multi_option(prompt, items):
    """多项选择。返回所选元素列表（保持输入顺序、去重）。输入 all 表示全部。"""
    items = list(items)
    if not items:
        raise ValueError("没有可选的项目。")
    print(prompt)
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")
    while True:
        raw = ask("请输入编号（多个用逗号分隔，输入 all 表示全部）: ")
        if raw.lower() == "all":
            return list(items)
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        if not parts:
            print_error("输入不能为空。")
            continue
        if all(p.isdigit() and 1 <= int(p) <= len(items) for p in parts):
            chosen = []
            for p in parts:
                item = items[int(p) - 1]
                if item not in chosen:
                    chosen.append(item)
            return chosen
        print_error("包含无效编号，请重新输入。")


def ask_column(columns, prompt):
    """从字段列表中选择一个字段，可输入编号或字段名。"""
    columns = list(columns)
    if not columns:
        raise ValueError("当前没有可选的字段。")
    print(prompt)
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        raw = ask("请输入字段编号或名称: ")
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        if raw in columns:
            return raw
        print_error("字段不存在，请重新输入。")


def _clean_path(raw):
    return raw.strip().strip('"').strip("'")


def ask_file_path(prompt, extensions=None):
    """读取已存在的文件路径，并校验扩展名（小写，带点号）。"""
    while True:
        raw = _clean_path(ask(f"{prompt}: "))
        if not raw:
            print_error("路径不能为空。")
            continue
        path = os.path.abspath(raw)
        if not os.path.isfile(path):
            print_error("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(path)[1].lower() not in extensions:
            print_error("文件格式不正确，仅支持：" + "、".join(extensions))
            continue
        return path


def ask_dir_path(prompt):
    """读取目录路径；目录不存在时询问是否创建。"""
    while True:
        raw = _clean_path(ask(f"{prompt}: "))
        if not raw:
            print_error("路径不能为空。")
            continue
        path = os.path.abspath(raw)
        if os.path.exists(path) and not os.path.isdir(path):
            print_error("该路径已存在且不是目录，请重新输入。")
            continue
        if not os.path.isdir(path):
            if not ask_yes_no("目录不存在，是否创建？", default=True):
                continue
            try:
                os.makedirs(path, exist_ok=True)
            except OSError as exc:
                print_error(f"创建目录失败：{exc}")
                continue
        return path
