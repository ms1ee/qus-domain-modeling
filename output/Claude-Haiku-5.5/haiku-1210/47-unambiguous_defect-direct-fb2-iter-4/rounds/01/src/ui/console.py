"""Console helpers shared by all menus: prompts, validation loops, menus and tables."""
import getpass

from utils.validators import MAX_INPUT_LENGTH

MENU_WIDTH = 64

BOOK_COLUMNS = [
    ("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("Published", "PublishTime"), ("Stock", "NumStorage"),
    ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged"),
]
USER_COLUMNS = [
    ("Student ID", "StudentId"), ("Name", "Name"), ("Role", "RoleText"),
    ("Contact", "tel"), ("Created", "CreateTime"),
]
LOAN_COLUMNS = [
    ("Book ID", "BookId"), ("Title", "BookName"), ("Borrowed", "BorrowTime"),
    ("Due", "DueDate"), ("Overdue", "Overdue"),
]
ACTIVE_LOAN_COLUMNS = [
    ("Student ID", "StudentId"), ("Name", "Name"), ("Book ID", "BookId"), ("Title", "BookName"),
    ("Borrowed", "BorrowTime"), ("Due", "DueDate"), ("Overdue", "Overdue"),
]
RESERVATION_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Queue", "BookingState")]
QUEUE_COLUMNS = [
    ("Book ID", "BookId"), ("Title", "BookName"), ("Queue", "BookingState"),
    ("Student ID", "StudentId"), ("Name", "Name"),
]
HISTORY_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Borrowed", "BorrowTime"), ("Returned", "ReturnTime")]
FREQUENCY_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Times circulated", "Frequency")]
LOW_STOCK_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Stock", "NumStorage")]
LOAN_STATUS_COLUMNS = [("Student ID", "StudentId"), ("Name", "Name"), ("Borrowed", "BorrowTime"),
                       ("Due", "DueDate"), ("Overdue", "Overdue")]
RESERVATION_STATUS_COLUMNS = [("Queue", "BookingState"), ("Student ID", "StudentId"), ("Name", "Name")]


class Cancelled(Exception):
    """Raised when the user types '!' at a prompt to cancel the current operation."""


class ExitRequested(Exception):
    """Raised when standard input is closed or the user interrupts the program."""


def read_line(prompt: str = "") -> str:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def print_header(title: str):
    print()
    print("=" * MENU_WIDTH)
    print(f" {title}")
    print("=" * MENU_WIDTH)


def pause():
    read_line("Press Enter to continue...")


def ask(label, validator_fn=None, optional=False) -> str:
    """Prompt until the input is valid. Type ! to cancel (raises Cancelled)."""
    while True:
        raw = read_line(f"{label}: ").strip()
        if raw == "!":
            raise Cancelled()
        if len(raw) > MAX_INPUT_LENGTH:
            print("Invalid input: the value is too long.")
            continue
        if not raw:
            if optional:
                return ""
            print("This field cannot be empty. Type ! to cancel.")
            continue
        if validator_fn is not None:
            ok, err = validator_fn(raw)
            if not ok:
                print(f"Invalid input: {err}")
                continue
        return raw


def ask_keep(label, current, validator_fn=None):
    """Prompt for an update. Enter keeps the value (None), '-' clears it (empty string)."""
    shown = "" if current is None else current
    while True:
        raw = read_line(f"{label} [{shown}] (Enter = keep, '-' = clear): ").strip()
        if raw == "":
            return None
        if raw == "-":
            return ""
        if raw == "!":
            raise Cancelled()
        if len(raw) > MAX_INPUT_LENGTH:
            print("Invalid input: the value is too long.")
            continue
        if validator_fn is not None:
            ok, err = validator_fn(raw)
            if not ok:
                print(f"Invalid input: {err}")
                continue
        return raw


def ask_password(label) -> str:
    try:
        raw = getpass.getpass(f"{label}: ")
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()
    if raw == "!":
        raise Cancelled()
    return raw


def confirm(message) -> bool:
    answer = read_line(f"{message} Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer in ("yes", "y")


def show_menu(title, options, back_key="b", back_label="Back", allow_help=True) -> str:
    """Display a numbered menu with shortcut keys and return the chosen shortcut key."""
    while True:
        print_header(title)
        for number, (key, label) in enumerate(options, start=1):
            print(f"  [{number}] {label} (shortcut: {key})")
        print(f"  [{back_key}] {back_label}")
        if allow_help:
            print("  [h] Help")
        choice = read_line("Select: ").strip().lower()
        if not choice:
            continue
        if choice == back_key or choice == "0":
            return back_key
        if choice == "h" and allow_help:
            from ui.help import show_help_menu
            show_help_menu()
            continue
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return options[int(choice) - 1][0]
        for key, _ in options:
            if choice == key:
                return key
        print("Invalid selection. Enter a number, a shortcut key, or h for help.")


def print_table(columns, rows):
    """Print rows (dicts) as an aligned table. columns is a list of (header, key)."""
    if not rows:
        print("(no records)")
        return
    widths = [len(header) for header, _ in columns]
    rendered = []
    for row in rows:
        line = []
        for index, (_, key) in enumerate(columns):
            value = row.get(key)
            text = "" if value is None else str(value)
            text = text[:30]
            widths[index] = max(widths[index], len(text))
            line.append(text)
        rendered.append(line)
    header_line = "  ".join(header.ljust(widths[i]) for i, (header, _) in enumerate(columns))
    print(header_line)
    print("-" * len(header_line))
    for line in rendered:
        print("  ".join(text.ljust(widths[i]) for i, text in enumerate(line)))
    print(f"Total: {len(rows)}")
