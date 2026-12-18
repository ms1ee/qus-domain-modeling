"""Console input validation, navigation and display helpers."""

import re

import pandas as pd

from analysis import is_numerical_column


class NavigationSignal(BaseException):
    """Raised when the user issues a global navigation command."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class ExitSignal(BaseException):
    """Raised when the user asks to quit the program."""


GLOBAL_COMMAND_HELP = "全局命令：/m 返回主菜单，/1~/6 直接切换功能，/q 退出程序"


def ask(prompt=""):
    """Read a line from the user and process global commands."""
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered == "/q":
        raise ExitSignal()
    if lowered == "/m":
        raise NavigationSignal("main")
    matched = re.fullmatch(r"/([1-6])", lowered)
    if matched:
        raise NavigationSignal(int(matched.group(1)))
    return raw


def print_error(message):
    print(f"【错误】{message}")


def print_title(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def prompt_option(title, items, zero_label="返回主菜单"):
    """Show a numbered menu and return the chosen index (0 means back/exit)."""
    print_title(title)
    for index, item in enumerate(items, start=1):
        print(f"  {index}. {item}")
    print(f"  0. {zero_label}")
    print(f"  ({GLOBAL_COMMAND_HELP})")
    return prompt_int("请输入功能序号: ", minimum=0, maximum=len(items))


def prompt_choice(title, options):
    """Show options and return the 0-based index of the chosen one."""
    print(title)
    for index, item in enumerate(options, start=1):
        print(f"  {index}. {item}")
    return prompt_int("请输入序号: ", minimum=1, maximum=len(options)) - 1


def prompt_int(prompt, default=None, minimum=None, maximum=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入值不能大于 {maximum}。")
            continue
        return value


def prompt_float(prompt, default=None, minimum=None, maximum=None):
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数值。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print_error("数值无效，请重新输入。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入值不能大于 {maximum}。")
            continue
        return value


def prompt_text(prompt, default=None, allow_empty=False):
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print_error("输入不能为空，请重新输入。")


def prompt_yes_no(prompt, default=False):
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


def unescape(text):
    """Convert literal \\t and \\n sequences typed by the user into control characters."""
    return text.replace("\\t", "\t").replace("\\n", "\n")


def print_df(df, max_rows=20):
    if df is None:
        print("（无数据）")
        return
    with pd.option_context("display.max_columns", None, "display.width", 220,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"...（共 {len(df)} 行，仅显示前 {max_rows} 行）")


def _resolve_columns(df, raw, numeric, columns):
    str_map = {str(c): c for c in columns}
    tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
    selected = []
    for token in tokens:
        if token in str_map:
            column = str_map[token]
        elif token.isdigit() and 1 <= int(token) <= len(columns):
            column = columns[int(token) - 1]
        else:
            return None, f"字段 '{token}' 不存在，请输入序号或字段名。"
        if numeric and not is_numerical_column(df[column]):
            return None, f"字段 '{column}' 不是数值型字段。"
        if column not in selected:
            selected.append(column)
    return selected, None


def _print_columns(columns):
    print("可选字段：")
    for index, column in enumerate(columns, start=1):
        print(f"  {index}. {column}")


def prompt_column(df, prompt="请选择字段", numeric=False, exclude=None):
    """Prompt for a single column (by number or name)."""
    columns = [c for c in df.columns if not exclude or c not in exclude]
    if not columns:
        raise ValueError("没有可选择的字段。")
    _print_columns(columns)
    while True:
        raw = ask(f"{prompt}: ")
        selected, error = _resolve_columns(df, raw, numeric, columns)
        if error:
            print_error(error)
            continue
        if not selected:
            print_error("请输入字段序号或名称。")
            continue
        if len(selected) > 1:
            print_error("此处只能选择一个字段。")
            continue
        return selected[0]


def prompt_columns(df, prompt="请选择字段（多个用逗号分隔）", numeric=False, exclude=None, min_count=1):
    """Prompt for one or more columns."""
    columns = [c for c in df.columns if not exclude or c not in exclude]
    if not columns:
        raise ValueError("没有可选择的字段。")
    _print_columns(columns)
    while True:
        raw = ask(f"{prompt}: ")
        selected, error = _resolve_columns(df, raw, numeric, columns)
        if error:
            print_error(error)
            continue
        if len(selected) < min_count:
            print_error(f"至少需要选择 {min_count} 个字段。")
            continue
        return selected


def prompt_sheet_selection(names):
    """Prompt for worksheet selection by number/name; 'all' selects every sheet."""
    print("工作簿中包含以下工作表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    while True:
        raw = ask("请输入要导入的工作表序号或名称（多个用逗号分隔，输入 all 导入全部）: ")
        if raw.lower() in ("all", "全部"):
            return list(names)
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            print_error("请至少选择一个工作表。")
            continue
        selected = []
        error = None
        for token in tokens:
            if token in names:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            else:
                error = f"工作表 '{token}' 不存在。"
                break
            if name not in selected:
                selected.append(name)
        if error:
            print_error(error)
            continue
        return selected
