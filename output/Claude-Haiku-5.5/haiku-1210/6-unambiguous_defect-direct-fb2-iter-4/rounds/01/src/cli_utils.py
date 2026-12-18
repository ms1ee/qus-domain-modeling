"""Input validation helpers, menu runner and global navigation commands."""
import math
import os
import re

from analysis import is_numeric_column


class NavigateRequest(Exception):
    """Raised when the user asks to leave the current menu.

    target: "main", "quit" or an int section number (1-6).
    """

    def __init__(self, target):
        super().__init__(str(target))
        self.target = target


HELP_TEXT = "提示：0=返回上级  m=主菜单  h=历史记录  q=退出  @数字=直接切换功能(1-6)"


def read_input(prompt):
    """Read a raw line and process global navigation commands."""
    while True:
        raw = input(prompt).strip()
        low = raw.lower()
        if low == "q":
            raise NavigateRequest("quit")
        if low == "m":
            raise NavigateRequest("main")
        if low == "h":
            raise NavigateRequest(6)
        if raw.startswith("@"):
            body = raw[1:].strip()
            if body.isdigit() and 1 <= int(body) <= 6:
                raise NavigateRequest(int(body))
            print("无效的功能编号，请输入 @1 至 @6。")
            continue
        return raw


def _range_hint(minimum, maximum):
    if minimum is not None and maximum is not None:
        return f"{minimum} 至 {maximum}"
    if minimum is not None:
        return f"不小于 {minimum}"
    return f"不大于 {maximum}"


def ask_text(prompt, default=None, allow_empty=False):
    hint = f"（默认：{default}）" if default not in (None, "") else ""
    while True:
        raw = read_input(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return str(default)
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt, default=None, minimum=None, maximum=None):
    hint = f"（默认：{default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return int(default)
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            print(f"输入超出范围，请输入 {_range_hint(minimum, maximum)} 之间的整数。")
            continue
        return value


def ask_float(prompt, default=None, minimum=None, maximum=None):
    hint = f"（默认：{default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效，请输入有限的数字。")
            continue
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            print(f"输入超出范围，请输入 {_range_hint(minimum, maximum)} 之间的数字。")
            continue
        return value


def ask_choice(title, options, default=None):
    print(title)
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    hint = f"（默认：{default}）" if default is not None else ""
    while True:
        raw = read_input(f"请输入编号{hint}: ")
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        print("选择无效，请输入列表中的编号。")


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_path(prompt, must_exist=True):
    while True:
        raw = ask_text(prompt).strip().strip('"').strip("'")
        path = os.path.expanduser(raw)
        if must_exist and not os.path.exists(path):
            print("路径不存在，请重新输入。")
            continue
        return path


def ask_columns(df, prompt, numeric=False, single=False, allow_empty=False):
    """Ask the user to pick columns by number or name. Returns a list of column names."""
    cols = list(df.columns)
    name_map = {str(c): c for c in cols}
    print("可选字段：")
    for i, c in enumerate(cols, 1):
        print(f"  {i}. {c}")
    hint = "（单选，输入编号或字段名）" if single else "（多选，用逗号分隔编号或字段名）"
    while True:
        raw = read_input(f"{prompt}{hint}: ")
        if raw == "":
            if allow_empty:
                return []
            print("请至少选择一个字段。")
            continue
        tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
        selected = []
        error = None
        for tok in tokens:
            if tok in name_map:
                col = name_map[tok]
            elif tok.isdigit() and 1 <= int(tok) <= len(cols):
                col = cols[int(tok) - 1]
            else:
                error = f"字段 '{tok}' 不存在，请重新输入。"
                break
            if col not in selected:
                selected.append(col)
        if error:
            print(error)
            continue
        if single and len(selected) != 1:
            print("此项只能选择一个字段，请重新输入。")
            continue
        if numeric:
            bad = [c for c in selected if not is_numeric_column(df[c])]
            if bad:
                print(f"以下字段不是数值型：{'、'.join(str(b) for b in bad)}，请重新选择。")
                continue
        return selected


def run_menu(title, items):
    """Show a numbered menu and run the chosen handler until the user returns with 0.

    items: list of (label, callable without arguments).
    """
    while True:
        print(f"\n==================== {title} ====================")
        for i, (label, _) in enumerate(items, 1):
            print(f"{i}. {label}")
        print("0. 返回上级")
        print(HELP_TEXT)
        choice = ask_int("请选择功能编号", minimum=0, maximum=len(items))
        if choice == 0:
            return
        handler = items[choice - 1][1]
        try:
            handler()
        except NavigateRequest:
            raise
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # noqa: BLE001 - show any operation error in Chinese
            print(f"操作失败：{exc}")
