"""控制台输入输出辅助函数。所有用户输入均进行有效性校验，并给出中文提示。"""
import math

import pandas as pd


def print_title(text: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{text}\n{line}")


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_success(message: str) -> None:
    print(f"[成功] {message}")


def print_warning(message: str) -> None:
    print(f"[提示] {message}")


def print_options(options: list) -> None:
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")


def print_dataframe(df: pd.DataFrame, max_rows=None) -> None:
    view = df if max_rows is None else df.head(max_rows)
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 40):
        print(view.to_string(index=False))


def pause() -> None:
    input("\n按回车键继续...")


def input_text(prompt: str, allow_empty: bool = False) -> str:
    while True:
        value = input(prompt).strip()
        if value or allow_empty:
            return value
        print_error("输入不能为空，请重新输入。")


def input_int(prompt: str, default=None, min_value=None, max_value=None) -> int:
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
        elif max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
        else:
            return value


def input_float(prompt: str, default=None, min_value=None, max_value=None) -> float:
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数值。")
            continue
        if math.isnan(value) or math.isinf(value):
            print_error("请输入有限的数值。")
        elif min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
        elif max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
        else:
            return value


def input_choice(prompt: str, options: list) -> int:
    """展示编号选项，返回所选选项的 0 基索引。"""
    print_options(options)
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print_error(f"请输入 1 到 {len(options)} 之间的编号。")


def input_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {hint}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y(是) 或 n(否)。")


def parse_selection(raw: str, options: list) -> list:
    """解析以逗号分隔的编号或名称，返回去重且保持顺序的选项列表。"""
    text = raw.strip().replace("，", ",")
    tokens = [token.strip() for token in text.split(",") if token.strip()]
    if not tokens:
        raise ValueError("请至少选择一项。")
    selected = []
    for token in tokens:
        if token in options:
            item = token
        elif token.isdigit() and 1 <= int(token) <= len(options):
            item = options[int(token) - 1]
        else:
            raise ValueError(f"'{token}' 不是有效的编号或名称，请重新输入。")
        if item not in selected:
            selected.append(item)
    return selected


def input_multi_choice(prompt: str, options: list, max_select=None) -> list:
    print_options(options)
    while True:
        raw = input(prompt)
        try:
            selected = parse_selection(raw, options)
        except ValueError as exc:
            print_error(str(exc))
            continue
        if max_select is not None and len(selected) > max_select:
            print_error(f"最多只能选择 {max_select} 项。")
            continue
        return selected


def input_single_choice(prompt: str, options: list) -> str:
    return input_multi_choice(prompt, options, max_select=1)[0]
