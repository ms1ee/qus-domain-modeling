"""Shared command-line helpers: menus, prompts with validation, confirmations and tables."""
import getpass

from utils.logger import log_error


class ExitRequested(Exception):
    """Raised when the user ends the program (EOF on input)."""


HELP_INPUT_FORMATS = """
  Student ID : letters and digits only, 1-20 characters, no spaces or symbols.
  Name       : 1-20 characters; Chinese or English letters, digits, spaces, '.', '-', "'".
  Password   : cannot be empty; at most 64 characters; alphanumeric recommended.
  Contact    : optional; phone (digits, +, -, spaces, parentheses) or email address.
  Book ID    : letters, digits and hyphens, 1-30 characters (ISBN recommended).
  Title      : 1-30 characters; Author: 1-20; Category: optional, 1-10; Publisher: optional, 1-30.
  Date       : YYYY-MM-DD, e.g. 2024-09-01.
  Stock      : non-negative whole number.
  Import     : .json (list of records) or .csv (header row); e.g. bookname,bookid,auth,...
  Cancel     : type 'cancel' at most prompts to abort the current operation.
"""

HELP_FUNCTIONS = """
  Register        : create a regular user account (student ID, name, password, contact).
  Login           : sign in; administrators get the admin menu, others the user menu.
  Borrow          : borrow one copy of a book (max 5 books, 30-day loan period).
  Return          : return a borrowed book; reservation queue holders are notified.
  Reserve         : join the queue for a book that is out of stock.
  Search          : fuzzy title search, or exact author/category/publisher/book ID search.
  History         : view currently borrowed items, past returns and reservations.
  User management : (admin) list, view, add, edit, delete users; grant/revoke admin rights.
  Book management : (admin) add, update, delete and list books.
  Statistics      : (admin) totals, low-stock books, circulation ranking and PNG charts.
  Data            : (admin) export users (CSV) and books (JSON); import JSON/CSV; backups.
"""

HELP_SHORTCUTS = """
  Each menu item can be chosen by its number or by its letter shortcut shown in [brackets].
  0 or b : go back to the previous menu (or log out from the top user/admin menu).
  h      : open the help system from any menu.
  Enter  : confirm an empty value where a default is offered (e.g. keep current value).
  cancel : abort a prompt and return to the menu.
"""


def print_header(title):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def read_line(prompt):
    try:
        return input(prompt)
    except EOFError:
        raise ExitRequested()


def pause():
    read_line("  Press Enter to continue...")


def ask(label, validate=None, optional=False):
    """Prompt until a valid value is entered. Returns the stripped text, "" for skipped
    optional fields, or None when the user types 'cancel'."""
    while True:
        text = read_line(f"  {label}: ").strip()
        if text.lower() == "cancel":
            return None
        if not text:
            if optional:
                return ""
            print("    [!] This field is required. Type 'cancel' to abort.")
            continue
        if validate is not None:
            valid, msg = validate(text)
            if not valid:
                print(f"    [!] {msg}")
                continue
        return text


def ask_change(label, current, validate, clearable=False):
    """Prompt for a field change. Returns None to keep, "" to clear, or the new text."""
    hint = "Enter = keep" + (", '-' = clear" if clearable else "")
    while True:
        text = read_line(f"  {label} [{current if current else '-'}] ({hint}): ").strip()
        if text == "":
            return None
        if clearable and text == "-":
            return ""
        valid, msg = validate(text)
        if valid:
            return text
        print(f"    [!] {msg}")


def _read_secret(prompt):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise ExitRequested()
    except Exception:
        return read_line(prompt)


def ask_password(label, validate=None):
    """Prompt for a hidden password, re-asking until it passes validation."""
    while True:
        raw = _read_secret(f"  {label}: ")
        if validate is not None:
            valid, msg = validate(raw)
            if not valid:
                print(f"    [!] {msg}")
                continue
        return raw


def confirm(message):
    answer = read_line(f"  {message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def print_result(success, message):
    prefix = "[OK] " if success else "[X]  "
    print(f"\n  {prefix}{message}")


def _fmt(value):
    return "-" if value is None else str(value)


def print_table(rows, columns):
    """Print rows (list of dicts) using columns [(key, header), ...]."""
    if not rows:
        print("  (no records)")
        return
    headers = [header for _key, header in columns]
    data = [[_fmt(row.get(key))[:40] for key, _header in columns] for row in rows]
    widths = [len(h) for h in headers]
    for line in data:
        for index, cell in enumerate(line):
            widths[index] = max(widths[index], len(cell))
    template = "  " + "  ".join("{:<" + str(width) + "}" for width in widths)
    print(template.format(*headers))
    print("  " + "  ".join("-" * width for width in widths))
    for line in data:
        print(template.format(*line))


def show_help_menu():
    while True:
        print_header("HELP")
        print("  1. Input format instructions  [1]")
        print("  2. Function descriptions      [2]")
        print("  3. Shortcut keys              [3]")
        print("  0. Back                       [b]")
        choice = read_line("Select a help topic: ").strip().lower()
        if choice in ("0", "b", ""):
            return
        if choice in ("1", "2", "3"):
            text = {"1": HELP_INPUT_FORMATS, "2": HELP_FUNCTIONS, "3": HELP_SHORTCUTS}[choice]
            print(text)
            pause()
        else:
            print("  [!] Invalid choice.")


def run_menu(title, options, back_label="Back"):
    """Generic menu loop.

    options: list of (shortcut_letter, label, action). An action may return True to
    close this menu and return to the caller. 0/b goes back; h opens help.
    """
    while True:
        print_header(title)
        for index, (shortcut, label, _action) in enumerate(options, start=1):
            print(f"  {index}. {label}  [{shortcut}]")
        print(f"  0. {back_label}  [b]")
        print("  h. Help  [h]")
        choice = read_line("Select an option: ").strip().lower()
        if choice == "":
            continue
        if choice in ("0", "b"):
            return
        if choice == "h":
            show_help_menu()
            continue
        action = None
        for index, (shortcut, _label, candidate) in enumerate(options, start=1):
            if choice == str(index) or choice == shortcut.lower():
                action = candidate
                break
        if action is None:
            print("  [!] Invalid option. Try again or type 'h' for help.")
            continue
        try:
            result = action()
        except ExitRequested:
            raise
        except KeyboardInterrupt:
            print("\n  [!] Operation cancelled.")
            continue
        except Exception as exc:  # keep the program running on unexpected failures
            log_error("menu_action", f"{title}: {exc}")
            print("  [X] An unexpected error occurred. The operation was cancelled; see logs/system.log.")
            continue
        if result is True:
            return
