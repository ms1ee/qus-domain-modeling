"""Shared console helpers: prompts, menus, tables and the permission decorator."""
import functools
import getpass

from config.settings import CANCEL_KEYWORD
from services.auth_service import auth_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation

CANCEL_HINT = f"(type '{CANCEL_KEYWORD}' to cancel)"


def print_header(title):
    print()
    print("=" * 60)
    print(f" {title}")
    print("=" * 60)


def ask(prompt, validate=None, optional=False):
    """Prompt for text. Returns the stripped text, '' for skipped optional input, or None if cancelled."""
    while True:
        raw = input(f"{prompt} {CANCEL_HINT}: ").strip()
        if raw == CANCEL_KEYWORD:
            return None
        if raw == "" and optional:
            return ""
        if validate is not None:
            ok, message = validate(raw)
            if not ok:
                print(f"  Invalid input: {message}")
                continue
        return raw


def ask_password(prompt, validate=None, optional=False):
    """Prompt for a hidden password. Returns the text, '' when skipped, or None if cancelled."""
    while True:
        raw = getpass.getpass(f"{prompt} {CANCEL_HINT}: ")
        if raw == CANCEL_KEYWORD:
            return None
        if raw == "" and optional:
            return ""
        if validate is not None:
            ok, message = validate(raw)
            if not ok:
                print(f"  Invalid input: {message}")
                continue
        return raw


def confirm(message):
    """Ask for explicit confirmation of a critical action."""
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("Press Enter to continue...")


def _fit(text, width):
    if len(text) > width:
        return text[:max(width - 2, 1)] + ".."
    return text.ljust(width)


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    cells = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in cells:
        for index, cell in enumerate(row):
            widths[index] = min(max(widths[index], len(cell)), 40)
    line = "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
    print("  " + line)
    print("  " + "-" * len(line))
    for row in cells:
        print("  " + "  ".join(_fit(cell, widths[index]) for index, cell in enumerate(row)))


def print_books(books):
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Stock", "Available", "Reserved"],
        [[b.book_id, b.book_name, b.auth, b.category or "-", b.publisher or "-",
          b.num_storage, b.num_can_borrow, b.num_booked] for b in books],
    )


def print_book_detail(book):
    print(f"  Title      : {book.book_name}")
    print(f"  Book ID    : {book.book_id}")
    print(f"  Author     : {book.auth}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage}")
    print(f"  Available  : {book.num_can_borrow}")
    print(f"  Reserved   : {book.num_booked}")


def invoke(handler):
    """Run a menu action, converting unexpected errors into friendly messages."""
    name = getattr(handler, "__name__", "handler")
    try:
        handler()
    except (KeyboardInterrupt, EOFError):
        raise
    except DatabaseError as exc:
        print("A database error occurred. The operation was not completed.")
        log_error("ui", f"DatabaseError in {name}: {exc}")
    except Exception as exc:  # keep the program running on unexpected input or state
        print("An unexpected error occurred. The operation was cancelled.")
        log_error("ui", f"{type(exc).__name__} in {name}: {exc}")


def run_menu(title, options, back_label="Back"):
    """Show a menu until the user goes back. options: list of (shortcut, label, handler)."""
    while True:
        print_header(title)
        for number, (shortcut, label, _handler) in enumerate(options, start=1):
            print(f"  {number:>2}. {label:<34} [{shortcut}]")
        print(f"   0. {back_label:<34} [b]")
        choice = input("Select (number or shortcut, ? for help): ").strip().lower()
        if choice in ("0", "b"):
            return
        if choice == "?":
            from ui.help import show_help_topics  # lazy import avoids circular dependency
            show_help_topics()
            continue
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(options):
                selected = options[index - 1]
        else:
            matches = [option for option in options if option[0] == choice]
            selected = matches[0] if matches else None
        if selected is None:
            print("Invalid choice. Please try again.")
            continue
        invoke(selected[2])


def admin_required(func):
    """Decorator: refuse to run the function unless the current user is an administrator."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            log_operation("permission_denied", auth_service.current_user.student_id
                          if auth_service.current_user else "anonymous", func.__name__)
            return None
        return func(*args, **kwargs)
    return wrapper
