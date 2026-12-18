"""Shared command-line helpers: prompts, validated input, tables and menus."""
import functools
import getpass

from services.auth_service import auth_service
from utils.logger import log_error
from utils.validators import validator

CANCEL_TOKEN = "/cancel"

SHORTCUT_HELP = """
Shortcut keys (available in every menu):
  <number>   Select the menu item with that number
  <letter>   Select the menu item with the listed shortcut letter (case-insensitive)
  0          Go back to the previous menu (or exit from the main menu)
  ?          Show this shortcut help
  /cancel    Type at any input prompt to cancel the current operation
"""

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 26),
    ("Auth", "Author", 14),
    ("Category", "Category", 10),
    ("Publisher", "Publisher", 16),
    ("PublishTime", "Pub. date", 10),
    ("NumStorage", "Stock", 6),
    ("NumCanBorrow", "Avail.", 6),
    ("NumBookinged", "Queue", 6),
]
LOAN_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 26),
    ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11),
    ("Status", "Status", 9),
]
RESERVE_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 26),
    ("Queue", "Queue #", 8),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 26),
    ("BorrowTime", "Borrowed", 11),
    ("ReturnTime", "Returned", 11),
]
CIRCULATION_COLUMNS = [
    ("StudentId", "Student ID", 12),
    ("Name", "Name", 12),
    ("BorrowTime", "Borrowed", 11),
    ("ReturnTime", "Returned", 11),
    ("State", "State", 12),
]


def report(ok, message):
    print(f"  [{'OK' if ok else 'ERROR'}] {message}")


def print_header(title):
    print()
    print("-" * 64)
    print(f" {title}")
    print("-" * 64)


def text_or_dash(value):
    return "-" if value is None or value == "" else str(value)


def print_table(rows, columns):
    """Print rows as a fixed-width table. columns is a list of (key, title, width)."""
    if not rows:
        print("  No records found.")
        return
    header = " | ".join(f"{title:<{width}}" for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            text = text_or_dash(row.get(key))
            cells.append(f"{text[:width]:<{width}}")
        print("  " + " | ".join(cells))
    print(f"  ({len(rows)} record(s))")


def ask(prompt):
    return input(f"{prompt}: ")


def ask_secret(prompt):
    return getpass.getpass(f"{prompt}: ")


def ask_valid(prompt, check, optional=False):
    """Prompt until check(value) passes.

    Returns the stripped value, "" for skipped optional input, or None if cancelled.
    """
    while True:
        value = ask(f"{prompt} (or {CANCEL_TOKEN} to cancel)").strip()
        if value.lower() == CANCEL_TOKEN:
            return None
        if optional and value == "":
            return ""
        valid, error = check(value)
        if valid:
            return value
        print(f"  Invalid input: {error}")


def collect_fields(fields):
    """Ask several validated fields in order. fields: (key, prompt, check, optional).

    Returns a dict of values, or None if the user cancelled.
    """
    values = {}
    for key, prompt, check, optional in fields:
        value = ask_valid(prompt, check, optional=optional)
        if value is None:
            return None
        values[key] = value
    return values


def ask_new_password():
    """Ask for a new password twice, validating length and matching confirmation."""
    while True:
        first = getpass.getpass("New password (6-32 characters): ")
        valid, error = validator.validate_password(first)
        if not valid:
            print(f"  Invalid input: {error}")
            continue
        second = getpass.getpass("Confirm password: ")
        if first != second:
            print("  Passwords do not match. Please try again.")
            continue
        return first


def ask_yes_no(prompt):
    while True:
        answer = ask(f"{prompt} (y/n)").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  Please answer y or n.")


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    print(f"  {message}")
    return ask_yes_no("  Are you sure")


def ask_path(prompt, default):
    value = ask(f"{prompt} [default: {default}]").strip().strip("\"'")
    return value or default


def pause():
    input("  Press Enter to continue...")


def require_login(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            report(False, "Please log in first.")
            return None
        return func(*args, **kwargs)

    return wrapper


def require_admin(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            report(False, "Administrator privileges are required for this function.")
            return None
        return func(*args, **kwargs)

    return wrapper


class Menu:
    """A numbered menu with shortcut letters, back navigation and error isolation.

    options: list of (number, shortcut_letter, label, handler).
    """

    def __init__(self, title, options, exit_label="Back"):
        self.title = title
        self.options = options
        self.exit_label = exit_label

    def show(self):
        print()
        print("=" * 64)
        print(f" {self.title}")
        print("=" * 64)
        for number, shortcut, label, _handler in self.options:
            print(f"  [{number}] {label:<32} (shortcut: {shortcut})")
        print(f"  [0] {self.exit_label}")
        print("  [?] Shortcut keys help")

    def run(self):
        while True:
            self.show()
            choice = ask("Select an option").strip().lower()
            if choice == "0":
                return
            if choice == "?":
                print(SHORTCUT_HELP)
                continue
            if not choice:
                continue
            selected = None
            for option in self.options:
                if choice in (option[0], option[1]):
                    selected = option
                    break
            if selected is None:
                print("  Invalid option. Please try again.")
                continue
            self._invoke(selected[3])

    def _invoke(self, handler):
        try:
            handler()
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            log_error("MENU_ACTION", f"{type(exc).__name__}: {exc}")
            print("  An unexpected error occurred and the operation was cancelled. See the system log.")
