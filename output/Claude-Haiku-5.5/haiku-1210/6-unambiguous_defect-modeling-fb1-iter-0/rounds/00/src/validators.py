"""命令行输入校验模块：所有用户输入均经过有效性检查，错误提示为中文。"""
import math
import os

from pandas.api.types import is_bool_dtype, is_numeric_dtype

NAV_COMMANDS = ("m", "q", "1", "2", "3", "4", "5", "6")


class NavigationRequest(Exception):
    """用户通过 :m / :q / :1~:6 请求切换功能时抛出。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_input(prompt):
    """读取一行输入；以 : 开头的导航命令会触发 NavigationRequest。"""
    raw = input(prompt).strip()
    if raw.startswith(":") and raw[1:].lower() in NAV_COMMANDS:
        raise NavigationRequest(raw[1:].lower())
    return raw


def prompt_text(prompt, allow_empty=False, default=None):
    while True:
        raw = read_input(prompt)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def prompt_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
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


def prompt_float(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：数值必须为有限数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def prompt_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def prompt_choice(prompt, options, default=None, show=True):
    """
    options 为 [(键, 标签), ...]。可输入序号或键名。
    返回选中项的键。
    """
    keys = [k for k, _ in options]
    if show:
        for i, (_, label) in enumerate(options, 1):
            print(f"  {i}. {label}")
    while True:
        raw = read_input(prompt).strip()
        if raw == "" and default is not None:
            return default
        if raw in keys:
            return raw
        lowered = raw.lower()
        for k in keys:
            if str(k).lower() == lowered:
                return k
        if raw.isdigit() and 1 <= int(raw) <= len(keys):
            return keys[int(raw) - 1]
        print("输入无效：请输入有效的选项编号。")


def prompt_existing_file(prompt, extensions=(".xlsx", ".xls")):
    while True:
        raw = read_input(prompt).strip().strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if not os.path.isfile(raw):
            print("文件不存在，请检查路径后重新输入。")
            continue
        if os.path.splitext(raw)[1].lower() not in extensions:
            print("文件格式不支持，支持的格式：" + "、".join(extensions))
            continue
        return os.path.abspath(raw)


def print_columns(df):
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        print(f"  {i}. {col}")


def find_column(text, df):
    """按字段名或序号查找字段，找不到返回 None。"""
    columns = list(df.columns)
    names = [str(c) for c in columns]
    if text in names:
        return columns[names.index(text)]
    if text.isdigit() and 1 <= int(text) <= len(columns):
        return columns[int(text) - 1]
    return None


def _check_numeric_column(df, col):
    return is_numeric_dtype(df[col]) and not is_bool_dtype(df[col])


def prompt_column(prompt, df, numeric=False):
    print_columns(df)
    while True:
        raw = prompt_text(prompt)
        col = find_column(raw, df)
        if col is None:
            print("字段不存在，请输入正确的字段名称或序号。")
            continue
        if numeric and not _check_numeric_column(df, col):
            print("该字段不是数值型，请重新选择。")
            continue
        return col


def prompt_column_list(prompt, df, numeric=False, min_count=1):
    print_columns(df)
    while True:
        raw = prompt_text(prompt)
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        cols = []
        error = None
        for part in parts:
            col = find_column(part, df)
            if col is None:
                error = f"字段不存在：{part}"
                break
            if numeric and not _check_numeric_column(df, col):
                error = f"字段 {part} 不是数值型。"
                break
            if col in cols:
                error = f"字段重复：{part}"
                break
            cols.append(col)
        if error:
            print(error + " 请重新输入。")
            continue
        if len(cols) < min_count:
            print(f"至少需要选择 {min_count} 个字段，请重新输入。")
            continue
        return cols


def parse_index_selection(text, total):
    """解析序号选择，如 "1,3-4" 或 "all"，返回 0 基索引列表。无效时抛出 ValueError。"""
    text = text.strip().lower()
    if text in ("all", "全部", "*"):
        return list(range(total))
    result = []
    for part in text.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            left, right = part.split("-", 1)
            if not (left.strip().isdigit() and right.strip().isdigit()):
                raise ValueError("格式错误")
            lo, hi = int(left), int(right)
            if lo > hi:
                raise ValueError("范围起止顺序错误")
            numbers = range(lo, hi + 1)
        elif part.isdigit():
            numbers = [int(part)]
        else:
            raise ValueError("包含无效字符")
        for n in numbers:
            if n < 1 or n > total:
                raise ValueError("序号超出范围")
            if n - 1 not in result:
                result.append(n - 1)
    if not result:
        raise ValueError("未选择任何项")
    return result


def prompt_index_selection(prompt, total):
    while True:
        raw = prompt_text(prompt)
        try:
            return parse_index_selection(raw, total)
        except ValueError:
            print("序号输入无效，请按提示重新输入（例如 1,3-4 或 all）。")
