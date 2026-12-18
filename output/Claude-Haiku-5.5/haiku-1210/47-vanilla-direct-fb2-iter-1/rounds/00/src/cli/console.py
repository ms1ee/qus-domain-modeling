"""Shared console helpers: prompts with validation, tables, messages and a menu engine."""
import getpass

from utils.database import DatabaseError
from utils.logger import log_error

CANCEL_WORDS = ("/back", "/cancel")
DB_ERROR_TEXT = "A database error occurred. Please try again later."
LINE = "=" * 64


def prompt(message=""):
    return input(message).strip()


def print_header(title):
    print(LINE)
    print(f" {title}")
    print(LINE)


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def show_result(result):
    """Print a (success, message) tuple and return success."""
    ok, message = result[0], result[1]
    if ok:
        print_success(message)
    else:
        print_error(message)
    return ok


def ask(label, validator_fn=None, optional=False):
    """Prompt until the input passes validator_fn. Returns the text, or None if cancelled."""
    while True:
        value = prompt(f"{label} (/back to cancel): ")
        if value.lower() in CANCEL_WORDS:
            return None
        if value == "" and optional:
            return ""
        if validator_fn is None:
            if value:
                return value
            print_error("Input cannot be empty.")
            continue
        ok, error = validator_fn(value)
        if ok:
            return value
        print_error(error)


def ask_password(label, validator_fn=None):
    """Hidden password prompt with optional validation. Returns None if cancelled."""
    while True:
        value = getpass.getpass(f"{label} (/back to cancel): ")
        if value.lower() in CANCEL_WORDS:
            return None
        if validator_fn is None:
            if value:
                return value
            print_error("Password cannot be empty.")
            continue
        ok, error = validator_fn(value)
        if ok:
            return value
        print_error(error)


def confirm(question):
    answer = prompt(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_table(headers, rows):
    if not rows:
        print_info("No records found.")
        return
    texts = [["-" if value is None or value == "" else str(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in texts:
        for index, cell in enumerate(row[: len(widths)]):
            widths[index] = max(widths[index], len(cell))
    fmt = "  ".join("{:<" + str(width) + "}" for width in widths)
    print(fmt.format(*[str(h) for h in headers]))
    print("  ".join("-" * width for width in widths))
    for row in texts:
        print(fmt.format(*row[: len(widths)]))


def pause():
    prompt("Press Enter to continue...")


class MenuItem:
    """A selectable menu entry. action=None means 'back' (leave this menu)."""

    def __init__(self, key, shortcut, label, action=None):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


class Menu:
    """Generic menu loop. An action returning True exits the menu (used for logout/exit)."""

    def __init__(self, title, items):
        self.title = title
        self.items = items

    def show(self):
        print()
        print_header(self.title)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<40} (shortcut: {item.shortcut})")
        print(LINE)

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut:
                return item
        return None

    def run(self):
        while True:
            self.show()
            choice = prompt("Select an option: ").lower()
            if choice == "":
                continue
            item = self._find(choice)
            if item is None:
                print_error(f"Invalid option '{choice}'. Use a number or a shortcut shown above.")
                continue
            if item.action is None:
                return
            result = None
            try:
                result = item.action()
            except DatabaseError as exc:
                print_error(DB_ERROR_TEXT)
                log_error("MENU", str(exc))
            except Exception as exc:  # keep the program running on unexpected errors
                print_error("An unexpected error occurred. The operation was cancelled.")
                log_error("MENU", f"{type(exc).__name__}: {exc}")
            if result is True:
                return
            pause()
