"""Console helpers shared by all menus: prompts, validation loops, tables, and menu runner."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "!"
MAX_INPUT_LENGTH = 200
MENU_WIDTH = 64


class SessionEnded(Exception):
    """Raised when standard input is closed or the user interrupts the program."""


def read_input(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionEnded()


def _read_secret(prompt):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionEnded()


def print_header(title):
    print()
    print("=" * MENU_WIDTH)
    print(title)
    print("=" * MENU_WIDTH)


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def pause():
    read_input("Press Enter to continue...")


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def ask(label, validator=None, required=True):
    """Prompt until valid input is entered.

    Returns None if the user cancels with '!', '' for a blank optional field,
    otherwise the stripped input string.
    """
    while True:
        raw = read_input(f"{label} (enter {CANCEL_TOKEN} to cancel): ")
        if raw == CANCEL_TOKEN:
            return None
        if len(raw) > MAX_INPUT_LENGTH:
            print_error("Input is too long.")
            continue
        if raw == "":
            if required:
                print_error(f"{label} cannot be empty.")
                continue
            return ""
        if validator is not None:
            ok, msg = validator(raw)
            if not ok:
                print_error(msg)
                continue
        return raw


def ask_password(label, validator=None, allow_blank=False):
    """Prompt for a hidden password. Returns None on cancel, '' for a blank allowed value."""
    while True:
        raw = _read_secret(f"{label} (enter {CANCEL_TOKEN} to cancel): ")
        if raw == CANCEL_TOKEN:
            return None
        if raw == "" and allow_blank:
            return ""
        if len(raw) > MAX_INPUT_LENGTH:
            print_error("Input is too long.")
            continue
        if validator is not None:
            ok, msg = validator(raw)
            if not ok:
                print_error(msg)
                continue
        elif raw == "":
            print_error("Password cannot be empty.")
            continue
        return raw


def print_table(rows, columns):
    """Print rows as a fixed-width table. columns: list of (key, heading, width)."""
    if not rows:
        print("(no records)")
        return
    header = " | ".join(heading.ljust(width) for _, heading, width in columns)
    print(header)
    print("-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "-" if value is None or value == "" else str(value)
            if len(text) > width:
                text = text[:max(width - 3, 1)] + "..."
            cells.append(text.ljust(width))
        print(" | ".join(cells))
    print(f"({len(rows)} record(s))")


def show_shortcut_help():
    print()
    print("Shortcut keys and navigation:")
    print("  - Type the number or the letter in brackets to choose an option.")
    print("  - '?' shows this help at any menu.")
    print("  - '0' returns to the previous menu.")
    print(f"  - Enter '{CANCEL_TOKEN}' at any input prompt to cancel the current operation.")
    pause()


def _run_action(action):
    try:
        action()
    except SessionEnded:
        raise
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("MENU_ACTION", f"{type(exc).__name__}: {exc}")
        print_error("An unexpected error occurred; the operation was cancelled. "
                    "Details were written to logs/system.log.")


def run_menu(title, items):
    """Show a menu until a back/exit item is chosen.

    items: list of (shortcut_key, label, action). An action of None means back/exit.
    """
    while True:
        print_header(title)
        for number, (key, label, _action) in enumerate(items, start=1):
            print(f"  {number}. {label}  [{key}]")
        print("  ?. Shortcut keys help")
        choice = read_input("Your choice: ").lower()
        if choice == "":
            continue
        if choice == "?":
            show_shortcut_help()
            continue
        if choice in ("0", "back"):
            return
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(items):
                selected = items[index - 1]
        else:
            selected = next((item for item in items if item[0] == choice), None)
        if selected is None:
            print_error("Invalid option. Enter a number or shortcut key, or ? for help.")
            continue
        action = selected[2]
        if action is None:
            return
        _run_action(action)
