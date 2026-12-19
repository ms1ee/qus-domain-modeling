"""Shared command-line UI helpers: menus, prompts, confirmations, permission guards and tables."""
import functools
import getpass

from cli.help_info import show_help_menu
from services.auth_service import auth_service
from utils.logger import log_error
from utils.validators import validator

EXIT_SIGNAL = "__exit__"
CANCEL_TOKEN = "/back"
MAX_CELL_WIDTH = 32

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

USER_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("IsAdmin", "Admin"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]

RECORD_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrowed"),
    ("DueDate", "Due"),
    ("ReturnTime", "Returned"),
    ("Overdue", "Overdue"),
    ("QueueNo", "Queue"),
]


class MenuItem:
    def __init__(self, label, shortcut, action):
        self.label = label
        self.shortcut = shortcut
        self.action = action


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def success(message):
    print(f"[SUCCESS] {message}")


def error(message):
    print(f"[ERROR] {message}")


def info(message):
    print(f"[INFO] {message}")


def ask_validated(label, checker, optional=False):
    """Prompt until the value passes checker. Returns the text, '' for skipped optional input,
    or None when the user cancels with /back."""
    while True:
        raw = input(f"{label} (or {CANCEL_TOKEN} to cancel): ").strip()
        if raw.lower() == CANCEL_TOKEN:
            return None
        if raw == "" and optional:
            return ""
        valid, message = checker(raw)
        if valid:
            return raw
        error(message)


def ask_password(label):
    """Hidden password prompt with validation. Returns the password or None when cancelled."""
    while True:
        raw = getpass.getpass(f"{label} (or {CANCEL_TOKEN} to cancel): ")
        if raw.strip().lower() == CANCEL_TOKEN:
            return None
        valid, message = validator.validate_password(raw)
        if valid:
            return raw
        error(message)


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = input(f"{message} Type 'YES' to confirm: ").strip().lower()
    return answer == "yes"


def _cell(value):
    text = "-" if value is None or value == "" else str(value)
    if len(text) > MAX_CELL_WIDTH:
        text = text[: MAX_CELL_WIDTH - 3] + "..."
    return text


def print_table(rows, columns):
    if not rows:
        print("No records found.")
        return
    widths = []
    for key, label in columns:
        width = len(label)
        for row in rows:
            width = max(width, len(_cell(row.get(key))))
        widths.append(width)
    header = " | ".join(label.ljust(w) for (_, label), w in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        print(" | ".join(_cell(row.get(key)).ljust(w) for (key, _), w in zip(columns, widths)))
    print(f"({len(rows)} record(s))")


def admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            error("Permission denied: this function requires administrator rights.")
            return None
        return func(*args, **kwargs)
    return wrapper


def login_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            error("Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def run_menu(title, items, back_label="Back to previous menu"):
    """Show a menu and dispatch the chosen item until the user goes back.

    Returns None when the user goes back, or EXIT_SIGNAL when the program should exit.
    """
    while True:
        print_header(title)
        for index, item in enumerate(items, 1):
            print(f"  [{index}] {item.label}  (shortcut: {item.shortcut})")
        print(f"  [0] {back_label}  (shortcut: q)")
        print("  [h] Help information  (shortcut: h)")
        raw = input("Select an option: ").strip().lower()
        if raw in ("0", "q"):
            return None
        if raw == "h":
            show_help_menu()
            continue
        chosen = None
        for index, item in enumerate(items, 1):
            if raw == str(index) or raw == item.shortcut:
                chosen = item
                break
        if chosen is None:
            error("Invalid option. Enter a number, a shortcut key, or 'h' for help.")
            continue
        try:
            result = chosen.action()
        except EOFError:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu_action", repr(exc))
            error("An unexpected error occurred. The operation was cancelled.")
            continue
        if result == EXIT_SIGNAL:
            return EXIT_SIGNAL
