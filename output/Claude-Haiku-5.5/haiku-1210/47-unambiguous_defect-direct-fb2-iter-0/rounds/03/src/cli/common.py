"""Shared command-line helpers: prompts, confirmations, menus, tables and help text."""
import getpass
from dataclasses import dataclass
from typing import Callable, Optional

from utils.validators import validator

CANCEL_TOKEN = "/"
LOGOUT = "logout"
EXIT = "exit"

HELP_INPUT = """
Input format instructions
  Student ID : 3-10 letters or digits (e.g. 2024001, admin)
  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -
  Password   : 6-32 characters; typing is hidden
  Contact    : optional, up to 30 characters (phone number or e-mail)
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended); must be unique
  Title      : 1-30 characters        Author : 1-20 characters
  Category   : optional, up to 10 characters
  Publisher  : optional, up to 30 characters
  Date       : YYYY-MM-DD (e.g. 2023-09-01); optional for publication date
  Stock      : a whole number, 0 or greater
  Type / at any prompt to cancel the current operation.
"""

HELP_FUNCTIONS = """
Function descriptions
  Regular users : borrow, return, reserve, search books, personal history, book status.
                  Borrow limit: 3 books. Loan period: 30 days.
  Administrators: user management (add, view, update, delete, change role),
                  book management (add, update, delete, search, status, list),
                  circulation management (borrow/return/reserve for a user, loans, queues),
                  system statistics and charts (PNG files in data/charts),
                  data import/export (JSON and CSV), backup and restore.
                  Borrow limit: 10 books.
  Reservations  : when no copy is free, reserve a book to join its queue.
                  The next reader in the queue is notified when a copy is returned.
  Stock         : 'Available' copies drop when a book is borrowed and rise when returned.
"""

HELP_SHORTCUTS = """
Shortcut keys
  Type the menu number or the letter shown in brackets, then press Enter.
  h  open help from any menu
  0  go back to the previous menu (or log out / exit from the top level)
  /  cancel the current input prompt
  Ctrl+C or end of input exits the program safely.
"""

HELP_TOPICS = (
    ("1", "Input format instructions", HELP_INPUT),
    ("2", "Function descriptions", HELP_FUNCTIONS),
    ("3", "Shortcut keys", HELP_SHORTCUTS),
)


class MenuExit(Exception):
    """Raised when input is closed or the user interrupts the program."""


@dataclass
class MenuItem:
    number: str
    shortcut: str
    label: str
    action: Callable[[], Optional[str]]


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise MenuExit()


def ask_secret(prompt):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise MenuExit()


def ask_valid(prompt, check, optional=False):
    """Prompt until check(value) passes. Returns the value, '' for skipped optional input, or None if cancelled."""
    label = prompt.rstrip(": ").rstrip()
    while True:
        raw = ask(f"{label} [/ to cancel]: ")
        if raw == CANCEL_TOKEN:
            return None
        if raw == "" and optional:
            return ""
        ok, message = check(raw)
        if ok:
            return raw
        print(f"  Invalid input: {message}")


def ask_new_password():
    """Prompt for a new password twice. Returns the password or None if cancelled."""
    while True:
        first = ask_secret("New password (6-32 characters) [/ to cancel]: ")
        if first == CANCEL_TOKEN:
            return None
        ok, message = validator.validate_password(first)
        if not ok:
            print(f"  Invalid input: {message}")
            continue
        second = ask_secret("Confirm password: ")
        if second != first:
            print("  Passwords do not match. Please try again.")
            continue
        return first


def confirm(message):
    answer = ask(f"{message} Type 'yes' to confirm, anything else to cancel: ").lower()
    return answer in ("y", "yes")


def pause():
    ask("\nPress Enter to continue...")


def show_result(ok, message):
    status = "SUCCESS" if ok else "FAILED"
    print(f"\n[{status}] {message}")


def print_header(title):
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    str_rows = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in str_rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    row_format = "  " + " | ".join(f"{{:<{width}}}" for width in widths)
    print(row_format.format(*[str(h) for h in headers]))
    print("  " + "-+-".join("-" * width for width in widths))
    for row in str_rows:
        print(row_format.format(*row))


def _find_item(items, choice):
    for item in items:
        if choice == item.number or choice == item.shortcut.lower():
            return item
    return None


def show_help_menu():
    while True:
        print_header("HELP")
        for key, title, _ in HELP_TOPICS:
            print(f"  {key}. {title}")
        print("  0. Back")
        choice = ask("\nSelect a help topic: ")
        if choice in ("", "0"):
            return
        matched = [text for key, _, text in HELP_TOPICS if key == choice]
        if matched:
            print(matched[0])
            pause()
        else:
            print("  Unknown option.")


def run_menu(title, items, exit_label="Back"):
    """Show a menu and dispatch the chosen item.

    Returns None when 0 is chosen, or LOGOUT / EXIT when an item requests it.
    """
    while True:
        print_header(title)
        for item in items:
            print(f"  {item.number:>2}. {item.label:<38} [{item.shortcut}]")
        print("   h. Help                                        [h]")
        print(f"   0. {exit_label}")
        choice = ask("\nSelect an option: ").lower()
        if not choice:
            continue
        if choice == "h":
            show_help_menu()
            continue
        if choice == "0":
            return None
        item = _find_item(items, choice)
        if item is None:
            print("  Unknown option. Enter a number, a shortcut key, h or 0.")
            continue
        result = item.action()
        if isinstance(result, str) and result in (LOGOUT, EXIT):
            return result
