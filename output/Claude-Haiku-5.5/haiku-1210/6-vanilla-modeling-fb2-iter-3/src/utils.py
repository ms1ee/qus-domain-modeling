"""通用工具：交互输入校验、全局导航命令、字段与文件名辅助函数。"""

import codecs
import math
import os
import re

import pandas as pd


class BackToMain(Exception):
    """用户输入 /m 时抛出，用于返回主菜单。"""


class JumpTo(Exception):
    """用户输入 /1 至 /6 时抛出，用于直接切换到对应的主功能。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


_JUMP_PATTERN = re.compile(r"/([1-6])")


def read_input(message: str) -> str:
    """读取一行输入，并处理全局导航命令 /m 与 /1~/6。"""
    raw = input(message).strip()
    if raw.lower() == "/m":
        raise BackToMain()
    jump = _JUMP_PATTERN.fullmatch(raw)
    if jump:
        raise JumpTo(jump.group(1))
    return raw


def ask_text(message: str, allow_empty: bool = False) -> str:
    """请求文本输入；allow_empty 为 False 时不允许空输入。"""
    while True:
        value = read_input(message)
        if value or allow_empty:
            return value
        print("输入不能为空，请重新输入。")


def ask_int(message: str, default: int | None = None,
            minimum: int | None = None, maximum: int | None = None) -> int:
    """请求整数输入，并校验取值范围。"""
    while True:
        raw = read_input(message)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入值不能小于 {minimum}，请重新输入。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入值不能大于 {maximum}，请重新输入。")
            continue
        return value


def ask_positive_float(message: str) -> float:
    """请求大于 0 的有限浮点数。"""
    while True:
        raw = read_input(message)
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数值。")
            continue
        if not math.isfinite(value) or value <= 0:
            print("请输入大于 0 的有效数值。")
            continue
        return value


def ask_choice(title: str, options: dict[str, str],
               prompt: str = "请输入选项编号: ", default: str | None = None) -> str:
    """展示选项列表并返回用户选择的键。"""
    print(title)
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        if raw in options:
            return raw
        print("无效选项，请输入上方列表中的编号。")


def ask_yes_no(message: str, default: bool = False) -> bool:
    """请求是/否确认。"""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = read_input(f"{message} ({hint}): ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_file(message: str, extensions: tuple[str, ...] | None = None) -> str:
    """请求一个已存在的文件路径，并校验扩展名。"""
    while True:
        raw = read_input(message).strip().strip('"').strip("'")
        if not raw:
            print("文件路径不能为空，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件类型不支持，仅支持: {', '.join(extensions)}")
            continue
        if not os.path.isfile(raw):
            print("文件不存在，请检查路径后重新输入。")
            continue
        return raw


def validate_encoding(encoding: str) -> None:
    """校验编码名称是否受 Python 支持。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def ask_encoding(message: str, default: str = "utf-8-sig") -> str:
    """请求文件编码，回车使用默认值。"""
    while True:
        raw = read_input(message)
        if raw == "":
            return default
        try:
            validate_encoding(raw)
            return raw
        except ValueError:
            print("不支持的编码，请输入有效编码（如 utf-8、utf-8-sig、gbk）。")


def is_numeric_column(series: pd.Series) -> bool:
    """判断序列是否为数值型（排除布尔型）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def require_column(df: pd.DataFrame, column: str) -> None:
    """确保字段存在于数据中。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _candidate_columns(df: pd.DataFrame, numeric_only: bool, exclude=()) -> list[str]:
    return [c for c in df.columns
            if c not in exclude and (not numeric_only or is_numeric_column(df[c]))]


def _print_columns(columns: list[str]) -> None:
    print("可选字段:")
    for index, name in enumerate(columns, 1):
        print(f"  {index}. {name}")


def ask_column(df: pd.DataFrame, message: str, numeric_only: bool = False) -> str:
    """请求单个字段（支持字段名或编号）。"""
    columns = _candidate_columns(df, numeric_only)
    if not columns:
        raise ValueError("当前数据中没有可选的" + ("数值型" if numeric_only else "") + "字段。")
    _print_columns(columns)
    while True:
        raw = read_input(message)
        if raw in columns:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        print("字段无效，请输入上表中的字段名或编号。")


def ask_columns(df: pd.DataFrame, message: str, numeric_only: bool = False,
                min_count: int = 1, exclude=(), allow_empty: bool = False) -> list[str]:
    """请求多个字段（逗号分隔，支持字段名或编号）。"""
    columns = _candidate_columns(df, numeric_only, exclude)
    if not columns:
        raise ValueError("当前数据中没有可选的" + ("数值型" if numeric_only else "") + "字段。")
    _print_columns(columns)
    while True:
        raw = read_input(message)
        if raw == "" and allow_empty:
            return []
        parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
        selected: list[str] = []
        valid = True
        for part in parts:
            if part in columns:
                picked = part
            elif part.isdigit() and 1 <= int(part) <= len(columns):
                picked = columns[int(part) - 1]
            else:
                print(f"无效字段：{part}，请重新输入。")
                valid = False
                break
            if picked not in selected:
                selected.append(picked)
        if not valid:
            continue
        if len(selected) < min_count:
            print(f"至少需要选择 {min_count} 个字段，请重新输入。")
            continue
        return selected


def safe_filename(value, max_len: int = 80) -> str:
    """将任意文本转换为安全的文件名片段。"""
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(value)).strip(" ._")
    return (cleaned or "file")[:max_len]


def unique_name(name: str, used: set, max_len: int | None = None) -> str:
    """在已使用集合（小写）中生成唯一名称，并将其登记到集合中。"""
    base = name if max_len is None else name[:max_len]
    candidate = base
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        index += 1
        head = base if max_len is None else base[: max_len - len(suffix)]
        candidate = head + suffix
    used.add(candidate.lower())
    return candidate
