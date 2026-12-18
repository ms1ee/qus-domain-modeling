"""Console input/output helpers used by all menus."""
import getpass

CANCEL_TOKEN = "/cancel"


class InputClosedError(Exception):
    """Raised when standard input is closed or the user interrupts the program."""


def read_input(prompt=""):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt) as exc:
        raise InputClosedError() from exc


def read_password(prompt="Password: "):
    try:
        return getpass.getpass(prompt).strip()
    except (EOFError, KeyboardInterrupt) as exc:
        raise InputClosedError() from exc


def prompt_value(prompt, validate, allow_empty=False, secret=False):
    """Ask until the value passes validate(value) -> (ok, message).

    Returns the value, or None if the user typed /cancel.
    An empty string is returned as-is when allow_empty is True.
    """
    while True:
        value = read_password(prompt) if secret else read_input(prompt)
        if value == CANCEL_TOKEN:
            print_info("Operation cancelled.")
            return None
        if value == "" and allow_empty:
            return ""
        ok, message = validate(value)
        if ok:
            return value
        print_error(f"{message} (type {CANCEL_TOKEN} to abort)")


def confirm(message):
    """Ask for explicit confirmation of a critical action."""
    answer = read_input(f"{message} Type 'yes' to confirm, anything else to cancel: ")
    return answer.lower() in ("y", "yes")


def pause():
    read_input("Press Enter to continue...")


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def print_result(success, message):
    if success:
        print_success(message)
    else:
        print_error(message)


def print_table(headers, rows):
    """Print rows as a simple aligned text table."""
    if not rows:
        print_info("No records found.")
        return
    text_rows = [["" if value is None else str(value) for value in row] for row in rows]
    header_cells = [str(h) for h in headers]
    widths = [len(h) for h in header_cells]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], min(len(cell), 40))

    def fmt(cells):
        return " | ".join(cell[:40].ljust(widths[i]) for i, cell in enumerate(cells))

    print(fmt(header_cells))
    print("-+-".join("-" * w for w in widths))
    for row in text_rows:
        print(fmt(row))
