"""Console input/output helpers shared by the menus."""
import getpass

CANCEL_WORD = "/cancel"
LINE = "-" * 64


class CancelOperation(Exception):
    """Raised when the user types /cancel at a prompt."""


class InputAborted(Exception):
    """Raised when standard input is closed or interrupted."""


def prompt(text=""):
    try:
        raw = input(text)
    except (EOFError, KeyboardInterrupt):
        raise InputAborted()
    value = raw.strip()
    if value.lower() == CANCEL_WORD:
        raise CancelOperation()
    return value


def prompt_valid(label, validate, optional=False):
    """Prompt until validate(value) passes. Returns '' when an optional field is skipped."""
    hint = " (optional, press Enter to skip)" if optional else ""
    while True:
        value = prompt(f"{label}{hint}: ")
        if optional and value == "":
            return ""
        ok, message = validate(value)
        if ok:
            return value
        print(f"  [X] {message}")


def prompt_password(label="Password"):
    try:
        value = getpass.getpass(f"{label}: ")
    except (EOFError, KeyboardInterrupt):
        raise InputAborted()
    if value.strip().lower() == CANCEL_WORD:
        raise CancelOperation()
    return value


def confirm(message):
    answer = prompt(f"{message} [yes/no]: ").lower()
    return answer in ("y", "yes")


def pause():
    try:
        input("\nPress Enter to continue...")
    except (EOFError, KeyboardInterrupt):
        raise InputAborted()


def print_header(title):
    print("\n" + LINE)
    print(f" {title}")
    print(LINE)


def print_result(success, message):
    tag = "[OK]" if success else "[X]"
    print(f"\n  {tag} {message}\n")


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    str_rows = [[("" if cell is None else str(cell))[:40] for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in str_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    fmt = "  " + "  ".join(f"{{:<{width}}}" for width in widths)
    print(fmt.format(*headers))
    print("  " + "  ".join("-" * width for width in widths))
    for row in str_rows:
        print(fmt.format(*row))
