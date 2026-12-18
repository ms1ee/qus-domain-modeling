"""Shared console helpers: input handling, menus, tables and help text."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "!"


class ExitRequested(Exception):
    """Raised to leave the program."""


class CancelInput(Exception):
    """Raised when the user cancels the current operation by typing '!'."""


class MenuItem:
    """One selectable entry in a menu."""

    def __init__(self, key, label, action, shortcut=None):
        self.key = key
        self.label = label
        self.action = action
        self.shortcut = shortcut


HELP_TOPICS = {
    "input": (
        "INPUT FORMATS\n"
        "  Student ID : 1-20 letters or digits, no spaces or special characters.\n"
        "  Password   : 6-32 characters (typing is hidden).\n"
        "  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -\n"
        "  Contact    : phone number or e-mail address, up to 30 characters (optional).\n"
        "  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended); must be unique.\n"
        "  Title      : 1-30 characters.   Author: 1-20 characters.\n"
        "  Category   : up to 10 characters (optional).   Publisher: up to 30 characters (optional).\n"
        "  Date       : YYYY-MM-DD, must be a real calendar date (optional for books).\n"
        "  Stock      : a non-negative whole number.\n"
        "  Type '!' at any prompt to cancel the current operation."
    ),
    "functions": (
        "FUNCTION DESCRIPTIONS\n"
        "  Register     : create a regular user account with student ID, name, password and contact.\n"
        "  Login        : sign in; regular users and administrators see different menus.\n"
        "  Borrow       : borrow an available book (max 5 books for users, 10 for administrators).\n"
        "  Return       : return a borrowed book; stock and records are updated automatically.\n"
        "  Reserve      : join the queue for a book that is out of stock.\n"
        "  Search       : find books by title (partial), author, category, publisher or book ID.\n"
        "  Administrator: manage users and books, circulation, statistics, import/export, backups, logs."
    ),
    "shortcuts": (
        "SHORTCUT KEYS\n"
        "  Type the menu number or the shortcut letter shown in brackets.\n"
        "  h : show help in any menu.     0 : go back (or exit from the main menu).\n"
        "  q : quit the system from any menu.     ! : cancel the current input."
    ),
    "borrowing": (
        "BORROWING RULES\n"
        "  - You must be logged in to borrow, return or reserve books.\n"
        "  - A book with no available copies cannot be borrowed; reserve it instead.\n"
        "  - You cannot borrow the same book twice at the same time.\n"
        "  - Regular users may hold up to 5 books; administrators up to 10.\n"
        "  - The loan period is 30 days. Overdue loans are flagged in the circulation list.\n"
        "  - Reservations are served in first-come, first-served order."
    ),
}


def show_help(topic="all") -> None:
    """Print one help topic, or every topic when topic is 'all'."""
    if topic == "all":
        for name in HELP_TOPICS:
            print()
            print(HELP_TOPICS[name])
    else:
        print()
        print(HELP_TOPICS.get(topic, "No help available for this topic."))
    print()


def print_header(title) -> None:
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def read_input(label="") -> str:
    """Read one line of input. Raises ExitRequested on EOF and CancelInput for '!'."""
    try:
        value = input(label)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()
    value = value.strip()
    if value == CANCEL_TOKEN:
        raise CancelInput()
    return value


def ask(label, check=None, optional=False):
    """Prompt until a valid value is entered. Returns None for an empty optional field."""
    while True:
        value = read_input(label)
        if not value:
            if optional:
                return None
            print("  ! This field is required.")
            continue
        if check is not None:
            ok, message = check(value)
            if not ok:
                print(f"  ! {message}")
                continue
        return value


def read_password(label) -> str:
    """Read a password without echoing it."""
    try:
        value = getpass.getpass(label)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()
    if value == CANCEL_TOKEN:
        raise CancelInput()
    return value


def confirm(message) -> bool:
    """Ask for explicit confirmation of a critical action."""
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_result(ok, message) -> None:
    print(f"  {'SUCCESS' if ok else 'ERROR'}: {message}")


def _cell(value) -> str:
    return "-" if value is None or value == "" else str(value)


def print_table(rows, columns) -> None:
    """Print rows (dicts) as a table. columns is a list of (key, label) tuples."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, label in columns:
        width = len(label)
        for row in rows:
            width = max(width, len(_cell(row.get(key))))
        widths.append(min(width, 30))
    header = " | ".join(label[:w].ljust(w) for (_, label), w in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        line = " | ".join(_cell(row.get(key))[:w].ljust(w) for (key, _), w in zip(columns, widths))
        print("  " + line)
    print(f"  Total: {len(rows)} record(s)")


def run_menu(title, items, top_level=False, help_topic="all") -> None:
    """Show a menu and dispatch the selected item until the user goes back.

    Each item may be chosen by its number or its shortcut letter. '0' returns to the
    previous menu (or exits from the main menu), 'h' shows help, 'q' quits the system."""
    lookup = {}
    for item in items:
        lookup[item.key] = item
        if item.shortcut:
            lookup[item.shortcut] = item
    while True:
        print_header(title)
        for item in items:
            shortcut = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {item.key}. {item.label}{shortcut}")
        print("  h. Help")
        print("  0. " + ("Exit system" if top_level else "Back"))
        print("  q. Quit system")
        try:
            choice = read_input("Select an option: ").lower()
        except CancelInput:
            if top_level:
                continue
            return
        if choice in ("0", "back"):
            if top_level:
                raise ExitRequested()
            return
        if choice == "q":
            raise ExitRequested()
        if choice == "h":
            show_help(help_topic)
            continue
        item = lookup.get(choice)
        if item is None:
            print("  ! Invalid option. Please try again.")
            continue
        try:
            item.action()
        except CancelInput:
            print("  Operation cancelled.")
        except ExitRequested:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{title}: {exc}")
            print("  An unexpected error occurred. The details were written to the system log.")
