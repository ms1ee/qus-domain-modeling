"""Shared command-line helpers: menus, input prompts, confirmations, tables and help text."""
import getpass

from utils.logger import log_error


class ExitApplication(Exception):
    """Raised to terminate the program gracefully."""


class CancelAction(Exception):
    """Raised when the user cancels the current operation."""


HELP_TEXT = {
    "general": """General help:
  - Choose an option by typing its number or the shortcut letter shown in brackets.
  - Type 0 or b to go back to the previous menu.
  - Type h at any menu to show help for that menu.
  - Type 'cancel' at any input prompt to abort the current operation.""",
    "input": """Input format instructions:
  - Student ID: letters and digits only, 1-20 characters.
  - Name: 1-20 characters; letters, digits, spaces, dots, apostrophes and hyphens (Chinese allowed).
  - Password: required, up to 64 characters; stored only as an MD5 hash.
  - Contact: optional phone number or e-mail address, up to 30 characters.
  - Book ID: 1-30 characters; letters, digits, hyphens and underscores (ISBN recommended).
  - Book title: 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.
  - Dates: YYYY-MM-DD (for example 2024-03-15).
  - Stock quantity: a non-negative whole number.
  - Import files: JSON (a list of records) or CSV (with a header row).
  - When editing, press Enter to keep a value; type '-' to clear an optional field.""",
    "functions": """Function descriptions:
  - Borrow: borrow a book if stock is available; you may hold up to 5 books; loan period is 30 days.
  - Return: return a borrowed book; stock is restored and the reservation queue is notified.
  - Reserve: when a book is out of stock, join its first-come, first-served reservation queue.
  - Cancel reservation: leave the reservation queue.
  - Query books: fuzzy title search, exact author/book ID search, category, and publisher filters.
  - Administrators also manage users and books, handle circulation, view statistics and charts,
    import/export data, and back up or restore the database.""",
    "shortcuts": """Shortcut keys:
  - Number or letter in brackets: choose an option.
  - 0 or b: return to the previous menu (Logout at the top-level user/admin menu).
  - h: show help for the current menu.
  - Critical actions (deletion, restore, exit) require typing 'yes' to confirm.""",
}


def show_help(topic="general"):
    """Print help text for the given topic."""
    print()
    print(HELP_TEXT.get(topic, HELP_TEXT["general"]))


def read_input(prompt):
    """Read a line of input; end-of-input or Ctrl+C exits the application gracefully."""
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def print_header(title):
    line = "=" * 60
    print(f"\n{line}\n{title.center(60)}\n{line}")


def ask_text(prompt, check=None, optional=False, max_length=200):
    """Prompt until a valid value is entered. Raises CancelAction on 'cancel'."""
    while True:
        suffix = " (optional)" if optional else ""
        raw = read_input(f"{prompt}{suffix} (or 'cancel'): ").strip()
        if raw.lower() == "cancel":
            raise CancelAction()
        if raw == "":
            if optional:
                return ""
            print("This field cannot be empty. Enter a value or 'cancel'.")
            continue
        if len(raw) > max_length:
            print(f"Input is too long (maximum {max_length} characters).")
            continue
        if check is not None:
            ok, message = check(raw)
            if not ok:
                print(f"Invalid input: {message}")
                continue
        return raw


def ask_password(prompt):
    """Read a password without echoing it."""
    try:
        return getpass.getpass(f"{prompt}: ")
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def confirm(message):
    """Ask the user to type 'yes' to confirm a critical action."""
    answer = read_input(f"{message} Type 'yes' to confirm: ").strip().lower()
    return answer == "yes"


def _cell(value):
    return "-" if value is None or value == "" else str(value)


def _fit(text, width):
    if len(text) > width:
        text = text[:width - 1] + "~"
    return text.ljust(width)


def print_table(rows, columns, max_width=28):
    """Print a list of dict rows as a simple aligned table."""
    if not rows:
        print("  (no records)")
        return
    table = [[_cell(row.get(column)) for column in columns] for row in rows]
    widths = []
    for index, column in enumerate(columns):
        width = max([len(column)] + [len(line[index]) for line in table])
        widths.append(min(width, max_width))
    header = "  " + " | ".join(_fit(column, widths[i]) for i, column in enumerate(columns))
    print(header)
    print("  " + "-" * (len(header) - 2))
    for line in table:
        print("  " + " | ".join(_fit(text, widths[i]) for i, text in enumerate(line)))


def run_menu(title, items, allow_back=True, back_label="Back to previous menu", help_topic="shortcuts"):
    """Run a menu loop. items: list of (shortcut, label, handler)."""
    while True:
        print_header(title)
        for number, (shortcut, label, _) in enumerate(items, 1):
            print(f"  {number}. [{shortcut}] {label}")
        if allow_back:
            print(f"  0. [b] {back_label}")
        print("  h. Help for this menu")
        choice = read_input("Choose an option: ").strip().lower()
        if choice == "h":
            show_help(help_topic)
            continue
        if allow_back and choice in ("0", "b"):
            return
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(items):
                selected = items[index - 1]
        else:
            for item in items:
                if item[0] == choice:
                    selected = item
                    break
        if selected is None:
            print("Invalid option. Enter a number, a shortcut key, or 'h' for help.")
            continue
        try:
            selected[2]()
        except CancelAction:
            print("Operation cancelled.")
        except ExitApplication:
            raise
        except Exception as exc:
            log_error("menu", f"{type(exc).__name__}: {exc}")
            print("An unexpected error occurred. The operation was not completed; please try again.")
