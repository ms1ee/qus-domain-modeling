"""Console helpers: prompts with validation, menus, tables and confirmations."""
import getpass

WIDTH = 64
MAX_COLUMN_WIDTH = 32
CANCEL_COMMAND = "/cancel"


class CancelInput(Exception):
    """Raised when the user types /cancel to abandon the current action."""


def print_banner(title):
    print()
    print("=" * WIDTH)
    print(title.center(WIDTH))
    print("=" * WIDTH)


def choose(title, options):
    """Show a menu of (key, shortcut, label) tuples and return the chosen key."""
    print_banner(title)
    for key, shortcut, label in options:
        print(f"  [{key}] {label:<38} (shortcut: {shortcut})")
    print("  Type ? for shortcut help.")
    while True:
        raw = input("Select: ").strip().lower()
        if raw == "?":
            print("  Enter the option number or its shortcut letter.")
            print("  While entering data, type /cancel to return to the previous menu.")
            continue
        for key, shortcut, _ in options:
            if raw in (key.lower(), shortcut.lower()):
                return key
        print("  Invalid option, please try again.")


def prompt(label, validator_func=None, required=True):
    """Ask for a line of text, validating it. Returns the stripped string ('' if optional and empty)."""
    while True:
        raw = input(f"{label}: ").strip()
        if raw.lower() == CANCEL_COMMAND:
            raise CancelInput()
        if not raw:
            if required:
                print("  ! This field is required. Type /cancel to abort.")
                continue
            return ""
        if validator_func is not None:
            ok, error = validator_func(raw)
            if not ok:
                print(f"  ! {error}")
                continue
        return raw


def prompt_secret(label, validator_func=None, required=True):
    """Ask for a password without echoing it. Returned unstripped."""
    while True:
        raw = getpass.getpass(f"{label}: ")
        if raw.strip().lower() == CANCEL_COMMAND:
            raise CancelInput()
        if raw == "":
            if required:
                print("  ! This field is required. Type /cancel to abort.")
                continue
            return ""
        if validator_func is not None:
            ok, error = validator_func(raw)
            if not ok:
                print(f"  ! {error}")
                continue
        return raw


def confirm(message):
    raw = input(f"{message} [y/N]: ").strip().lower()
    return raw in ("y", "yes")


def pause():
    input("Press Enter to continue...")


def _format(value):
    if value is None or value == "":
        return "-"
    text = str(value)
    if len(text) > MAX_COLUMN_WIDTH:
        text = text[:MAX_COLUMN_WIDTH - 3] + "..."
    return text


def print_records(records, columns, empty_text="No records found."):
    """Print a list of dict records as a table. columns is a list of (key, header) pairs."""
    if not records:
        print(f"  {empty_text}")
        return
    headers = [header for _, header in columns]
    rows = [[_format(record.get(key)) for key, _ in columns] for record in records]
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = " | ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
    print(f"  ({len(rows)} record(s))")
