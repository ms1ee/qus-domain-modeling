"""Shared command-line helpers: input with validation, confirmation, tables and menus."""
import getpass
from dataclasses import dataclass
from typing import Callable, List, Optional

from utils.logger import log_error
from utils.validators import MAX_INPUT_LENGTH


class ExitRequested(Exception):
    """Raised to leave the program cleanly."""


class CancelAction(Exception):
    """Raised when the user types /cancel at a prompt; the current action is aborted."""


def read_line(prompt=""):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def ask(prompt, validate=None, optional=False):
    """Prompt until a valid value is entered. Returns '' for skipped optional fields."""
    while True:
        value = read_line(f"{prompt} (/cancel to abort): ")
        if value.lower() == "/cancel":
            raise CancelAction()
        if len(value) > MAX_INPUT_LENGTH:
            print("Error: input is too long.")
            continue
        if not value:
            if optional:
                return ""
            print("Error: input cannot be empty.")
            continue
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"Error: {message}")
                continue
        return value


def ask_secret(prompt, validate=None, optional=False):
    """Prompt for a password without echoing it."""
    while True:
        try:
            value = getpass.getpass(f"{prompt} (/cancel to abort): ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitRequested()
        if value.strip().lower() == "/cancel":
            raise CancelAction()
        if not value.strip():
            if optional:
                return ""
            print("Error: password cannot be empty.")
            continue
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"Error: {message}")
                continue
        return value


def ask_update(prompt, validate):
    """Prompt for an update: Enter keeps the value (None), '-' clears it (''), /cancel aborts."""
    while True:
        value = read_line(f"{prompt} (Enter keeps, '-' clears, /cancel aborts): ")
        if value.lower() == "/cancel":
            raise CancelAction()
        if value == "":
            return None
        if value == "-":
            return ""
        if len(value) > MAX_INPUT_LENGTH:
            print("Error: input is too long.")
            continue
        ok, message = validate(value)
        if not ok:
            print(f"Error: {message}")
            continue
        return value


def confirm(message):
    answer = read_line(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_table(headers, rows):
    if not rows:
        print("(no records)")
        return
    texts = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in texts:
        for index in range(len(headers)):
            widths[index] = max(widths[index], len(row[index]))
    header_line = " | ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in texts:
        print(" | ".join(row[i].ljust(widths[i]) for i in range(len(headers))))


@dataclass
class MenuItem:
    key: str
    label: str
    handler: Callable[[], None]
    alias: Optional[str] = None


class Menu:
    """A numbered menu with letter shortcuts. 'h' shows help, 'q' quits, 'b' goes back."""

    def __init__(self, title, items: List[MenuItem], allow_back=True, back_label="Back to previous menu"):
        self.title = title
        self.items = items
        self.allow_back = allow_back
        self.back_label = back_label

    def _show(self):
        print(f"\n=== {self.title} ===")
        for item in self.items:
            shortcut = f" (shortcut: {item.alias})" if item.alias else ""
            print(f"  [{item.key}] {item.label}{shortcut}")
        if self.allow_back:
            print(f"  [b] {self.back_label}")
        print("  [h] Help    [q] Quit system")

    def _find(self, choice):
        for item in self.items:
            if choice == item.key.lower() or (item.alias and choice == item.alias.lower()):
                return item
        return None

    def run(self):
        from cli.help import show_help_index

        while True:
            self._show()
            choice = read_line("Select an option: ").lower()
            if choice == "":
                continue
            if choice == "q":
                raise ExitRequested()
            if choice == "h":
                show_help_index()
                continue
            if choice == "b" and self.allow_back:
                return
            item = self._find(choice)
            if item is None:
                print("Invalid option. Please try again (press h for help).")
                continue
            try:
                item.handler()
            except ExitRequested:
                raise
            except CancelAction:
                print("Action cancelled.")
            except Exception as exc:  # the program must keep running
                log_error(f"MENU {item.label}", repr(exc))
                print("An unexpected error occurred and the action was cancelled. The system is still running.")
