"""Shared console helpers: prompts, validated input, tables and multi-level menus."""
import getpass

from ui.help_info import show_help_menu
from utils.logger import log_error

CANCEL_TOKEN = "/b"


class ExitApplication(Exception):
    """Raised to terminate the whole program."""


class CancelOperation(Exception):
    """Raised when the user types /b to cancel the current operation."""


BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Published"),
    ("NumCanBorrow", "Available"),
    ("NumStorage", "Total"),
    ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("IsAdmin", "Admin"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrow date"),
    ("ReturnTime", "Return date"),
    ("DueDate", "Due date"),
    ("Status", "Status"),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrow date"),
    ("Status", "Status"),
]
RESERVATION_COLUMNS = [
    ("QueueNo", "Queue #"),
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("BookId", "Book ID"),
    ("BookName", "Title"),
]


def _input(prompt):
    try:
        return input(prompt)
    except EOFError:
        raise ExitApplication()


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n{title}\n{line}")


def ask(label, required=True, validator_func=None, default=None):
    """Prompt until a valid value is entered. Empty optional input returns ''."""
    while True:
        raw = _input(f"{label} (or {CANCEL_TOKEN} to cancel): ")
        value = raw.strip()
        if value.lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if not value:
            if default is not None:
                return default
            if not required:
                return ""
            print("Invalid input: this field cannot be empty.")
            continue
        if validator_func is not None:
            ok, err = validator_func(value)
            if not ok:
                print(f"Invalid input: {err}")
                continue
        return value


def ask_password(label, validator_func=None, required=True):
    """Prompt for a password without echoing. Empty optional input returns ''."""
    while True:
        try:
            raw = getpass.getpass(f"{label} (or {CANCEL_TOKEN} to cancel): ")
        except EOFError:
            raise ExitApplication()
        if raw.strip().lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if not raw:
            if not required:
                return ""
            print("Invalid input: password cannot be empty.")
            continue
        if validator_func is not None:
            ok, err = validator_func(raw)
            if not ok:
                print(f"Invalid input: {err}")
                continue
        return raw


def ask_yes_no(message):
    while True:
        answer = _input(f"{message} [y/n]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        if answer == CANCEL_TOKEN:
            raise CancelOperation()
        print("Please answer 'y' or 'n'.")


def confirm_critical(message):
    """Second-level confirmation for destructive operations."""
    print(f"WARNING: {message}")
    return ask_yes_no("Are you sure you want to continue?")


def ask_int(label, minimum=0, maximum=None):
    def check(value):
        if not value.isdigit():
            return False, "Please enter a whole number."
        number = int(value)
        if number < minimum or (maximum is not None and number > maximum):
            return False, f"Please enter a number between {minimum} and {maximum if maximum is not None else 'any'}."
        return True, ""
    return int(ask(label, validator_func=check))


def show_result(ok, message):
    print(("SUCCESS: " if ok else "FAILED: ") + message)


def _cell(value):
    if value is None or value == "":
        return "-"
    return str(value)


def print_table(rows, columns):
    """Print rows (list of dicts) as an aligned table using (key, title) columns."""
    if not rows:
        print("  (no records)")
        return
    headers = [title for _, title in columns]
    data = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for i, header in enumerate(headers):
        width = len(header)
        for line in data:
            width = max(width, len(line[i]))
        widths.append(min(width, 40))

    def cut(text, width):
        return text if len(text) <= width else text[:width - 3] + "..."

    line = " | ".join(h.ljust(w) for h, w in zip(headers, widths))
    print(line)
    print("-" * len(line))
    for cells in data:
        print(" | ".join(cut(c, w).ljust(w) for c, w in zip(cells, widths)))


def _invoke(handler):
    try:
        handler()
    except CancelOperation:
        print("Operation cancelled.")
    except ExitApplication:
        raise
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("menu operation", repr(exc))
        print("An unexpected error occurred. The operation was aborted; the system is still running.")


def run_menu(title, options, back_label="Back"):
    """Run a menu loop.

    options: list of (key, shortcut, label, handler). Typing the key or the shortcut
    runs the handler. 0 or 'b' returns to the previous menu. 'h' opens help.
    """
    while True:
        print_header(title)
        for key, shortcut, label, _handler in options:
            print(f"  [{key}] {label}  (shortcut: {shortcut})")
        print(f"  [0] {back_label}  (shortcut: b)")
        print("  [h] Help  (shortcut: h)")
        choice = _input("Select an option: ").strip().lower()
        if choice in ("0", "b"):
            return
        if choice in ("h", "help", "?"):
            show_help_menu()
            continue
        for key, shortcut, _label, handler in options:
            if choice in (key.lower(), shortcut.lower()):
                _invoke(handler)
                break
        else:
            print("Invalid option. Please try again (or type h for help).")
