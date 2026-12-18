"""Console helpers: printing, validated prompts, confirmations, tables and the Menu class."""
import getpass

from utils.logger import log_error
from utils.validators import validator

CANCEL_COMMAND = "/cancel"


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def print_cancelled():
    print_info("Operation cancelled.")


def pause():
    input("\nPress Enter to continue...")


def ask(prompt, check=None, optional=False):
    """Prompt until a valid value is entered.

    Returns the stripped string, "" for a skipped optional field, or None when the user
    types /cancel.
    """
    hint = " (optional, press Enter to skip)" if optional else ""
    while True:
        raw = input(f"{prompt}{hint}: ").strip()
        if raw.lower() == CANCEL_COMMAND:
            return None
        if raw == "":
            if optional:
                return ""
            print_error("This field cannot be empty. Type /cancel to abort.")
            continue
        if check is None:
            return raw
        valid, message = check(raw)
        if valid:
            return raw
        print_error(message)


def ask_password(prompt, confirm=False):
    """Prompt for a new password (hidden input) that satisfies the password rules.

    Returns the password, or None when the user types /cancel.
    """
    while True:
        raw = getpass.getpass(f"{prompt}: ")
        if raw.strip().lower() == CANCEL_COMMAND:
            return None
        valid, message = validator.validate_password(raw)
        if not valid:
            print_error(message)
            continue
        if confirm:
            again = getpass.getpass("Confirm password: ")
            if again != raw:
                print_error("The passwords do not match. Please try again.")
                continue
        return raw


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (key, title) pairs."""
    if not rows:
        print_info("No records found.")
        return
    headers = [title for _, title in columns]
    widths = [len(header) for header in headers]
    table = []
    for row in rows:
        cells = []
        for index, (key, _) in enumerate(columns):
            value = "" if row.get(key) is None else str(row.get(key))
            if len(value) > 32:
                value = value[:29] + "..."
            cells.append(value)
            widths[index] = max(widths[index], len(value))
        table.append(cells)
    print(" | ".join(header.ljust(width) for header, width in zip(headers, widths)))
    print("-+-".join("-" * width for width in widths))
    for cells in table:
        print(" | ".join(cell.ljust(width) for cell, width in zip(cells, widths)))


class MenuItem:
    """A selectable menu entry with a numeric index, a shortcut letter and a handler."""

    def __init__(self, label, shortcut, handler):
        self.label = label
        self.shortcut = shortcut.lower()
        self.handler = handler


class Menu:
    """A command-line menu. Returns 'back' or 'exit' when it is closed."""

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def _render(self):
        print_header(self.title)
        for index, item in enumerate(self.items, start=1):
            print(f"  [{index}] {item.label:<34} (shortcut: {item.shortcut})")
        print(f"  [0] {self.back_label:<34} (shortcut: q)")
        print("  Type ? for help on shortcuts. Type /cancel at any prompt to abort.")

    def _find(self, choice):
        for index, item in enumerate(self.items, start=1):
            if choice == str(index) or choice == item.shortcut:
                return item
        return None

    def show(self):
        while True:
            self._render()
            try:
                choice = input("Select an option: ").strip().lower()
            except EOFError:
                return "exit"
            if choice == "":
                continue
            if choice == "?":
                print_info("Enter the item number or the shortcut letter shown in parentheses.")
                continue
            if choice in ("0", "q"):
                return "back"
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Please choose a number or shortcut shown in the menu.")
                continue
            try:
                result = item.handler()
            except (KeyboardInterrupt, EOFError):
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error("MENU", f"{self.title}: {exc}")
                print_error("An unexpected error occurred. The operation was cancelled.")
                continue
            if result == "exit":
                return "exit"
