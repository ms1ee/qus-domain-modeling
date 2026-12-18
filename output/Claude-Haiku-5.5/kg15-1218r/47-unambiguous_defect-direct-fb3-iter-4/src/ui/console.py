"""Console helpers: printing tables, reading validated input and running menus."""

import getpass

from utils.logger import log_error

SEPARATOR = "=" * 70
CANCEL_WORDS = ("b", "back", "cancel")


def print_header(title):
    print(f"\n{SEPARATOR}\n  {title}\n{SEPARATOR}")


def _fmt(value):
    text = "" if value is None else str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def print_rows(rows, columns, empty_message="No records found."):
    """Print a list of dict rows as a simple aligned table."""
    if not rows:
        print(empty_message)
        return
    widths = {}
    for col in columns:
        values = [_fmt(row.get(col)) for row in rows]
        widths[col] = max([len(col)] + [len(value) for value in values])
    header = " | ".join(col.ljust(widths[col]) for col in columns)
    print(header)
    print("-" * len(header))
    for row in rows:
        print(" | ".join(_fmt(row.get(col)).ljust(widths[col]) for col in columns))
    print(f"({len(rows)} record(s))")


def ask(prompt):
    return input(prompt).strip()


def ask_valid(prompt, check):
    """Prompt until check(value) passes. Returns the stripped value, or None if cancelled."""
    while True:
        value = input(f"{prompt} (or 'b' to cancel): ").strip()
        if value.lower() in CANCEL_WORDS:
            return None
        ok, message = check(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def ask_update(label, check, clearable=True):
    """Optional update prompt: blank keeps the value, '-' clears it (if clearable).

    Returns None to keep, "" to clear, or the new validated value.
    """
    while True:
        hint = "blank = keep, '-' = clear" if clearable else "blank = keep"
        value = input(f"{label} ({hint}): ").strip()
        if value == "":
            return None
        if value == "-" and clearable:
            return ""
        ok, message = check(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def ask_password(prompt):
    return getpass.getpass(prompt)


def confirm(message):
    answer = input(f"{message} Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer == "yes"


def pause():
    input("\nPress Enter to continue...")


def run_menu(title, options, exit_label="Back"):
    """Display a menu and dispatch choices.

    options: list of (number, shortcut, label, handler). A handler returning True
    closes this menu. '0' or 'q' closes it as well.
    """
    while True:
        print_header(title)
        for number, shortcut, label, _ in options:
            print(f"  [{number}] {label:<38} (shortcut: {shortcut})")
        print(f"  [0] {exit_label:<38} (shortcut: q)")
        choice = input("Select an option: ").strip().lower()
        if choice in ("0", "q"):
            return
        handler = None
        for number, shortcut, _, action in options:
            if choice in (number, shortcut):
                handler = action
                break
        if handler is None:
            print("Invalid option. Please choose a number or shortcut from the menu.")
            continue
        try:
            should_close = handler()
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu action", str(exc))
            print("An unexpected error occurred. The operation was cancelled; the system is still running.")
            continue
        if should_close:
            return
