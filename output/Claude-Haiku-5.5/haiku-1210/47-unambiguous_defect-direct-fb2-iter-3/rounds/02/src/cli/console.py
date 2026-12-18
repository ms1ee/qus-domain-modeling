"""Console helpers: validated prompts, menus with shortcut keys, tables and help text."""
import getpass
from dataclasses import dataclass
from typing import Callable, Optional

from utils.logger import log_error

CANCEL_WORD = "cancel"
MAX_CELL_WIDTH = 30


@dataclass
class MenuOption:
    """One entry in a menu. The action may return True to leave the menu stack."""

    label: str
    action: Callable[[], Optional[bool]]
    shortcut: str = ""


def read_input(prompt_text):
    """Read a stripped line. Exits cleanly when the input stream is closed."""
    try:
        return input(prompt_text).strip()
    except EOFError:
        print("\nInput stream closed. Exiting the system.")
        raise SystemExit(0)


def read_secret(prompt_text):
    """Read a password without echo (falls back to plain input when no terminal is available)."""
    try:
        return getpass.getpass(prompt_text)
    except EOFError:
        print("\nInput stream closed. Exiting the system.")
        raise SystemExit(0)
    except Exception:
        return read_input(prompt_text)


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_error(message):
    print(f"  [!] {message}")


def print_success(message):
    print(f"  [OK] {message}")


def ask_valid(label, validate_fn, allow_empty=False):
    """Prompt until the value passes validate_fn.

    Returns the value, '' for skipped optional input, or None if the user typed 'cancel'.
    """
    while True:
        value = read_input(f"{label}: ")
        if value.lower() == CANCEL_WORD:
            return None
        if value == "" and allow_empty:
            return ""
        ok, message = validate_fn(value)
        if ok:
            return value
        print_error(f"{message} (type 'cancel' to abort)")


def ask_yes_no(question):
    answer = read_input(f"{question} (y/n): ").lower()
    return answer in ("y", "yes")


def confirm(question):
    """Ask for an explicit yes before a critical operation."""
    return ask_yes_no(f"  CONFIRM: {question}")


def pause():
    read_input("Press Enter to continue...")


def _cell(value):
    text = "" if value is None else str(value)
    return text if len(text) <= MAX_CELL_WIDTH else text[: MAX_CELL_WIDTH - 3] + "..."


def print_table(rows, columns):
    """Print dict rows as a fixed-width table with the given column names."""
    if not rows:
        print("  (no records)")
        return
    cells = [[_cell(row.get(column)) for column in columns] for row in rows]
    widths = [len(column) for column in columns]
    for line in cells:
        for index, text in enumerate(line):
            widths[index] = max(widths[index], len(text))
    header = " | ".join(column.ljust(widths[index]) for index, column in enumerate(columns))
    print("  " + header)
    print("  " + "-" * len(header))
    for line in cells:
        print("  " + " | ".join(text.ljust(widths[index]) for index, text in enumerate(line)))


HELP_TOPICS = {
    "input": """
Input format instructions:
  - Student ID : 4-10 letters or digits (e.g. 2024001, admin). No special characters.
  - Name       : 1-20 characters, Chinese or English letters, spaces, . ' - allowed.
  - Password   : 6-20 characters, no spaces. Letters and digits recommended.
  - Contact    : optional; phone number (digits, + - spaces) or email address (max 30).
  - Book ID    : 1-30 letters, digits or hyphens (ISBN recommended). Must be unique.
  - Title      : 1-30 characters.   Author: 1-20 characters.
  - Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  - Dates      : YYYY-MM-DD (real calendar dates only).
  - Quantities : whole numbers, zero or greater.
  - File paths : use a .json or .csv extension for import/export.
  - Type 'cancel' at most prompts to abort the current operation.
""",
    "functions": """
Function descriptions:
  - Borrow     : borrow a book if you are registered, have stock and are under your limit
                 (regular users: 3 books, administrators: 5 books). Loan period: 30 days.
  - Return     : return a book you currently have on loan. Stock is restored and the
                 reservation queue is advanced.
  - Reserve    : when a book is out of stock, join its reservation queue; you receive a queue number.
  - Query      : search books (title fuzzy, author/category/publisher/ID exact), view book status,
                 and view your borrowing records.
  - User mgmt  : (administrator) list, view, register, update, change permissions and delete users.
  - Book mgmt  : (administrator) add, update, delete and list books.
  - Circulation: (administrator) view active loans, reservation queues and act for a user.
  - Statistics : (administrator) totals, low-stock list (< 3 copies), circulation frequency, charts.
  - Data       : (administrator) backup, restore, import and export of users and books.
""",
    "shortcuts": """
Shortcut keys:
  - Type a menu number, or the letter shown in brackets, then press Enter.
  - 0 : back to the previous menu (or log out from a role menu, exit from the main menu).
  - h : open help from any menu.
  - Ctrl+C : stop the program safely at any time.
  - 'cancel' : abort the current form.
""",
}


def show_help_menu():
    """Display help topics: input formats, function descriptions and shortcut keys."""
    topics = {"1": "input", "2": "functions", "3": "shortcuts"}
    while True:
        print_header("Help")
        print("  [1] Input format instructions")
        print("  [2] Function descriptions")
        print("  [3] Shortcut keys")
        print("  [0] Back")
        choice = read_input("Select: ")
        if choice == "0":
            return
        if choice in topics:
            print(HELP_TOPICS[topics[choice]])
            pause()
        else:
            print_error("Invalid option.")


def show_menu(title, options, back_label="Back"):
    """Run a menu loop. Returns True if an option requested leaving the whole stack."""
    while True:
        print_header(title)
        for index, option in enumerate(options, start=1):
            hint = f" ({option.shortcut})" if option.shortcut else ""
            print(f"  [{index}] {option.label}{hint}")
        print(f"  [0] {back_label}    [h] Help")
        choice = read_input("Select: ").lower()
        if choice == "0":
            return None
        if choice == "h":
            show_help_menu()
            continue
        selected = None
        if choice.isdigit():
            number = int(choice)
            if 1 <= number <= len(options):
                selected = options[number - 1]
        else:
            for option in options:
                if option.shortcut and option.shortcut == choice:
                    selected = option
                    break
        if selected is None:
            print_error("Invalid option. Enter a number, a shortcut letter, 'h' for help or '0' to go back.")
            continue
        try:
            leave = selected.action()
        except Exception as exc:
            log_error("menu_action", f"{selected.label}: {exc!r}")
            print_error("An unexpected error occurred. The operation was cancelled; the system is still running.")
            leave = False
        if leave:
            return True
