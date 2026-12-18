"""Console helpers: input handling, validated prompts, tables and menu navigation."""
import functools
import getpass

from services.auth_service import auth_service
from ui.help_screens import show_help_menu
from utils.database import BusinessRuleError, DatabaseError
from utils.logger import log_error
from utils.validators import validator

MENU_WIDTH = 64
CANCEL_WORD = "/cancel"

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


class ExitApp(Exception):
    """Raised to terminate the whole application."""


class CancelOperation(Exception):
    """Raised when the user types /cancel at a prompt."""


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApp()


def ask_password(prompt="Password: "):
    try:
        try:
            value = getpass.getpass(prompt)
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:  # no terminal support for hidden input
            value = input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApp()
    if value == CANCEL_WORD:
        raise CancelOperation()
    return value


def ask_new_password():
    """Ask for a new password twice and return it once it is valid and matches."""
    while True:
        password = ask_password("New password: ")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {message}")
            continue
        if ask_password("Confirm password: ") != password:
            print("  The passwords do not match. Please try again.")
            continue
        return password


def ask_validated(prompt, validate_fn, optional=False):
    """Prompt until the input passes validate_fn. Returns '' for skipped optional fields."""
    while True:
        value = ask(prompt)
        if value == CANCEL_WORD:
            raise CancelOperation()
        if optional and value == "":
            return ""
        ok, message = validate_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (type /cancel to abort)")


def confirm(message):
    answer = ask(f"{message} Type 'yes' to confirm: ").lower()
    return answer == "yes"


def pause():
    ask("\n  Press Enter to continue...")


def print_header(title):
    print()
    print("=" * MENU_WIDTH)
    print(f" {title}")
    print("=" * MENU_WIDTH)


def _format_cell(value):
    if value is None:
        return "-"
    text = str(value)
    return text if len(text) <= 30 else text[:27] + "..."


def print_table(rows, columns):
    if not rows:
        print("  (no records)")
        return
    headers = [title for _key, title in columns]
    cells = [[_format_cell(row.get(key)) for key, _title in columns] for row in rows]
    widths = [max([len(headers[i])] + [len(line[i]) for line in cells]) for i in range(len(headers))]
    print("  " + " | ".join(headers[i].ljust(widths[i]) for i in range(len(headers))))
    print("  " + "-+-".join("-" * width for width in widths))
    for line in cells:
        print("  " + " | ".join(line[i].ljust(widths[i]) for i in range(len(line))))


def print_book_detail(book):
    fields = [
        ("BookId", "Book ID"),
        ("BookName", "Title"),
        ("Auth", "Author"),
        ("Category", "Category"),
        ("Publisher", "Publisher"),
        ("PublishTime", "Publish date"),
        ("NumStorage", "Stock"),
        ("NumCanBorrow", "Available"),
        ("NumBookinged", "Reserved"),
    ]
    for key, label in fields:
        value = book.get(key)
        print(f"  {label:<13}: {'-' if value in (None, '') else value}")


def require_admin():
    if auth_service.is_admin():
        return True
    print("  Access denied: administrator privileges are required.")
    return False


def admin_only(func):
    """Decorator that verifies administrator permission before running a menu action."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not require_admin():
            return None
        return func(*args, **kwargs)
    return wrapper


def _find_handler(items, choice):
    if choice.isdigit():
        index = int(choice)
        if 1 <= index <= len(items):
            return items[index - 1][2]
        return None
    for shortcut, _label, handler in items:
        if shortcut == choice:
            return handler
    return None


def run_menu(title, items, back_label="Back to previous menu"):
    """Show a menu until the user goes back.

    items: list of (shortcut_key, label, handler). Handlers may raise ExitApp to quit.
    """
    while True:
        print_header(title)
        for number, (shortcut, label, _handler) in enumerate(items, start=1):
            print(f"  {number:>2}. {label}  [{shortcut}]")
        print(f"   0. {back_label}  [0]")
        print("   ?. Help  [?]")
        choice = ask("\nSelect an option: ").lower()
        if choice == "0":
            return
        if choice == "?":
            show_help_menu()
            continue
        handler = _find_handler(items, choice)
        if handler is None:
            print("  Invalid option. Enter a number or the shortcut key shown in brackets.")
            continue
        try:
            handler()
        except CancelOperation:
            print("  Operation cancelled.")
        except (DatabaseError, BusinessRuleError) as exc:
            print(f"  Error: {exc}")
        except ExitApp:
            raise
        except Exception as exc:  # keep the program running on unexpected failures
            log_error("menu action", repr(exc))
            print("  An unexpected error occurred. The action was not completed; see logs/system.log.")
