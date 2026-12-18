"""Shared helpers for the command-line interface: input, menus, tables and confirmations."""
import getpass

from utils.logger import log_error
from utils.validators import validator

MENU_WIDTH = 66
BACK_KEYS = ("0", "b", "back")
HELP_KEYS = ("?", "help")
CANCEL_WORD = "/cancel"


class ExitRequested(Exception):
    """Raised when the user asks to leave the program or the input stream ends."""


class OperationCancelled(Exception):
    """Raised when the user types /cancel while entering data."""


def read_input(prompt):
    """Read a stripped line. Raises ExitRequested on end-of-input and OperationCancelled on /cancel."""
    try:
        text = input(prompt)
    except EOFError:
        raise ExitRequested()
    except KeyboardInterrupt:
        print()
        raise ExitRequested()
    text = text.strip()
    if text.lower() == CANCEL_WORD:
        raise OperationCancelled()
    return text


def read_password(prompt="Password: "):
    """Read a password without echoing it."""
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        raise ExitRequested()


def ask_valid(label, checker, optional=False):
    """Prompt until checker(value) passes. Optional fields may be left empty (returns '')."""
    while True:
        value = read_input(f"{label}: ")
        if optional and value == "":
            return ""
        ok, message = checker(value)
        if ok:
            return value
        print(f"  Error: {message} (type /cancel to abort)")


def ask_password(label="Password", confirm=True):
    """Prompt for a valid password, optionally asking for confirmation."""
    while True:
        first = read_password(f"{label}: ")
        if first == CANCEL_WORD:
            raise OperationCancelled()
        ok, message = validator.validate_password(first)
        if not ok:
            print(f"  Error: {message}")
            continue
        if confirm:
            second = read_password("Confirm password: ")
            if second != first:
                print("  Error: Passwords do not match. Please try again.")
                continue
        return first


def confirm(question):
    """Ask a yes/no question; only 'y' or 'yes' confirms."""
    answer = read_input(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def press_enter():
    read_input("  Press Enter to continue...")


def print_title(title):
    print()
    print("=" * MENU_WIDTH)
    print(title.center(MENU_WIDTH))
    print("=" * MENU_WIDTH)


def print_section(title):
    print(f"\n  -- {title} --")


def print_details(pairs):
    for label, value in pairs:
        print(f"  {label:<16}: {'' if value is None else value}")


def _fmt(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, label) tuples."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, label in columns:
        width = len(label)
        for row in rows:
            width = max(width, len(_fmt(row.get(key))))
        widths.append(min(width, 40))
    header = " | ".join(label.ljust(width) for (_, label), width in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        line = " | ".join(
            _fmt(row.get(key))[:width].ljust(width) for (key, _), width in zip(columns, widths)
        )
        print("  " + line)


def show_help():
    """Lazily import and show the help center (avoids circular imports)."""
    from cli.help_menu import show_help as _show_help
    _show_help()


def run_menu(title, items, back_label="Back", help_enabled=True):
    """Display a numbered menu with shortcut letters and dispatch choices until back is chosen.

    items: list of (shortcut, label, callback). Typing a number, a shortcut letter,
    '0' or 'b' (back), or '?' (help) are all accepted.
    """
    while True:
        print_title(title)
        for number, (shortcut, label, _) in enumerate(items, start=1):
            suffix = f"  [{shortcut}]" if shortcut else ""
            print(f"  {number}. {label}{suffix}")
        print(f"  0. {back_label}  [b]")
        if help_enabled:
            print("  Type '?' for help, '/cancel' to abort an action.")
        try:
            choice = read_input("Select an option: ").lower()
        except OperationCancelled:
            continue
        if choice in BACK_KEYS:
            return
        if help_enabled and choice in HELP_KEYS:
            show_help()
            continue
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(items):
                selected = items[index - 1]
        else:
            for item in items:
                if item[0] and item[0] == choice:
                    selected = item
                    break
        if selected is None:
            print("  Invalid option. Please try again.")
            continue
        try:
            selected[2]()
        except ExitRequested:
            raise
        except OperationCancelled:
            print("  Action cancelled.")
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{title}: {exc}")
            print("  An unexpected error occurred. The action was not completed; details were logged.")
