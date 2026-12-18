"""Console helpers shared by all menus: prompts, menus, confirmations and tables."""
import functools
import getpass

from services.auth_service import auth_service
from utils.database import DatabaseError
from utils.logger import log_error

CANCEL_WORD = "!cancel"
WIDTH = 64

LOAN_COLUMNS = [
    ("StudentId", "Student ID", 12),
    ("Name", "Name", 10),
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 22),
    ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11),
    ("OverdueText", "Overdue", 8),
]


class CancelOperation(Exception):
    """Raised when the user types !cancel to abort the current operation."""


def print_header(title):
    line = "=" * WIDTH
    print(f"\n{line}\n{title.center(WIDTH)}\n{line}")


def print_section(title):
    print(f"\n-- {title} --")


def print_result(success, message):
    tag = "[OK]" if success else "[FAILED]"
    print(f"\n  {tag} {message}\n")


def read_input(message=""):
    raw = input(message).strip()
    if raw.lower() == CANCEL_WORD:
        raise CancelOperation()
    return raw


def ask(label, validator_fn=None, optional=False):
    """Prompt until a valid value is entered. Returns None for skipped optional fields."""
    hint = " (optional, Enter to skip)" if optional else ""
    while True:
        value = read_input(f"{label}{hint}: ")
        if not value:
            if optional:
                return None
            print("  Error: this field cannot be empty. (Type !cancel to abort.)")
            continue
        if validator_fn is not None:
            ok, msg = validator_fn(value)
            if not ok:
                print(f"  Error: {msg}")
                continue
        return value


def ask_int(label, minimum=0, maximum=999999999):
    while True:
        value = read_input(f"{label}: ")
        try:
            number = int(value)
        except ValueError:
            print("  Error: please enter a whole number.")
            continue
        if number < minimum or number > maximum:
            print(f"  Error: value must be between {minimum} and {maximum}.")
            continue
        return number


def ask_password(label, validator_fn=None, optional=False):
    """Read a password without echo. Returns None for skipped optional passwords."""
    hint = " (Enter to keep current)" if optional else ""
    while True:
        try:
            value = getpass.getpass(f"{label}{hint}: ")
        except Exception:  # noqa: BLE001 - e.g. no terminal available
            value = input(f"{label}{hint}: ")
        if value.strip().lower() == CANCEL_WORD:
            raise CancelOperation()
        if value == "":
            if optional:
                return None
            print("  Error: password cannot be empty.")
            continue
        if validator_fn is not None:
            ok, msg = validator_fn(value)
            if not ok:
                print(f"  Error: {msg}")
                continue
        return value


def ask_update(label, validator_fn=None, allow_clear=False):
    """Optional update prompt: Enter keeps the value, '-' clears it (if allowed)."""
    hint = " (Enter = keep" + (", '-' = clear" if allow_clear else "") + ")"
    while True:
        value = read_input(f"{label}{hint}: ")
        if value == "":
            return None
        if value == "-" and allow_clear:
            return ""
        if validator_fn is None:
            return value
        ok, msg = validator_fn(value)
        if ok:
            return value
        print(f"  Error: {msg}")


def confirm(message):
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    input("Press Enter to continue...")


def show_menu(title, options, back_label="Back"):
    """Display a numbered menu with shortcut keys. Returns the chosen option key or 'back'."""
    print_header(title)
    for number, (_, shortcut, label) in enumerate(options, 1):
        print(f"  {number:>2}. {label:<44} [{shortcut}]")
    print(f"   0. {back_label:<44} [0 or q]")
    print("  Enter a number or a shortcut key.")
    lookup = {shortcut.lower(): key for key, shortcut, _ in options}
    while True:
        choice = input("Select an option: ").strip().lower()
        if choice in ("0", "q"):
            return "back"
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(options):
                return options[index - 1][0]
        elif choice in lookup:
            return lookup[choice]
        print("  Invalid choice. Please try again.")


def print_table(rows, columns):
    """Print rows as a fixed-width table. columns: list of (key, header, width)."""
    if not rows:
        print("  (no records)")
        return
    header = " | ".join(f"{title:<{width}}" for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = "" if row.get(key) is None else str(row.get(key))
            if len(value) > width:
                value = value[: max(width - 3, 1)] + "..."
            cells.append(f"{value:<{width}}")
        print("  " + " | ".join(cells))


def format_loans(rows):
    result = []
    for row in rows:
        item = dict(row)
        item["OverdueText"] = "YES" if row.get("Overdue") else "no"
        result.append(item)
    return result


def require_login():
    if auth_service.is_logged_in():
        return True
    print("  Please log in first.")
    return False


def require_admin():
    if auth_service.is_admin():
        return True
    print("  Permission denied: administrator privileges are required.")
    return False


def guarded(func):
    """Turn exceptions inside a menu action into friendly messages so the program keeps running."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except CancelOperation:
            print("  Operation cancelled.")
        except EOFError:
            raise
        except DatabaseError as exc:
            log_error(func.__name__, str(exc))
            print("  A database error occurred. Please try again later.")
        except Exception as exc:  # noqa: BLE001
            log_error(func.__name__, repr(exc))
            print("  An unexpected error occurred. The operation was not completed.")
        return None

    return wrapper
