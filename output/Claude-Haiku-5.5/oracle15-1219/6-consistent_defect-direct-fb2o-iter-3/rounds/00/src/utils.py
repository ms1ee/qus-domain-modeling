"""通用工具：输入校验、菜单交互、字段选择、结果打印与名称规范化。"""

import math
import re

import pandas as pd

MODULE_COUNT = 6


class ModuleSwitch(Exception):
    """用户输入 @编号 时抛出，用于在功能模块之间直接切换。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


_ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
_RESERVED_SHEET_NAMES = {"history"}


def is_numeric_series(series):
    """判断序列是否为数值型（布尔型不视为数值型）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def numeric_columns(df):
    """返回 DataFrame 中所有数值型字段名。"""
    return [c for c in df.columns if is_numeric_series(df[c])]


def check_column(df, column):
    """检查字段是否存在。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def safe_input(text=""):
    try:
        return input(text)
    except EOFError:
        raise SystemExit("\n检测到输入结束，程序已退出。")


def input_text(text):
    """读取原始文本（保留空格，允许为空）。"""
    return safe_input(text)


def input_nonempty(text):
    while True:
        value = safe_input(text).strip()
        if value:
            return value
        print("输入错误：内容不能为空，请重新输入。")


def _range_text(min_value, max_value):
    lo = "不限" if min_value is None else str(min_value)
    hi = "不限" if max_value is None else str(max_value)
    return f"{lo} 至 {hi}"


def input_int(text, min_value=None, max_value=None, default=None):
    while True:
        raw = safe_input(text).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"输入错误：请输入 {_range_text(min_value, max_value)} 之间的整数。")
            continue
        return value


def input_float(text, min_value=None, max_value=None, default=None):
    while True:
        raw = safe_input(text).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入错误：数值必须为有限数字。")
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"输入错误：请输入 {_range_text(min_value, max_value)} 之间的数值。")
            continue
        return value


def input_yes_no(text, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = safe_input(f"{text} {hint}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("输入错误：请输入 y 或 n。")


def input_index_list(text, total, default=None):
    """读取多个编号（逗号分隔），编号范围 1..total，返回排序去重后的列表。"""
    while True:
        raw = safe_input(text).strip()
        if not raw and default is not None:
            return list(default)
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        try:
            indexes = sorted({int(t) for t in tokens})
        except ValueError:
            print("输入错误：请输入编号，多个编号用逗号分隔。")
            continue
        if not indexes or any(i < 1 or i > total for i in indexes):
            print(f"输入错误：编号必须在 1 至 {total} 之间。")
            continue
        return indexes


def ask_option(title, options, default_index=None):
    """展示选项列表，返回所选选项的键。options 为 [(键, 显示文本), ...]。"""
    print(f"\n{title}：")
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    hint = f"（默认 {default_index + 1}）" if default_index is not None else ""
    while True:
        raw = safe_input(f"请选择编号{hint}: ").strip()
        if not raw and default_index is not None:
            return options[default_index][0]
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print(f"输入错误：请输入 1 至 {len(options)} 之间的编号。")


def menu_choice(title, labels):
    """显示子菜单。返回所选编号（1 起）；输入 0 返回 None；输入 @编号 抛出 ModuleSwitch。"""
    print(f"\n==== {title} ====")
    for i, label in enumerate(labels, 1):
        print(f"  {i}. {label}")
    print("  0. 返回主菜单")
    print(f"  提示：输入 @1 至 @{MODULE_COUNT} 可直接切换到对应功能模块")
    while True:
        raw = safe_input("请输入操作编号: ").strip()
        if raw == "0":
            return None
        if raw.startswith("@"):
            body = raw[1:].strip()
            if body.isdigit() and 1 <= int(body) <= MODULE_COUNT:
                raise ModuleSwitch(int(body))
            print(f"输入错误：模块编号应为 1 至 {MODULE_COUNT} 之间的整数。")
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(labels):
            return int(raw)
        print(f"输入错误：请输入 0 至 {len(labels)} 之间的编号，或使用 @编号 切换模块。")


def select_columns(candidates, title, multiple=False, allow_empty=False):
    """交互式选择字段，返回字段名列表。支持编号或字段名输入。"""
    if not candidates:
        raise ValueError(f"{title}：当前没有可选字段。")
    print(f"\n{title}（可选字段）：")
    for i, col in enumerate(candidates, 1):
        print(f"  {i}. {col}")
    hint = "多个字段用逗号分隔" if multiple else "只能选择一个字段"
    while True:
        raw = safe_input(f"请输入字段编号或名称（{hint}）: ").strip()
        if not raw:
            if allow_empty:
                return []
            print("输入错误：字段选择不能为空。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        chosen = []
        error = None
        for token in tokens:
            if token in candidates:
                col = token
            elif token.isdigit() and 1 <= int(token) <= len(candidates):
                col = candidates[int(token) - 1]
            else:
                error = f"输入错误：未找到字段“{token}”，请重新输入。"
                break
            if col not in chosen:
                chosen.append(col)
        if error:
            print(error)
            continue
        if not chosen:
            print("输入错误：请至少选择一个字段。")
            continue
        if not multiple and len(chosen) > 1:
            print("输入错误：此处只能选择一个字段。")
            continue
        return chosen


def print_dataframe(df, max_rows=None):
    """打印 DataFrame（可限制行数）。"""
    if df is None:
        print("（无数据）")
        return
    if len(df) == 0:
        print("（空表：0 行）")
        print(list(df.columns))
        return
    view = df if max_rows is None else df.head(max_rows)
    print(view.to_string(max_colwidth=30))
    if max_rows is not None and len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


def legal_sheet_name(name, used=None):
    """将任意文本转换为合法的 Excel 工作表名（<=31 字符，不含 []:*?/\\，不重复）。"""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:31]
    if text.lower() in _RESERVED_SHEET_NAMES:
        text = (text + "_sheet")[:31]
    if used is None:
        return text
    base = text
    idx = 1
    while text.lower() in {u.lower() for u in used}:
        suffix = f"_{idx}"
        text = base[:31 - len(suffix)] + suffix
        idx += 1
    used.add(text)
    return text


def sanitize_filename(value):
    """将任意文本转换为安全的文件名片段。"""
    text = _ILLEGAL_FILE_CHARS.sub("_", str(value)).strip("._")
    return text[:80] or "空值"
</replace>
