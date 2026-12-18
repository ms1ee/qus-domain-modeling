"""Console helpers: validated prompts, aligned tables, confirmations and the menu loop."""
import getpass

from utils.logger import log_error
from utils.validators import validator

CANCEL_TOKEN = ":b"
BACK_KEYS = ("0", "b", "q", "back", "quit")
HELP_KEYS = ("?", "help")
MAX_CELL_WIDTH = 40


class CancelInput(Exception):
    """Raised when the user types the cancel token at a prompt."""


def read_input(prompt):
    value = input(prompt).strip()
    if value.lower() == CANCEL_TOKEN:
        raise CancelInput()
    return value


def read_validated(prompt, validate, allow_empty=False):
    """Prompt until the validator accepts the input (or the input is allowed to be empty)."""
    while True:
        value = read_input(prompt)
        if value == "" and allow_empty:
            return ""
        ok, error = validate(value)
        if ok:
            return value
        print(f"  ! {error} (type {CANCEL_TOKEN} to cancel)")


def read_password(prompt):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise
    except Exception:
        return input(prompt)


def read_password_validated(prompt):
    while True:
        value = read_password(prompt)
        ok, error = validator.validate_password(value)
        if ok:
            return value
        print(f"  ! {error}")


def confirm(message):
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def print_result(ok, message):
    print(f"  [OK] {message}" if ok else f"  [!] {message}")


def _format_cell(value):
    if value is None or value == "":
        return "-"
    text = str(value)
    return text if len(text) <= MAX_CELL_WIDTH else text[:MAX_CELL_WIDTH - 3] + "..."


def print_rows(rows, columns):
    if not rows:
        print("  (no records)")
        return
    widths = {c: len(c) for c in columns}
    for row in rows:
        for c in columns:
            widths[c] = max(widths[c], len(_format_cell(row.get(c))))
    header = "  " + "  ".join(c.ljust(widths[c]) for c in columns)
    print(header)
    print("  " + "-" * (len(header) - 2))
    for row in rows:
        print("  " + "  ".join(_format_cell(row.get(c)).ljust(widths[c]) for c in columns))


def run_action(handler):
    """Run a menu action, converting unexpected errors into friendly messages."""
    try:
        handler()
    except CancelInput:
        print("  Operation cancelled.")
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:
        log_error("menu action", repr(exc))
        print("  [!] An unexpected error occurred. The operation was not completed.")


def run_menu(title, items, exit_label="Back", on_help=None):
    """Display a menu until the user goes back.

    items: list of (number, shortcut, label, handler). Numbers and shortcut keys both select.
    """
    while True:
        print_header(title)
        for number, shortcut, label, _ in items:
            print(f"  {number}. {label}  [{shortcut}]")
        print(f"  0. {exit_label}  [b]")
        if on_help is not None:
            print("  ?. Help  [?]")
        choice = input("Select an option: ").strip().lower()
        if choice in BACK_KEYS:
            return
        if on_help is not None and choice in HELP_KEYS:
            on_help()
            continue
        for number, shortcut, _, handler in items:
            if choice in (number, shortcut):
                run_action(handler)
                break
        else:
            print("  ! Invalid option. Enter a number or a shortcut key shown in brackets.")
