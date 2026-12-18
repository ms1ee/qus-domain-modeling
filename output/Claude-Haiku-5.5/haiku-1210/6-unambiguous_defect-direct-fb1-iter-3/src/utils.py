"""Input validation and command-line menu helpers (Chinese prompts)."""
import re
from typing import List, Optional, Sequence, Tuple

GLOBAL_TARGETS = {"m": "main", "h": "history", "q": "quit"}
FUNCTION_KEYS = ("1", "2", "3", "4", "5")


class MenuSwitch(Exception):
    """Control-flow exception used to jump directly to another menu or function."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit("检测到输入结束，程序已退出。")


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_info(message: str) -> None:
    print(f"[提示] {message}")


def ask_text(prompt: str, default: Optional[str] = None) -> str:
    """Ask for non-empty text. If default is given, empty input returns default."""
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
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


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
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


def ask_index(prompt: str, options: Sequence[str]) -> int:
    """Show numbered options and return the selected 0-based index."""
    if not options:
        raise ValueError("没有可供选择的选项。")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    return ask_int(prompt, min_value=1, max_value=len(options)) - 1


def ask_multi_index(prompt: str, options: Sequence[str]) -> List[int]:
    """Show numbered options and return a list of selected 0-based indices."""
    if not options:
        raise ValueError("没有可供选择的选项。")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        raw = ask(f"{prompt}（多个编号用逗号分隔，输入 all 表示全部）：")
        if raw.lower() in ("all", "全部"):
            return list(range(len(options)))
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        try:
            numbers = [int(p) for p in parts]
        except ValueError:
            print_error("请输入有效的编号列表。")
            continue
        if not numbers:
            print_error("至少需要选择一个选项。")
            continue
        if any(n < 1 or n > len(options) for n in numbers):
            print_error(f"编号必须在 1 到 {len(options)} 之间。")
            continue
        result: List[int] = []
        for n in numbers:
            if n - 1 not in result:
                result.append(n - 1)
        return result


def read_menu_choice(title: str, options: List[Tuple[str, str]]) -> str:
    """Print a menu and return the chosen key. Handles global navigation commands."""
    print(f"\n==== {title} ====")
    for key, label in options:
        print(f"  {key}. {label}")
    print("  全局命令：m 主菜单 | h 历史记录 | q 退出 | @1~@5 直接切换功能")
    valid = {key for key, _ in options}
    while True:
        raw = ask("请选择操作：").lower()
        if raw in GLOBAL_TARGETS:
            raise MenuSwitch(GLOBAL_TARGETS[raw])
        if raw.startswith("@") and raw[1:] in FUNCTION_KEYS:
            raise MenuSwitch(raw[1:])
        if raw in valid:
            return raw
        print_error("无效的选项，请输入菜单中列出的编号或全局命令。")
