"""通用工具函数：命令行输入校验、结果打印、列类型推断。"""

import re
import warnings
from typing import Dict, List, Sequence, Tuple

import pandas as pd

MODULE_KEYS = ("1", "2", "3", "4", "5", "6")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class NavigateSignal(Exception):
    """用户请求切换功能模块（m 返回主菜单，@编号 直接切换）。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


class QuitSignal(Exception):
    """用户请求退出程序。"""


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_info(message: str) -> None:
    print(message)


def print_title(title: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{title}\n{line}")


def print_table(df: pd.DataFrame) -> None:
    if df is None:
        print_info("（无数据）")
        return
    if len(df) == 0:
        print_info("（结果为空）")
        if len(df.columns) == 0:
            return
        print_info(" | ".join(str(c) for c in df.columns))
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 60):
        print(df.to_string(index=False))


def ask(prompt: str) -> str:
    """读取一行输入，统一处理导航指令 m / q / @编号。"""
    while True:
        raw = input(prompt).strip()
        lowered = raw.lower()
        if lowered == "q":
            raise QuitSignal()
        if lowered == "m":
            raise NavigateSignal("main")
        if re.fullmatch(r"@\d+", raw):
            target = raw[1:]
            if target in MODULE_KEYS:
                raise NavigateSignal(target)
            print_error("无效的功能编号，可用编号为 1 至 6。")
            continue
        return raw


def prompt_menu(valid_keys: Sequence[str]) -> str:
    while True:
        raw = ask("请输入功能编号: ")
        if raw in valid_keys:
            return raw
        print_error("无效的选项，请输入菜单中列出的编号。")


def prompt_int(prompt: str, min_value=None, max_value=None, default=None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def prompt_text(prompt: str, allow_empty: bool = False, default: str = None) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        raw = ask(f"{prompt} ({hint}): ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y（是）或 n（否）。")


def prompt_choice(title: str, options: Sequence[Tuple[str, str]], default: str = None) -> str:
    """options 为 (值, 显示名) 列表，返回所选项的值。"""
    print_info(title)
    for idx, (_, label) in enumerate(options, 1):
        print_info(f"  {idx}. {label}")
    while True:
        raw = ask("请输入编号: ")
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print_error(f"请输入 1 至 {len(options)} 之间的编号。")


def parse_selection(columns: Sequence[str], raw: str) -> List[str]:
    """解析用户输入的字段编号或名称（逗号分隔），返回按输入顺序去重的字段列表。"""
    items = [x.strip() for x in re.split(r"[,，]", raw) if x.strip()]
    if not items:
        raise ValueError("未输入任何内容，请重新输入。")
    selected: List[str] = []
    for item in items:
        if item.isdigit():
            idx = int(item)
            if not 1 <= idx <= len(columns):
                raise ValueError(f"编号 {idx} 超出范围（1-{len(columns)}）。")
            name = columns[idx - 1]
        elif item in columns:
            name = item
        else:
            raise ValueError(f"不存在的字段或名称: {item}")
        if name not in selected:
            selected.append(name)
    return selected


def prompt_columns(columns: Sequence[str], title: str,
                   allow_empty: bool = False, multiple: bool = True) -> List[str]:
    cols = [str(c) for c in columns]
    if not cols:
        raise ValueError("没有可供选择的字段。")
    print_info(title)
    for i, c in enumerate(cols, 1):
        print_info(f"  {i}. {c}")
    hint = "多个字段用逗号分隔" if multiple else "只选择一个字段"
    while True:
        raw = ask(f"请输入字段编号或名称（{hint}）: ")
        if raw == "" and allow_empty:
            return []
        try:
            selected = parse_selection(cols, raw)
        except ValueError as exc:
            print_error(str(exc))
            continue
        if not multiple and len(selected) != 1:
            print_error("只能选择一个字段。")
            continue
        return selected


def prompt_column(columns: Sequence[str], title: str) -> str:
    return prompt_columns(columns, title, multiple=False)[0]


def is_numeric_column(series: pd.Series) -> bool:
    return infer_column_type(series) == "numerical"


def infer_column_type(series: pd.Series) -> str:
    """推断字段类型：numerical（数值型）/ categorical（分类型）/ date（日期型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    values = series.dropna()
    if values.empty:
        return "categorical"
    sample = values.head(300)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
        if numeric_ratio >= 0.95:
            return "numerical"
        date_ratio = pd.to_datetime(sample.astype(str), errors="coerce").notna().mean()
    if date_ratio >= 0.9:
        return "date"
    return "categorical"


def column_types(df: pd.DataFrame) -> Dict[str, str]:
    return {str(col): infer_column_type(df[col]) for col in df.columns}
