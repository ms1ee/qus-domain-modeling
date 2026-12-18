"""Shared command-line helpers: menus, prompts, validation loops and tables."""
import getpass
import os

from services.auth_service import auth_service
from utils.logger import log_error

MENU_WIDTH = 64


class ExitProgram(Exception):
    """Raised to terminate the application from any menu."""


HELP_TOPICS = {
    "main": (
        "MAIN MENU\n"
        "  1 Log in with an existing account (administrator or regular user).\n"
        "  2 Register a new regular user account.\n"
        "  3 View system information and database status.\n"
        "  4 Help information.\n"
        "  5 Exit the system."
    ),
    "input": (
        "INPUT FORMAT INSTRUCTIONS\n"
        "  Student ID : 4-10 letters or digits, no spaces or symbols.\n"
        "  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -\n"
        "  Password   : 6-32 characters, no spaces (stored as MD5 hash).\n"
        "  Contact    : optional; phone number (digits, + and -) or e-mail address.\n"
        "  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).\n"
        "  Title      : 1-30 characters.  Author: 1-20 characters.\n"
        "  Category   : optional, up to 10 characters.  Publisher: optional, up to 30.\n"
        "  Date       : YYYY-MM-DD (e.g. 2024-05-31), must be a real calendar date.\n"
        "  Stock      : non-negative whole number.\n"
        "  Files      : .json or .csv paths for import/export."
    ),
    "functions": (
        "FUNCTION DESCRIPTIONS\n"
        "  Regular users: borrow (max 5 books), return, reserve (queue when out of stock),\n"
        "    cancel reservation, search books, circulation history, book status.\n"
        "  Administrators: user management (CRUD, roles), book management (add, update,\n"
        "    delete with confirmation, search, import/export), circulation management,\n"
        "    system statistics and charts (PNG in data/charts), data export/import and\n"
        "    backup/restore (data/backup), plus all regular user functions.\n"
        "  Loans last 30 days; overdue loans are flagged in history and circulation lists."
    ),
    "shortcuts": (
        "SHORTCUT KEYS\n"
        "  1-9   choose the numbered option\n"
        "  h     show help\n"
        "  0 / b go back to the previous menu (or log out / exit from the main menu)\n"
        "  x     exit the system from any menu\n"
        "  At any input prompt, type 0 to cancel the current action."
    ),
}


def print_header(title):
    print()
    print("=" * MENU_WIDTH)
    print(title.center(MENU_WIDTH))
    print("=" * MENU_WIDTH)


def show_help(topic=None):
    topics = [topic] if topic in HELP_TOPICS else list(HELP_TOPICS)
    print_header("HELP")
    for name in topics:
        print(HELP_TOPICS[name])
        print()


def read_input(prompt, secret=False):
    try:
        if secret:
            return getpass.getpass(prompt)
        return input(prompt).strip()
    except EOFError:
        raise ExitProgram()


def read_valid(prompt, validate_fn, optional=False, secret=False):
    """Prompt until validate_fn passes. Returns None when cancelled with 0."""
    while True:
        value = read_input(prompt, secret=secret)
        if value == "0":
            return None
        if optional and value == "":
            return ""
        ok, msg = validate_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {msg} (type 0 to cancel)")


def confirm(message):
    return read_input(f"{message} [y/N]: ").lower() in ("y", "yes")


def pause():
    read_input("Press Enter to continue...")


def clean_path(value):
    return str(value or "").strip().strip('"').strip("'")


def validate_existing_file(value):
    path = clean_path(value)
    if not path:
        return False, "Path cannot be empty."
    if not os.path.isfile(path):
        return False, "File not found."
    return True, ""


def print_rows(rows, columns):
    """Print dict rows as a table. columns: list of (key, title, width)."""
    if not rows:
        print("  (no records)")
        return
    header = " | ".join(title.ljust(width) for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "-" if value in (None, "") else str(value)
            if len(text) > width:
                text = text[:max(width - 2, 1)] + ".."
            cells.append(text.ljust(width))
        print("  " + " | ".join(cells))
    print(f"  Total: {len(rows)} record(s)")


def ensure_logged_in(admin=False):
    user = auth_service.current_user
    if user is None:
        print("You must log in first.")
        return False
    if admin and not user.is_admin_user:
        print("Permission denied: this function is for administrators only.")
        return False
    return True


def run_menu(title, options, back_label="Back", help_topic="functions"):
    """Generic numbered menu loop. options: list of (key, label, handler)."""
    while True:
        print_header(title)
        for key, label, _ in options:
            print(f"  [{key}] {label}")
        print(f"  [h] Help    [0/b] {back_label}    [x] Exit system")
        choice = read_input("Select an option: ").lower()
        if choice in ("0", "b"):
            return
        if choice == "h":
            show_help(help_topic)
            continue
        if choice == "x":
            raise ExitProgram()
        handler = next((h for k, _, h in options if k.lower() == choice), None)
        if handler is None:
            print("  Invalid option. Please try again (or press h for help).")
            continue
        try:
            handler()
        except (ExitProgram, KeyboardInterrupt):
            raise
        except Exception as exc:
            log_error("menu", repr(exc))
            print("  An unexpected error occurred; the operation was cancelled. See logs/system.log.")
        pause()
