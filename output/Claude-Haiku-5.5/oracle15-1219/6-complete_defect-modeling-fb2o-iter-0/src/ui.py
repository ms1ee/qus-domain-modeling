"""Console input helpers with validation and Chinese error prompts."""
import os
import re


class ReturnToMain(Exception):
    """Raised when the user types 'm' to return to the main menu."""


class JumpTo(Exception):
    """Raised when the user types 'jN' to jump directly to functional section N."""

    def __init__(self, target: int):
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    """Read one line of input, handling global navigation commands."""
    raw = input(prompt).strip()
    if raw.lower() == "m":
        raise ReturnToMain()
    match = re.fullmatch(r"[jJ](\d+)", raw)
    if match:
        raise JumpTo(int(match.group(1)))
    return raw


def ask_int(prompt: str, min_value=None, max_value=None, default=None) -> int:
    """Ask for an integer within an optional range."""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：输入值不能大于 {max_value}。")
            continue
        return value


def ask_choice(prompt: str, options: dict) -> str:
    """Print options (key -> label) and return the selected key."""
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(prompt)
        if raw in options:
            return raw
        print("输入错误：请输入列表中给出的选项编号。")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    """Ask a yes/no question."""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = ask(f"{prompt} [{hint}]: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_text(prompt: str, allow_empty: bool = False) -> str:
    """Ask for free text, optionally rejecting empty input."""
    while True:
        raw = ask(prompt)
        if raw or allow_empty:
            return raw
        print("输入错误：内容不能为空。")


def ask_path(prompt: str, must_exist: bool = True) -> str:
    """Ask for a file path and validate its existence."""
    while True:
        raw = ask(prompt).strip().strip('"').strip("'")
        if not raw:
            print("输入错误：路径不能为空。")
            continue
        if must_exist and not os.path.isfile(raw):
            print("输入错误：文件不存在，请重新输入。")
            continue
        return raw


def pick_indices(prompt: str, count: int) -> list:
    """Ask for 1-based comma-separated indices or 'all'; returns 0-based indices."""
    while True:
        raw = ask(prompt).lower()
        if raw in ("all", "全部"):
            return list(range(count))
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        try:
            values = [int(p) for p in parts]
        except ValueError:
            print("输入错误：请输入编号，多个编号用逗号分隔。")
            continue
        if not values:
            print("输入错误：请至少选择一个编号。")
            continue
        if any(v < 1 or v > count for v in values):
            print(f"输入错误：编号必须在 1 到 {count} 之间。")
            continue
        unique = []
        for v in values:
            if v - 1 not in unique:
                unique.append(v - 1)
        return unique


def print_title(text: str) -> None:
    print(f"\n========== {text} ==========")
