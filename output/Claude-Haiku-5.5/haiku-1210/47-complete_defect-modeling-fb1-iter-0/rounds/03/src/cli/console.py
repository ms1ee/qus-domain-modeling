"""Console helpers: prompts, tables, confirmations and the generic menu engine."""
import getpass
from dataclasses import dataclass
from typing import Any, Callable

from cli.help_info import show_help_menu
from utils.database import DatabaseError
from utils.logger import log_error
from utils.validators import validator

BACK = "back"
EXIT = "exit"
MAX_INPUT_LENGTH = 200

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Publish date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]
LOAN_COLUMNS = [
    ("RecordId", "Record"), ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
    ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status"),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"), ("BookingState", "Queue"), ("Status", "Status"),
]
QUEUE_COLUMNS = [
    ("BookingState", "Queue no."), ("StudentId", "Student ID"), ("Name", "Name"),
    ("BorrowTime", "Reserved on"),
]
LOW_STOCK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")]
FREQUENCY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times borrowed")]


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Callable[[], Any]


def print_banner(title):
    print("\n" + "=" * 64)
    print(f"  {title}")
    print("=" * 64)


def to_rows(items):
    """Convert model objects to display dictionaries."""
    return [item.to_dict() if hasattr(item, "to_dict") else item for item in items]


def _cell(row, key):
    value = row.get(key)
    return "" if value is None else str(value)


def _shorten(text, width):
    if len(text) <= width:
        return text
    return text[: max(width - 3, 0)] + "..."


def print_rows(rows, columns):
    """Print a list of dict rows as an aligned text table."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, title in columns:
        width = len(title)
        for row in rows:
            width = max(width, min(len(_cell(row, key)), 30))
        widths.append(width)
    header = " | ".join(title.ljust(width) for (_, title), width in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        line = " | ".join(_shorten(_cell(row, key), width).ljust(width)
                          for (key, _), width in zip(columns, widths))
        print("  " + line)


def prompt(label, validator_fn=None, allow_empty=False, max_length=MAX_INPUT_LENGTH):
    """Ask for input until it is valid. Returns the stripped text ('' only if allow_empty)."""
    while True:
        text = input(f"{label}: ").strip()
        if not text:
            if allow_empty:
                return ""
            print("  Error: this field cannot be empty.")
            continue
        if len(text) > max_length:
            print(f"  Error: input is too long (maximum {max_length} characters).")
            continue
        if validator_fn is not None:
            ok, message = validator_fn(text)
            if not ok:
                print(f"  Error: {message}")
                continue
        return text


def prompt_password(label="Password"):
    return getpass.getpass(f"{label}: ")


def prompt_new_password():
    """Ask for a new password twice and validate it."""
    while True:
        password = prompt_password("Password (1-64 characters)")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  Error: {message}")
            continue
        if prompt_password("Confirm password") != password:
            print("  Error: passwords do not match. Please try again.")
            continue
        return password


def confirm(message):
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("\nPress Enter to continue...")


def invoke(action):
    """Run a menu action, converting unexpected errors into friendly messages."""
    try:
        return action()
    except EOFError:
        raise
    except KeyboardInterrupt:
        print("\n  Operation cancelled.")
    except DatabaseError as exc:
        print(f"  Database error: {exc}. The operation was not completed.")
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("UNEXPECTED", repr(exc))
        print("  An unexpected error occurred. Details were written to the system log.")
    return None


def run_menu(title, items, back_label="Back"):
    """Display a menu and dispatch selections. Returns BACK or EXIT."""
    while True:
        print_banner(title)
        for item in items:
            print(f"  {item.key:>2}. {item.label:<38} [{item.shortcut}]")
        print(f"   0. {back_label:<38} [0 or x]")
        print(f"   h. {'Help':<38} [h]")
        raw = input("\nSelect option: ").strip().lower()
        if not raw:
            continue
        if raw in ("0", "x"):
            return BACK
        if raw == "h":
            show_help_menu()
            continue
        selected = None
        for item in items:
            if raw == item.key.lower() or raw == item.shortcut.lower():
                selected = item
                break
        if selected is None:
            print("  Invalid option. Enter a menu number or shortcut key, h for help, 0 to go back.")
            continue
        result = invoke(selected.action)
        if result == EXIT:
            return EXIT
