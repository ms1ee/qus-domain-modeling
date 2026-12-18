"""Validated command-line input helpers. All prompts and error messages are in Chinese."""

from typing import List, Optional


class BackToMain(Exception):
    """Raised when the user types 'm' to return to the main menu."""


class SwitchMenu(Exception):
    """Raised when the user types '@<n>' to jump directly to another main-menu function."""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


class ExitProgram(Exception):
    """Raised when the input stream is closed and the program must terminate."""


def ask(prompt: str) -> str:
    """Read one line of input, handling global navigation commands."""
    try:
        text = input(prompt).strip()
    except EOFError as exc:
        raise ExitProgram() from exc
    if text.lower() == "m":
        raise BackToMain()
    if text.startswith("@"):
        target = text[1:].strip()
        if target:
            raise SwitchMenu(target)
    return text


def ask_int(prompt: str, min_value: Optional[int] = None,
            max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    """Ask for an integer within an optional range."""
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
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


def ask_choice(title: str, options: List[str], prompt: str = "请输入编号: ") -> int:
    """Display numbered options and return the chosen 0-based index."""
    print(title)
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    while True:
        text = ask(prompt)
        if text.isdigit() and 1 <= int(text) <= len(options):
            return int(text) - 1
        print(f"输入错误：请输入 1 到 {len(options)} 之间的编号。")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    """Ask a yes/no question."""
    while True:
        text = ask(f"{prompt} (y/n): ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_text(prompt: str, default: str = "", allow_empty: bool = True) -> str:
    """Ask for free text. Empty input returns the default when allowed."""
    while True:
        text = ask(prompt)
        if text == "":
            if default != "" or allow_empty:
                return default
            print("输入错误：内容不能为空。")
            continue
        return text


def parse_index_selection(text: str, count: int) -> List[int]:
    """Parse selections such as '1,3', '2-4', or 'all' into 0-based indices.

    Raises ValueError with a Chinese message when the input is invalid.
    """
    text = text.strip().lower()
    if text in ("all", "全部", "*"):
        return list(range(count))
    result: List[int] = []
    parts = [part.strip() for part in text.split(",") if part.strip()]
    if not parts:
        raise ValueError("请至少选择一项。")
    for part in parts:
        if "-" in part:
            start_text, end_text = [item.strip() for item in part.split("-", 1)]
            if not (start_text.isdigit() and end_text.isdigit()):
                raise ValueError("范围格式错误，应形如 1-3。")
            start, end = int(start_text), int(end_text)
            if start > end:
                raise ValueError("范围起始编号不能大于结束编号。")
            numbers = list(range(start, end + 1))
        elif part.isdigit():
            numbers = [int(part)]
        else:
            raise ValueError(f"无效的编号：'{part}'。")
        for number in numbers:
            if not 1 <= number <= count:
                raise ValueError(f"编号 {number} 超出范围（1-{count}）。")
            if number - 1 not in result:
                result.append(number - 1)
    return result


def ask_index_selection(count: int, prompt: str) -> List[int]:
    """Ask for one or more item numbers and return 0-based indices."""
    while True:
        text = ask(prompt)
        try:
            return parse_index_selection(text, count)
        except ValueError as exc:
            print(f"输入错误：{exc}")
