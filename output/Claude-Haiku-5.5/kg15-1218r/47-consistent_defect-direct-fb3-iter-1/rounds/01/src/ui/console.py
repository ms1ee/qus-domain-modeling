"""Console input helpers, table output and a reusable multi-level menu framework."""
import getpass
from dataclasses import dataclass
from typing import Callable

from utils.logger import log_error

CANCEL_WORD = "/cancel"


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt."""


class ExitProgram(Exception):
    """Raised to terminate the application."""


def read_input(prompt, validator=None, allow_empty=False):
    """Read a stripped line, re-prompting until the validator accepts it."""
    while True:
        text = input(prompt).strip()
        if text.lower() == CANCEL_WORD:
            raise CancelInput()
        if text == "":
            if allow_empty:
                return ""
            print("This field cannot be empty. Type /cancel to go back.")
            continue
        if validator is not None:
            ok, message = validator(text)
            if not ok:
                print(f"Invalid input: {message}")
                continue
        return text


def read_password(prompt, validator=None, allow_empty=False):
    """Read a password without echo, re-prompting until valid."""
    while True:
        raw = getpass.getpass(prompt)
        if raw == CANCEL_WORD:
            raise CancelInput()
        if raw == "":
            if allow_empty:
                return ""
            print("Password cannot be empty. Type /cancel to go back.")
            continue
        if validator is not None:
            ok, message = validator(raw)
            if not ok:
                print(f"Invalid input: {message}")
                continue
        return raw


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    while True:
        answer = input(f"{message} [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("Please answer y or n.")


def _cell(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as an aligned text table. columns is a list of (key, header) pairs."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, len(_cell(row.get(key))))
        widths.append(min(width, 40))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        line = "  ".join(
            _cell(row.get(key))[:width].ljust(width) for (key, _), width in zip(columns, widths)
        )
        print(line)


@dataclass
class MenuItem:
    """One selectable menu entry. action returns True to close the current menu."""

    key: str
    shortcut: str
    label: str
    action: Callable[[], object]


class Menu:
    """A menu level. Supports number keys, letter shortcuts, '?' for help and '0' for back."""

    def __init__(self, title, items):
        self.title = title
        self.items = items

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut.lower():
                return item
        return None

    def show(self):
        print(f"\n=== {self.title} ===")
        for item in self.items:
            print(f"  [{item.key}] {item.label}  (shortcut: {item.shortcut})")
        if self._find("0") is None:
            print("  [0] Back")
        print("  [?] Help (shows key usage)")

    def run(self):
        while True:
            self.show()
            choice = input("Enter choice: ").strip().lower()
            if choice == "":
                continue
            if choice == "?":
                print("Type an option number or its shortcut letter. 0 goes back. "
                      "Type /cancel at any prompt to cancel the current operation.")
                continue
            item = self._find(choice)
            if item is None:
                if choice in ("0", "back"):
                    return
                print("Invalid option. Please try again.")
                continue
            try:
                result = item.action()
            except CancelInput:
                print("Operation cancelled.")
            except (ExitProgram, EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", repr(exc))
                print("An unexpected error occurred. The operation was not completed.")
            else:
                if result is True:
                    return
