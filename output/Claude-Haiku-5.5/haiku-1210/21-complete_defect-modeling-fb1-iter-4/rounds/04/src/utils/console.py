"""Terminal helpers: colored output, table formatting and user input."""

RESET = "\033[0m"

COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}


def colorize(text: str, color: str | None = None) -> str:
    """Wrap text in an ANSI color code. Unknown/None colors return text unchanged."""
    code = COLOR_CODES.get(color) if color else None
    if not code:
        return text
    return f"{code}{text}{RESET}"


def format_table(headers: list[str], rows: list[list[str]]) -> str:
    """Render a simple left-aligned text table."""
    widths = [len(str(h)) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))

    def render(cells):
        return "  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    lines = [render(headers), "  ".join("-" * w for w in widths)]
    lines.extend(render(row) for row in rows)
    return "\n".join(lines)


def ask(prompt_text: str) -> str:
    """Read a stripped line from standard input."""
    return input(prompt_text).strip()


def ask_yes_no(prompt_text: str) -> bool:
    """Ask a yes/no question until a valid answer is given."""
    while True:
        answer = ask(f"{prompt_text} (y/n): ").lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_int(prompt_text: str, minimum: int | None = None) -> int:
    """Ask for an integer until a valid value (>= minimum when given) is entered."""
    while True:
        text = ask(prompt_text)
        try:
            value = int(text)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"请输入不小于 {minimum} 的整数。")
            continue
        return value
