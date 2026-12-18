"""Shared CLI helpers: prompts, validated input, tables, multi-level menus and help."""
import getpass

from utils.logger import log_error
from utils.validators import validator


class MenuExit(Exception):
    """Raised when the user chooses to quit the program."""


HELP_FORMATS = """
Input format instructions
  Student ID : 1-20 letters or digits, no spaces or symbols (e.g. S2024001).
  Name       : 1-20 characters, Chinese or English letters, spaces and dots.
  Password   : 6-40 characters. Stored only as an MD5 hash.
  Contact    : optional phone number (digits, + - ( ) spaces) or email, max 30 characters.
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, max 10 characters.   Publisher: optional, max 30 characters.
  Dates      : YYYY-MM-DD (e.g. 2024-03-15); must be a real calendar date.
  Quantities : non-negative whole numbers.
  Files      : .json or .csv for import and export.
"""

HELP_FUNCTIONS = """
Function descriptions
  Borrow      : borrow a copy of a book (no login needed). Max 5 books for readers,
                10 for administrators; at most 2 copies of the same title.
  Return      : return a borrowed copy; stock is restored and the reservation queue
                is notified.
  Reserve     : join the queue for a book that is out of stock.
  Search      : fuzzy title search and exact author / category / ID / publisher search.
  Book status : details, current loans and reservation queue of one book.
  History     : your current loans, reservations and past returns.
  Admin areas : user management, book management, circulation, statistics and charts,
                data import/export, backup and recovery.
Loans last 30 days; loans past that date are shown as overdue.
"""

HELP_SHORTCUTS = """
Shortcut keys
  Every menu option can be selected by its number or its shortcut letter.
  0 : back to the previous menu (or exit from the main menu)
  h : show help
  q : quit the program immediately
  Press Ctrl+C at any time to interrupt the program safely.
"""


def prompt(message=""):
    try:
        return input(message).strip()
    except EOFError:
        raise MenuExit()


def read_password(message="Password: "):
    try:
        return getpass.getpass(message)
    except EOFError:
        raise MenuExit()


def print_header(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def show_result(ok, msg):
    print(f"  [OK] {msg}" if ok else f"  [!] {msg}")


def ask_valid(label, check, default=None):
    """Prompt until check(value) passes. '0' cancels and returns None."""
    hint = f" [Enter for {default}]" if default else ""
    while True:
        value = prompt(f"{label}{hint} (0 to cancel): ")
        if value == "0":
            return None
        if value == "" and default:
            return default
        ok, msg = check(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def ask_password(label="Password"):
    """Prompt for a valid password. '0' cancels and returns None."""
    while True:
        value = read_password(f"{label} (6-40 characters, 0 to cancel): ")
        if value == "0":
            return None
        ok, msg = validator.validate_password(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def confirm(message):
    return prompt(f"{message} [y/N]: ").lower() in ("y", "yes")


def format_value(value):
    if value is None or value == "":
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, header in columns:
        width = max([len(header)] + [len(format_value(row.get(key))) for row in rows])
        widths.append(min(width, 40))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        cells = []
        for (key, _), width in zip(columns, widths):
            text = format_value(row.get(key))
            if len(text) > width:
                text = text[:width - 3] + "..." if width > 3 else text[:width]
            cells.append(text.ljust(width))
        print("  " + "  ".join(cells).rstrip())


def show_help_menu():
    run_menu("Help", [
        ("f", "Input format instructions", lambda: print(HELP_FORMATS)),
        ("d", "Function descriptions", lambda: print(HELP_FUNCTIONS)),
        ("k", "Shortcut keys", lambda: print(HELP_SHORTCUTS)),
    ])


def run_menu(title, items, back_label="Back"):
    """Run a menu loop.

    items: list of (shortcut_letter, label, handler). Handlers take no arguments.
    Returns when the user chooses back (0). Raises MenuExit on quit.
    """
    while True:
        print_header(title)
        for index, (shortcut, label, _handler) in enumerate(items, start=1):
            print(f"  [{index}] {label}  (shortcut: {shortcut})")
        print(f"  [0] {back_label}   [h] Help   [q] Quit")
        choice = prompt("Select an option: ").lower()
        if choice in ("0", "back"):
            return
        if choice == "q":
            raise MenuExit()
        if choice == "h":
            show_help_menu()
            continue
        matched = None
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(items):
                matched = items[index]
        else:
            for item in items:
                if item[0] == choice:
                    matched = item
                    break
        if matched is None:
            print("  [!] Invalid option. Enter a number, a shortcut letter, 0, h or q.")
            continue
        handler = matched[2]
        if handler is None:
            continue
        try:
            handler()
        except MenuExit:
            raise
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            log_error("menu_action", f"{title}: {exc}")
            print("  [error] The operation could not be completed. Please try again.")
