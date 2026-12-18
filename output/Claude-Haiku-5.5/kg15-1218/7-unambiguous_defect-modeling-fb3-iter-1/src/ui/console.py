"""Console input/output helpers with Chinese error prompts."""
from datetime import datetime


class InputClosed(Exception):
    """Raised when standard input has been closed."""


def read_line(prompt=""):
    try:
        return input(prompt)
    except EOFError:
        raise InputClosed() from None


def read_choice(prompt, options):
    """Repeat the prompt until the user enters one of the allowed options."""
    while True:
        value = read_line(prompt).strip()
        if value in options:
            return value
        shown = value if value else "空输入"
        print(f"输入错误：「{shown}」不是有效选项，请输入 {' / '.join(options)} 之一。")


def confirm(prompt):
    value = read_line(prompt).strip().lower()
    return value in ("y", "yes", "是")


def format_timestamp(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")


def print_table(headers, rows):
    texts = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in texts:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = " | ".join(str(header).ljust(widths[i]) for i, header in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in texts:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
