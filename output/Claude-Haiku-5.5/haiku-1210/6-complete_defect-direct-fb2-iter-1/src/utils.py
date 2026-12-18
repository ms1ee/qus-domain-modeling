"""Console input helpers with validation and Chinese error messages."""
import re
from typing import Any, List, Sequence

NAV_HINT = "提示: 输入 m 返回主菜单，输入 @编号 直接跳转到其他功能(如 @4)。"


class BackToMain(Exception):
    """Raised when the user requests to return to the main menu."""


class JumpTo(Exception):
    """Raised when the user requests a direct jump to a main-menu section."""

    def __init__(self, target: int) -> None:
        super().__init__(target)
        self.target = target


def print_title(title: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{title}\n{line}")


def print_info(message: str) -> None:
    print(message)


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def ask_value(prompt: str) -> str:
    """Read a plain value from the user (no navigation commands)."""
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n输入已结束，程序退出。")


def ask_menu(prompt: str) -> str:
    """Read a menu input, supporting 'm' (main menu) and '@n' (direct jump)."""
    while True:
        text = ask_value(prompt)
        if text.lower() == "m":
            raise BackToMain()
        if text.startswith("@"):
            rest = text[1:].strip()
            if rest.isdigit():
                raise JumpTo(int(rest))
            print_error("跳转指令格式错误，请输入 @数字，例如 @3。")
            continue
        return text


def read_menu_choice(valid: Sequence[int], prompt: str = "请输入编号: ") -> int:
    """Read an integer menu choice that must be one of the valid values."""
    valid_set = set(int(v) for v in valid)
    while True:
        text = ask_menu(prompt)
        if text.isdigit() and int(text) in valid_set:
            return int(text)
        print_error(f"无效输入，请输入 {min(valid_set)} 到 {max(valid_set)} 之间的编号。")


def ask_int(prompt: str, min_value: int = None, max_value: int = None, default: int = None) -> int:
    """Read an integer with optional bounds and default value."""
    while True:
        text = ask_value(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print_error("请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str) -> bool:
    """Read a yes/no answer."""
    while True:
        text = ask_value(prompt).lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y(是) 或 n(否)。")


def choose_items(items: Sequence[Any], prompt: str, multiple: bool = False,
                 allow_all: bool = False, allow_empty: bool = False) -> List[str]:
    """Let the user choose items by index or name.

    Accepts comma-separated entries when multiple is True. 'all' (or '全部')
    selects every item when allow_all is True.
    """
    options = [str(item) for item in items]
    if not options and not allow_empty:
        raise ValueError("没有可供选择的字段或工作表。")
    print_info("可选项:")
    for idx, item in enumerate(options, 1):
        print_info(f"  {idx}. {item}")
    print_info("输入说明: 可输入编号或名称" + ("，多个用逗号分隔" if multiple else "")
               + ("，输入 all 表示全部" if allow_all else "")
               + ("，直接回车表示不选择" if allow_empty else "") + "。")
    while True:
        raw = ask_menu(prompt)
        if raw == "":
            if allow_empty:
                return []
            print_error("输入不能为空，请重新输入。")
            continue
        if allow_all and multiple and raw.lower() in ("all", "全部", "*"):
            return list(options)
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            print_error("输入不能为空，请重新输入。")
            continue
        if not multiple and len(tokens) > 1:
            print_error("只能选择一项，请重新输入。")
            continue
        selected: List[str] = []
        error = None
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(options):
                item = options[int(token) - 1]
            elif token in options:
                item = token
            else:
                error = f"无效的选择: {token}"
                break
            if item not in selected:
                selected.append(item)
        if error:
            print_error(error + "，请重新输入。")
            continue
        return selected


def choose_item(items: Sequence[Any], prompt: str) -> str:
    """Choose exactly one item."""
    return choose_items(items, prompt, multiple=False)[0]
