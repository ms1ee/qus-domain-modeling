"""Console input and output helpers shared by all menus."""

import getpass

CANCEL_WORD = "cancel"
MAX_CELL_WIDTH = 30
BANNER_WIDTH = 60


class SessionExit(Exception):
    """Raised when the input stream ends or the user interrupts the program."""


def read_line(prompt=""):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionExit()


def ask(prompt, validate=None, optional=False):
    """Prompt until a valid value is entered. Returns the string, or None if cancelled."""
    while True:
        value = read_line(f"{prompt}: ").strip()
        if value.lower() == CANCEL_WORD:
            return None
        if not value and optional:
            return ""
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"  Invalid input: {message} (type 'cancel' to abort)")
                continue
        return value


def ask_password(prompt, validate=None, optional=False):
    """Prompt for a hidden password. Returns the password, or None if cancelled."""
    while True:
        try:
            value = getpass.getpass(f"{prompt}: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise SessionExit()
        if value.strip().lower() == CANCEL_WORD:
            return None
        if not value and optional:
            return ""
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"  Invalid input: {message} (type 'cancel' to abort)")
                continue
        return value


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = read_line(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    read_line("Press Enter to continue...")


def print_banner(title):
    line = "=" * BANNER_WIDTH
    print(f"\n{line}\n{title.center(BANNER_WIDTH)}\n{line}")


def _cell(value):
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _clip(text, width):
    if len(text) <= width:
        return text
    return text[: max(0, width - 3)] + "..."


def print_table(headers, rows):
    """Print rows as a simple aligned table."""
    if not rows:
        print("  (no records)")
        return
    texts = [[_cell(value) for value in row] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        longest = max(len(row[index]) for row in texts)
        widths.append(min(max(len(str(header)), longest), MAX_CELL_WIDTH))

    def fmt(cells):
        return "  " + " | ".join(
            _clip(cell, widths[i]).ljust(widths[i]) for i, cell in enumerate(cells)
        )

    print(fmt([str(h) for h in headers]))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in texts:
        print(fmt(row))
