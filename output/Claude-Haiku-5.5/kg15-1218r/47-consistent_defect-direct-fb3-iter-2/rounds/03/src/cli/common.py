"""Shared command-line helpers: input handling, validated prompts, menus and table output."""

import functools
import getpass

from services.auth_service import auth_service
from utils.database import DatabaseError
from utils.logger import log_error

MENU_WIDTH = 64
CANCEL_WORD = "cancel"

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Published"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


class Cancelled(Exception):
    """Raised when the user types 'cancel' at a prompt."""


class SessionEnded(BaseException):
    """Raised when standard input is closed; unwinds to the top level."""


def read_line(prompt=""):
    try:
        return input(prompt).strip()
    except EOFError:
        raise SessionEnded() from None


def ask(prompt, validator=None, optional=False):
    """Prompt until the validator accepts the input. Blank input returns None when optional."""
    while True:
        value = read_line(f"{prompt}: ")
        if value.lower() == CANCEL_WORD:
            raise Cancelled()
        if not value and optional:
            return None
        if validator is None:
            return value
        valid, error = validator(value)
        if valid:
            return value
        print(f"  ! {error} Please try again.")


def ask_password(prompt, validator=None, optional=False):
    """Prompt for a password without echoing it."""
    while True:
        try:
            value = getpass.getpass(f"{prompt}: ")
        except EOFError:
            raise SessionEnded() from None
        if not value and optional:
            return None
        if validator is None:
            return value
        valid, error = validator(value)
        if valid:
            return value
        print(f"  ! {error} Please try again.")


def not_empty(field):
    def check(value):
        return bool(value and value.strip()), f"{field} cannot be empty."

    return check


def confirm(question):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    while True:
        answer = read_line(f"{question} [y/N]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("  ! Please answer y or n.")


def print_header(title):
    print("\n" + "=" * MENU_WIDTH)
    print(f" {title}")
    print("=" * MENU_WIDTH)


def print_result(success, message):
    print(f"  [{'OK' if success else 'FAILED'}] {message}")


def pause():
    read_line("  Press Enter to continue...")


def choose(title, options, back_label="Back"):
    """Show a numbered menu with shortcut keys. Returns the 0-based index, or None for back/exit."""
    print_header(title)
    for number, (shortcut, label) in enumerate(options, start=1):
        print(f"  {number}. {label:<38} [{shortcut}]")
    print(f"  0. {back_label:<38} [0 or x]")
    while True:
        raw = read_line("Select an option: ").lower()
        if raw in ("0", "x"):
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        for index, (shortcut, _) in enumerate(options):
            if raw == shortcut.lower():
                return index
        print("  ! Unknown option. Enter a number or a shortcut key.")


def print_table(rows, columns):
    """Print rows as a simple aligned table. columns is a list of (key, header)."""
    if not rows:
        print("  (no records found)")
        return

    def cell(row, key):
        value = row.get(key)
        return "" if value is None else str(value)

    widths = []
    for key, header in columns:
        width = max([len(header)] + [len(cell(row, key)) for row in rows])
        widths.append(min(width, 40))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        line = "  ".join(cell(row, key)[:width].ljust(width) for (key, _), width in zip(columns, widths))
        print("  " + line)


def require_admin():
    """Return True when the logged-in user is an administrator; otherwise print a denial."""
    if auth_service.is_admin():
        return True
    print_result(False, "Permission denied: administrator privileges are required.")
    return False


def safe_action(func):
    """Decorator that keeps the program running when an operation fails unexpectedly."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Cancelled:
            print("  Operation cancelled.")
        except DatabaseError as exc:
            log_error(func.__name__, str(exc))
            print("  A database error occurred. Please try again later.")
        except Exception as exc:  # noqa: BLE001 - the menu loop must survive any failure
            log_error(func.__name__, repr(exc))
            print("  An unexpected error occurred. The operation was not completed.")
        return None

    return wrapper
