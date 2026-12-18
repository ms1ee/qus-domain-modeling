"""Console input/output helpers with Chinese validation messages."""

from __future__ import annotations

from typing import List, Optional, Sequence

import pandas as pd

TRUE_WORDS = ("y", "yes", "是", "s")
FALSE_WORDS = ("n", "no", "否")


class JumpRequest(Exception):
    """Raised when the user asks to jump directly to another main feature."""

    def __init__(self, target: int) -> None:
        super().__init__(f"跳转到功能 {target}")
        self.target = target


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_info(message: str = "") -> None:
    print(message)


def print_table(df: Optional[pd.DataFrame], max_rows: int = 50) -> None:
    """Print a DataFrame without index, truncating to max_rows."""
    if df is None:
        return
    if df.empty:
        print_info("(无数据)")
        return
    if len(df) > max_rows:
        print_info(df.head(max_rows).to_string(index=False))
        print_info(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
    else:
        print_info(df.to_string(index=False))


def ask(prompt: str, default: Optional[str] = None) -> str:
    """Read a raw line from the user. Empty input returns the default if given."""
    hint = f" (默认: {default})" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{hint}: ").strip()
    except EOFError as exc:
        raise SystemExit("\n输入已结束，程序退出。") from exc
    if raw == "" and default is not None:
        return str(default)
    return raw


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    default_text = None if default is None else str(default)
    while True:
        raw = ask(prompt, default_text)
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


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    default_text = None if default is None else str(default)
    while True:
        raw = ask(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if value != value:  # NaN check
            print_error("输入值不能为 NaN。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    default_text = "y" if default else "n"
    while True:
        raw = ask(f"{prompt} (y/n)", default_text).lower()
        if raw in TRUE_WORDS:
            return True
        if raw in FALSE_WORDS:
            return False
        print_error("请输入 y（是）或 n（否）。")


def ask_choice(prompt: str, options: Sequence[str], default: Optional[int] = None) -> int:
    """Show a numbered list and return the 0-based index of the chosen option.

    default is 1-based.
    """
    if not options:
        raise ValueError("没有可选的选项。")
    for i, option in enumerate(options, 1):
        print_info(f"  {i}. {option}")
    default_text = None if default is None else str(default)
    while True:
        raw = ask(prompt, default_text)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print_error(f"请输入 1 至 {len(options)} 之间的编号。")


def ask_columns(prompt: str, candidates: Sequence, max_count: Optional[int] = None) -> List:
    """Ask the user to select one or more columns by number or name (comma separated)."""
    cands = list(candidates)
    if not cands:
        raise ValueError("没有可选择的字段。")
    by_name = {str(c): c for c in cands}
    print_info("可选字段：")
    for i, c in enumerate(cands, 1):
        print_info(f"  {i}. {c}")
    while True:
        raw = ask(prompt)
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        if not parts:
            print_error("请至少选择一个字段。")
            continue
        chosen: List = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(cands):
                name = cands[int(part) - 1]
            elif part in by_name:
                name = by_name[part]
            else:
                print_error(f"字段 '{part}' 不存在或不可选，请重新输入。")
                valid = False
                break
            if name not in chosen:
                chosen.append(name)
        if not valid:
            continue
        if max_count is not None and len(chosen) > max_count:
            print_error(f"最多只能选择 {max_count} 个字段。")
            continue
        return chosen
