"""Console helpers: input prompts, ANSI colors and plain-text tables."""

RESET = "\033[0m"

COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "default": "",
}


def colorize(text: str, color: str) -> str:
    """Wrap text in an ANSI color code. Unknown or default colors return text unchanged."""
    code = COLOR_CODES.get(color, "")
    if not code:
        return text
    return f"{code}{text}{RESET}"


def ask(prompt: str) -> str:
    """Read a stripped line of user input."""
    return input(prompt).strip()


def ask_yes_no(prompt: str) -> bool:
    """Ask a yes/no question until a valid answer is given."""
    while True:
        answer = ask(f"{prompt} [y/n]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def format_table(headers: list, rows: list) -> str:
    """Render rows as a left-aligned plain-text table."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt(cells: list) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    lines = [fmt([str(h) for h in headers]), "  ".join("-" * w for w in widths)]
    lines.extend(fmt(row) for row in str_rows)
    return "\n".join(lines)
