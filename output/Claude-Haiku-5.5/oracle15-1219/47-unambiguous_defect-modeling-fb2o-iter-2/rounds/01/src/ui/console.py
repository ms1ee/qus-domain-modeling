"""Console input helpers: validated prompts, password input, confirmation, and tables."""
from getpass import getpass

BACK_TOKEN = "/back"


class Cancelled(Exception):
    """Raised when the user types /back at a prompt to abandon the operation."""


def _is_back(raw):
    return raw.strip().lower() == BACK_TOKEN


def ask(message, validator=None, allow_empty=False):
    """Prompt until a valid value is entered. Returns None for an empty optional field."""
    while True:
        raw = input(f"{message}: ").strip()
        if _is_back(raw):
            raise Cancelled()
        if not raw:
            if allow_empty:
                return None
            print("Error: this field cannot be empty.")
            continue
        if validator is not None:
            ok, error = validator(raw)
            if not ok:
                print(f"Error: {error}")
                continue
        return raw


def read_password(message):
    return getpass(f"{message}: ")


def ask_password(message, validator):
    """Prompt for a password until it passes the strength check."""
    while True:
        raw = read_password(message)
        if _is_back(raw):
            raise Cancelled()
        ok, error = validator(raw)
        if ok:
            return raw
        print(f"Error: {error}")


def confirm(message):
    """Ask for an explicit yes/no confirmation. Default is no."""
    return input(f"{message} [y/N]: ").strip().lower() in ("y", "yes")


def print_header(title):
    line = "=" * max(40, len(title) + 4)
    print(f"\n{line}\n  {title}\n{line}")


def print_table(headers, rows):
    if not rows:
        print("(no records)")
        return
    text_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    fmt = "  ".join("{:<" + str(width) + "}" for width in widths)
    print(fmt.format(*[str(h) for h in headers]))
    print("  ".join("-" * width for width in widths))
    for row in text_rows:
        print(fmt.format(*row))
