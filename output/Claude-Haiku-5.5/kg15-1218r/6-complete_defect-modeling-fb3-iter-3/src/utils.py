"""Input helpers with validation and Chinese error prompts."""
from typing import List, Sequence

RESERVED_COMMANDS = {"m": "main", "q": "exit", "h": "history", "r": "results"}
FUNCTION_COMMANDS = {
    "g1": "func1",
    "g2": "func2",
    "g3": "func3",
    "g4": "func4",
    "g5": "func5",
}


class NavigateTo(Exception):
    """Raised when the user types a global navigation command."""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def read_input(prompt: str = "", allow_nav: bool = True) -> str:
    """Read a line from the user; global commands raise NavigateTo."""
    raw = input(prompt).strip()
    if allow_nav:
        lowered = raw.lower()
        if lowered in RESERVED_COMMANDS:
            raise NavigateTo(RESERVED_COMMANDS[lowered])
        if lowered in FUNCTION_COMMANDS:
            raise NavigateTo(FUNCTION_COMMANDS[lowered])
    return raw


def print_error(message: str) -> None:
    print(f"【输入错误】{message}")


def ask_text(prompt: str, allow_empty: bool = False, allow_nav: bool = True) -> str:
    while True:
        raw = read_input(prompt, allow_nav=allow_nav)
        if raw or allow_empty:
            return raw
        print_error("输入不能为空，请重新输入。")


def ask_int(prompt: str, default: int = None, min_value: int = None, max_value: int = None) -> int:
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}：")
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


def ask_yes_no(prompt: str, default: bool = None) -> bool:
    hint = " [y/n]"
    if default is not None:
        hint += "（默认 " + ("y" if default else "n") + "）"
    while True:
        raw = read_input(f"{prompt}{hint}：").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y（是）或 n（否）。")


def ask_choice(prompt: str, options: Sequence[str]) -> int:
    """Show numbered options and return the zero-based index of the choice."""
    if not options:
        raise ValueError("没有可供选择的选项。")
    for idx, option in enumerate(options, 1):
        print(f"  {idx}. {option}")
    while True:
        raw = read_input(f"{prompt}（输入编号 1-{len(options)}）：")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print_error(f"请输入 1 到 {len(options)} 之间的有效编号。")


def ask_column(prompt: str, columns: Sequence) -> object:
    """Let the user choose one column name from the list."""
    idx = ask_choice(prompt, [str(c) for c in columns])
    return columns[idx]


def _parse_indices(raw: str, count: int) -> List[int]:
    result: List[int] = []
    for token in raw.split(","):
        if not token:
            continue
        if "-" in token:
            start, end = token.split("-", 1)
            if not (start.isdigit() and end.isdigit()):
                raise ValueError("范围格式不正确，应形如 1-3。")
            low, high = int(start), int(end)
            if low > high:
                raise ValueError("范围起始编号不能大于结束编号。")
            numbers = list(range(low, high + 1))
        elif token.isdigit():
            numbers = [int(token)]
        else:
            raise ValueError("编号只能是数字或数字范围。")
        for number in numbers:
            if not 1 <= number <= count:
                raise ValueError(f"编号 {number} 超出范围（1-{count}）。")
            if number - 1 not in result:
                result.append(number - 1)
    if not result:
        raise ValueError("请至少选择一个编号。")
    return result


def ask_multi_choice(prompt: str, options: Sequence[str]) -> List[int]:
    """Show numbered options; user enters e.g. '1,3' or '1-3'. Returns zero-based indices."""
    if not options:
        raise ValueError("没有可供选择的选项。")
    for idx, option in enumerate(options, 1):
        print(f"  {idx}. {option}")
    while True:
        raw = read_input(f"{prompt}（如 1,3 或 1-2）：")
        raw = raw.replace("，", ",").replace(" ", "")
        if not raw:
            print_error("请输入至少一个编号。")
            continue
        try:
            return _parse_indices(raw, len(options))
        except ValueError as exc:
            print_error(str(exc))
