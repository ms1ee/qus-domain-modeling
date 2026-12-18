"""Console input helpers with Chinese validation messages."""
import os
import re

import pandas as pd

NAV_COMMANDS = {":m": "main", ":h": "h", ":q": "q"}
NAV_COMMANDS.update({f":{i}": str(i) for i in range(1, 6)})
COMMAND_HELP = "全局命令: :m 返回主菜单 | :h 历史记录 | :1~:5 直接切换功能 | :q 退出程序"
SPLIT_PATTERN = re.compile(r"[,，\s]+")
YES_WORDS = ("y", "yes", "是")
NO_WORDS = ("n", "no", "否")


class NavigateSignal(Exception):
    """Raised when the user enters a global navigation command."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def _check_navigation(text):
    key = text.strip().lower()
    if key in NAV_COMMANDS:
        raise NavigateSignal(NAV_COMMANDS[key])


def ask(prompt, allow_empty=False):
    """Read a stripped line; empty input is rejected unless allowed."""
    while True:
        raw = input(prompt).strip()
        _check_navigation(raw)
        if raw == "" and not allow_empty:
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_raw(prompt):
    """Read a line without stripping (used for delimiters, connectors, etc.)."""
    raw = input(prompt)
    _check_navigation(raw)
    return raw


def ask_int(prompt, min_value=None, max_value=None, default=None):
    allow_empty = default is not None
    while True:
        raw = ask(prompt, allow_empty=allow_empty)
        if raw == "":
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入超出范围，请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入超出范围，请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_index(prompt, options, default=None):
    """Show numbered options and return the 0-based index of the choice."""
    options = list(options)
    if not options:
        raise ValueError("没有可选项")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    count = len(options)
    default_value = None if default is None else default + 1
    number = ask_int(f"{prompt} (1-{count}): ", 1, count, default=default_value)
    return number - 1


def ask_yes_no(prompt, default=None):
    allow_empty = default is not None
    hint = ""
    if default is True:
        hint = " [Y/n]"
    elif default is False:
        hint = " [y/N]"
    while True:
        raw = ask(f"{prompt}{hint}: ", allow_empty=allow_empty).lower()
        if raw == "":
            return default
        if raw in YES_WORDS:
            return True
        if raw in NO_WORDS:
            return False
        print("输入无效，请输入 y 或 n。")


def ask_file_path(prompt, extensions=None):
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if not os.path.isfile(raw):
            print("文件不存在，请检查路径后重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return os.path.abspath(raw)


def ask_dir(prompt, default):
    raw = ask(f"{prompt}(默认 {default}): ", allow_empty=True)
    path = raw.strip().strip('"').strip("'") or default
    return os.path.abspath(path)


def resolve_token(token, candidates):
    """Resolve a name or 1-based index token to a candidate, or None."""
    text = str(token).strip()
    for candidate in candidates:
        if str(candidate) == text:
            return candidate
    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(candidates):
            return candidates[index - 1]
    return None


def ask_multi_choice(prompt, candidates, allow_all=False, min_count=1):
    """Ask for several candidates by numbers or names, separated by commas."""
    candidates = list(candidates)
    if not candidates:
        raise ValueError("没有可选项")
    for i, candidate in enumerate(candidates, 1):
        print(f"  {i}. {candidate}")
    hint = "，输入 all 表示全部" if allow_all else ""
    while True:
        raw = ask(f"{prompt}(多个用逗号分隔{hint}): ")
        if allow_all and raw.lower() == "all":
            return list(candidates)
        tokens = [t for t in SPLIT_PATTERN.split(raw) if t]
        chosen = []
        invalid = []
        for token in tokens:
            value = resolve_token(token, candidates)
            if value is None:
                invalid.append(token)
            elif value not in chosen:
                chosen.append(value)
        if invalid:
            print(f"以下选项无效：{', '.join(invalid)}，请重新输入。")
            continue
        if len(chosen) < min_count:
            print(f"至少需要选择 {min_count} 项，请重新输入。")
            continue
        return chosen


def print_title(title):
    print()
    print("=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_table(df, max_rows=20):
    if df is None or len(df.columns) == 0:
        print("(无数据)")
        return
    total = len(df)
    print(f"共 {total} 行，{len(df.columns)} 列")
    if total == 0:
        print("(无记录)")
        return
    with pd.option_context("display.max_columns", 50, "display.width", 200,
                           "display.max_colwidth", 60):
        print(df.head(max_rows).to_string())
    if total > max_rows:
        print(f"... 仅显示前 {max_rows} 行")
