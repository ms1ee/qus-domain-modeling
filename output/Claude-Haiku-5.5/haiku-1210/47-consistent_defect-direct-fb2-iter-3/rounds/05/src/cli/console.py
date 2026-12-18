"""Shared console helpers: prompts with validation, tables, and the multi-level Menu class."""
import getpass

from utils.logger import log_error
from utils.validators import validator

CANCEL_TOKEN = "/c"
BACK_KEY = "b"
HELP_KEY = "?"
TITLE_WIDTH = 64


class OperationCancelled(Exception):
    """Raised when the user types the cancel token at a prompt."""


class ExitApplication(Exception):
    """Raised to leave the whole program."""


class MenuOption:
    def __init__(self, number, shortcut, label, handler):
        self.number = number
        self.shortcut = shortcut
        self.label = label
        self.handler = handler


def print_title(title):
    line = "=" * TITLE_WIDTH
    print(f"\n{line}\n{title.center(TITLE_WIDTH)}\n{line}")


def print_table(rows, columns):
    """Print rows (list of dicts) as a table. columns is a list of (key, header)."""
    if not rows:
        print("  (no records)")
        return

    def cell(row, key):
        value = row.get(key)
        return "" if value is None else str(value)

    widths = {key: max([len(header)] + [len(cell(row, key)) for row in rows]) for key, header in columns}
    header_line = " | ".join(header.ljust(widths[key]) for key, header in columns)
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        print("  " + " | ".join(cell(row, key).ljust(widths[key]) for key, _ in columns))


def show_result(success, message):
    prefix = "[OK] " if success else "[ERROR] "
    print(prefix + message)


def ask_field(label, check, optional=False):
    """Prompt until the input passes check(raw) -> (bool, error).

    Returns the stripped text ("" for a skipped optional field). Raises OperationCancelled on /c.
    """
    hint = " (Enter to skip)" if optional else ""
    while True:
        raw = input(f"{label}{hint} [{CANCEL_TOKEN} to cancel]: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            raise OperationCancelled()
        if not raw and optional:
            return ""
        valid, error = check(raw)
        if valid:
            return raw
        print(f"  Invalid input: {error}")


def ask_new_password(label="New password"):
    """Prompt for a new password twice with validation. Returns the password."""
    while True:
        first = read_password(f"{label} (6-40 characters, {CANCEL_TOKEN} to cancel): ")
        if first.strip().lower() == CANCEL_TOKEN:
            raise OperationCancelled()
        valid, error = validator.validate_password(first)
        if not valid:
            print(f"  Invalid input: {error}")
            continue
        second = read_password("Confirm password: ")
        if second != first:
            print("  Passwords do not match. Please try again.")
            continue
        return first


def read_password(prompt):
    try:
        return getpass.getpass(prompt)
    except Exception:
        return input(prompt)


def confirm(message):
    answer = input(f"{message} Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer == "yes"


def wait_for_enter():
    input("\nPress Enter to continue...")


class Menu:
    """A numbered/shortcut menu. Enter the number or the letter in brackets.

    'b' goes back to the previous menu, '?' shows shortcut keys.
    """

    def __init__(self, title, options, root=False):
        self.title = title
        self.options = options
        self.root = root

    def display(self):
        print_title(self.title)
        for option in self.options:
            print(f"  {option.number:>2}. {option.label:<38} [{option.shortcut}]")
        back_text = "Already at the main menu" if self.root else "Back to previous menu"
        print(f"\n  [{BACK_KEY}] {back_text}    [{HELP_KEY}] Shortcut keys")

    def _find(self, key):
        for option in self.options:
            if key == option.number or key == option.shortcut:
                return option
        return None

    @staticmethod
    def _show_shortcuts():
        print("\nShortcut keys:")
        print("  Enter the option number or the letter shown in brackets.")
        print(f"  {BACK_KEY} = back to the previous menu")
        print(f"  {HELP_KEY} = show this list")
        print(f"  {CANCEL_TOKEN} = cancel the current input at any prompt")

    def run(self):
        while True:
            self.display()
            try:
                choice = input("Select an option: ").strip().lower()
            except EOFError:
                raise ExitApplication()
            if choice == BACK_KEY:
                if self.root:
                    print("You are already at the main menu. Use option 'x' to exit.")
                    continue
                return
            if choice == HELP_KEY:
                self._show_shortcuts()
                continue
            if not choice:
                continue
            option = self._find(choice)
            if option is None:
                print("Invalid option. Please try again.")
                continue
            self._execute(option)

    def _execute(self, option):
        try:
            option.handler()
        except OperationCancelled:
            print("Operation cancelled.")
        except ExitApplication:
            raise
        except EOFError:
            raise ExitApplication()
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{self.title}: {exc!r}")
            print("An unexpected error occurred. The operation was cancelled; the system is still running.")
