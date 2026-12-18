"""命令行输入校验工具，所有错误提示均为中文。"""

import math
import os

from analysis.statistics import NUMERICAL, detect_field_type

_YES = {"y", "yes", "是", "1"}
_NO = {"n", "no", "否", "0"}


def ask_text(prompt, default=None, allow_empty=False):
    """读取非空文本；可指定默认值或允许为空。"""
    while True:
        raw = input(prompt).strip()
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, minimum=None, maximum=None):
    """读取整数并校验范围。"""
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入错误：请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_float(prompt, default=None, minimum=None, maximum=None):
    """读取有限浮点数并校验范围。"""
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：请输入有限的数字。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：请输入不小于 {minimum} 的数字。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入错误：请输入不大于 {maximum} 的数字。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    """读取是/否选择。"""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {hint}: ").strip().lower()
        if not raw:
            return default
        if raw in _YES:
            return True
        if raw in _NO:
            return False
        print("输入错误：请输入 y 或 n。")


def ask_choice(prompt, options):
    """显示选项字典（键 -> 名称）并返回用户选择的键。"""
    print(prompt)
    for key, label in options.items():
        print(f"  [{key}] {label}")
    while True:
        raw = input("请输入编号: ").strip().lower()
        if raw in options:
            return raw
        print("输入错误：编号不存在，请重新选择。")


def ask_option(prompt, items):
    """从列表中选择一项并返回该项。"""
    print(prompt)
    for i, item in enumerate(items, 1):
        print(f"  [{i}] {item}")
    while True:
        raw = input("请输入编号: ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            return items[int(raw) - 1]
        print("输入错误：请输入列表中的有效编号。")


def _resolve(token, candidates):
    """将用户输入解析为候选项：优先按名称匹配，其次按编号匹配。"""
    token = str(token).strip()
    if not token:
        return None
    for candidate in candidates:
        if str(candidate) == token:
            return candidate
    if token.isdigit() and 1 <= int(token) <= len(candidates):
        return candidates[int(token) - 1]
    return None


def _is_numeric_field(series):
    return detect_field_type(series) == NUMERICAL


def _candidate_columns(df, numeric_only):
    return [c for c in df.columns if not numeric_only or _is_numeric_field(df[c])]


def _print_columns(df, candidates):
    for i, col in enumerate(candidates, 1):
        print(f"  [{i}] {col}")


def ask_column(df, prompt, numeric_only=False):
    """选择单个字段，返回字段名。"""
    candidates = _candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("没有符合条件的字段可供选择。")
    print(prompt)
    _print_columns(df, candidates)
    while True:
        raw = input("请输入字段编号或字段名: ")
        hit = _resolve(raw, candidates)
        if hit is not None:
            return hit
        print("输入错误：字段不存在或不符合条件，请重新输入。")


def ask_columns(df, prompt, numeric_only=False, min_count=1):
    """选择多个字段（逗号分隔），返回字段名列表。"""
    candidates = _candidate_columns(df, numeric_only)
    if not candidates:
        raise ValueError("没有符合条件的字段可供选择。")
    print(prompt)
    _print_columns(df, candidates)
    while True:
        raw = input("请输入字段编号或字段名（多个用逗号分隔）: ").replace("，", ",")
        tokens = [t for t in raw.split(",") if t.strip()]
        selected = []
        bad = None
        for token in tokens:
            hit = _resolve(token, candidates)
            if hit is None:
                bad = token.strip()
                break
            if hit not in selected:
                selected.append(hit)
        if bad is not None:
            print(f"输入错误：字段 '{bad}' 不存在或不符合条件，请重新输入。")
            continue
        if len(selected) < min_count:
            print(f"输入错误：至少需要选择 {min_count} 个字段。")
            continue
        return selected


def ask_file_path(prompt, must_exist=True, extensions=None):
    """读取文件路径，校验存在性与扩展名。"""
    while True:
        raw = input(prompt).strip().strip('"').strip("'")
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        path = os.path.expanduser(raw)
        if extensions and os.path.splitext(path)[1].lower() not in extensions:
            print(f"输入错误：仅支持以下格式：{', '.join(extensions)}")
            continue
        if must_exist and not os.path.isfile(path):
            print("输入错误：文件不存在，请重新输入。")
            continue
        return path


def ask_sheet_selection(names):
    """选择工作表：输入 all/全部 表示全部，或输入编号/名称（逗号分隔）。"""
    print("请选择工作表（输入编号或名称，多个用逗号分隔；输入 all 或 全部 表示全部）:")
    for i, name in enumerate(names, 1):
        print(f"  [{i}] {name}")
    while True:
        raw = input("请输入选择: ").strip()
        if raw.lower() in ("all", "全部"):
            return list(names)
        tokens = [t for t in raw.replace("，", ",").split(",") if t.strip()]
        if not tokens:
            print("输入不能为空，请重新输入。")
            continue
        selected = []
        bad = None
        for token in tokens:
            hit = _resolve(token, names)
            if hit is None:
                bad = token.strip()
                break
            if hit not in selected:
                selected.append(hit)
        if bad is not None:
            print(f"输入错误：工作表 '{bad}' 不存在，请重新输入。")
            continue
        return selected


def ask_directory(prompt, default="."):
    """读取目录路径，允许使用默认值。"""
    raw = input(f"{prompt}（默认 {default}）: ").strip().strip('"') or default
    return os.path.expanduser(raw)
