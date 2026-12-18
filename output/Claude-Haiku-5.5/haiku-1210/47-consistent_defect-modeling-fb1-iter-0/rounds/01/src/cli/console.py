"""Shared console helpers: validated prompts, menus with shortcut keys, and tables."""
import getpass

from utils.logger import log_error

CANCEL_WORD = "/cancel"
BACK_KEYS = ("0", "q")


class ExitRequested(Exception):
    """Raised when the user wants to leave the program."""


class Cancelled(Exception):
    """Raised when the user types /cancel inside a form."""


def read_line(message):
    try:
        raw = input(message)
    except EOFError:
        raise ExitRequested()
    value = raw.strip()
    if value.lower() == CANCEL_WORD:
        raise Cancelled()
    return value


def ask(label, validate=None, required=True):
    """Prompt until a valid value is entered. Returns None for skipped optional fields."""
    suffix = "" if required else " (Enter to skip)"
    while True:
        value = read_line(f"{label}{suffix}: ")
        if not value:
            if required:
                print("  This field is required.")
                continue
            return None
        if validate is not None:
            ok, msg = validate(value)
            if not ok:
                print(f"  Invalid input: {msg}")
                continue
        return value


def ask_password(label="Password", validate=None, allow_empty=False):
    while True:
        try:
            raw = getpass.getpass(f"{label}: ")
        except EOFError:
            raise ExitRequested()
        if raw.strip().lower() == CANCEL_WORD:
            raise Cancelled()
        if raw == "" and allow_empty:
            return None
        if validate is not None:
            ok, msg = validate(raw)
            if not ok:
                print(f"  Invalid input: {msg}")
                continue
        return raw


def confirm(message):
    """Ask a yes/no question; only 'y' or 'yes' confirm."""
    answer = read_line(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    data = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [max([len(str(header))] + [len(row[i]) for row in data]) for i, header in enumerate(headers)]
    print("  " + " | ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers)))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in data:
        print("  " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def show_shortcut_help():
    print("  Shortcut keys: the number or letter in brackets selects an option.")
    print("  0 or q: go back / exit this menu.   h: show this help.   /cancel: abort the current form.")


def run_action(func):
    """Run a menu action, keeping the program alive on unexpected errors."""
    try:
        func()
    except Cancelled:
        print("  Operation cancelled.")
    except ExitRequested:
        raise
    except Exception as exc:
        log_error("menu action", f"{type(exc).__name__}: {exc}")
        print("  An unexpected error occurred; the operation was not completed.")


def run_menu(title, options, back_label="Back"):
    """Display a menu until the user goes back.

    options: list of (shortcut_letter, label, handler) tuples. Numbers are assigned automatically.
    """
    while True:
        print(f"\n=== {title} ===")
        for number, (shortcut, label, _) in enumerate(options, start=1):
            print(f"  {number}. {label} [{shortcut}]")
        print(f"  0. {back_label} [0/q]")
        print("  Type h for shortcut help.")
        try:
            choice = read_line("Select: ").lower()
        except Cancelled:
            return
        if choice in BACK_KEYS:
            return
        if choice == "h":
            show_shortcut_help()
            continue
        handler = None
        for number, (shortcut, _label, func) in enumerate(options, start=1):
            if choice == str(number) or (choice and choice == shortcut):
                handler = func
                break
        if handler is None:
            print("  Invalid option, please try again.")
            continue
        run_action(handler)
