"""Console helpers: prompts, tables, confirmations, menu loop and access guards."""

import functools
import getpass

from services.auth_service import auth_service
from utils.logger import log_error, log_operation

CANCEL_TOKEN = "/"
MAX_CELL_WIDTH = 40


class Cancelled(Exception):
    """Raised when the user cancels the current operation by typing '/'."""


class MenuItem:
    """One entry of a menu.

    key:      numeric choice (e.g. "1"); "0" is conventionally Back/Exit.
    shortcut: letter shortcut accepted in place of the key.
    submenu:  True for entries that open another menu (no pause afterwards).
    """

    def __init__(self, key, shortcut, label, action, submenu=False):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action
        self.submenu = submenu


def print_header(title):
    print("\n" + "=" * 60)
    print(title.center(60))
    print("=" * 60)


def print_message(ok, message):
    print(("[OK] " if ok else "[ERROR] ") + message)


def pause():
    input("\nPress Enter to continue...")


def confirm(message):
    """Ask a yes/no question. Returns True only for 'y' or 'yes'."""
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def ask(label, validator_func=None, optional=False, secret=False, default=None):
    """Prompt until a valid value is entered.

    Returns "" for skipped optional fields. Raises Cancelled when the user types '/'.
    """
    while True:
        prompt = f"{label}: "
        raw = getpass.getpass(prompt) if secret else input(prompt)
        if not secret and raw.strip() == CANCEL_TOKEN:
            raise Cancelled()
        value = raw if secret else raw.strip()
        if value == "":
            if default is not None:
                return default
            if optional:
                return ""
            print("  This field is required. (Type / and press Enter to cancel.)")
            continue
        if validator_func is not None:
            ok, error = validator_func(value)
            if not ok:
                print(f"  Invalid input: {error}")
                continue
        return value


def _format_cell(value):
    if value is None:
        return "-"
    return str(value)


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (row_key, header) pairs."""
    if not rows:
        print("(no records)")
        return
    headers = [header for _, header in columns]
    data = [[_format_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        longest = max([len(header)] + [len(line[index]) for line in data])
        widths.append(min(longest, MAX_CELL_WIDTH))

    def fit(text, width):
        if len(text) > width:
            return text[:width - 3] + "..."
        return text.ljust(width)

    print(" | ".join(fit(h, w) for h, w in zip(headers, widths)))
    print("-+-".join("-" * w for w in widths))
    for line in data:
        print(" | ".join(fit(cell, w) for cell, w in zip(line, widths)))
    print(f"({len(rows)} record(s))")


def require_login(admin=False):
    """Decorator enforcing login (and optionally administrator rights) before an action."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if not auth_service.is_logged_in():
                print_message(False, "You must log in first.")
                return None
            if admin and not auth_service.is_admin():
                log_operation("PERMISSION_DENIED", auth_service.current_student_id(),
                              f"attempted {func.__name__}")
                print_message(False, "Permission denied: this function is for administrators only.")
                return None
            return func(*args, **kwargs)
        return wrapper
    return decorator


def run_menu(title, items):
    """Show a menu and dispatch choices until a 'back' or 'exit' result is returned."""
    while True:
        print_header(title)
        for item in items:
            print(f"  [{item.key}] {item.label}  (shortcut: {item.shortcut})")
        print("  [?] Show shortcut keys")
        choice = input("Select an option: ").strip().lower()
        if not choice:
            continue
        if choice == "?":
            print("Shortcut keys: " + ", ".join(f"{i.key}/{i.shortcut} = {i.label}" for i in items))
            continue
        item = next((i for i in items if choice in (i.key, i.shortcut)), None)
        if item is None:
            print("Invalid option. Please try again.")
            continue
        result = None
        try:
            result = item.action()
        except Cancelled:
            print("Operation cancelled.")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{title} / {item.label}: {exc}")
            print("An unexpected error occurred. The operation was not completed.")
        if result in ("back", "exit"):
            return result
        if not item.submenu:
            pause()
