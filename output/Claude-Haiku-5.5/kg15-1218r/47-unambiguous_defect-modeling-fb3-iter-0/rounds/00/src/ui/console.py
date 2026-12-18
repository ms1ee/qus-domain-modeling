"""Reusable console widgets: input prompts with validation, confirmations, tables and menus."""

import getpass

from utils.database import DatabaseError
from utils.logger import log_error
from ui.help_text import show_help

CANCEL_TOKEN = "!"


def ask_valid(label, check=None, required=True, secret=False, strip=True):
    """
    Prompt until a valid value is entered.
    Returns the value, "" for a skipped optional field, or None if the user cancelled.
    """
    suffix = "" if required else " [Enter to skip]"
    cancel_hint = "" if secret else " (! to cancel)"
    while True:
        prompt = f"{label}{suffix}{cancel_hint}: "
        raw = getpass.getpass(prompt) if secret else input(prompt)
        if not secret and raw.strip() == CANCEL_TOKEN:
            return None
        value = raw.strip() if strip else raw
        if value == "":
            if not required:
                return ""
            print("This field cannot be empty. Please try again.")
            continue
        if check is not None:
            ok, error = check(value)
            if not ok:
                print(f"Invalid input: {error}")
                continue
        return value


def confirm(question):
    answer = input(f"{question} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def print_table(headers, rows):
    if not rows:
        print("(no records)")
        return
    texts = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in texts:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = "  ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in texts:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


class MenuItem:
    def __init__(self, label, action, shortcut=None, leave=False):
        self.label = label
        self.action = action
        self.shortcut = shortcut.lower() if shortcut else None
        self.leave = leave


class Menu:
    """A numbered menu with shortcut keys. '0' returns to the previous level; 'h' shows help."""

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def _show(self):
        print()
        print("=" * 64)
        print(f" {self.title}")
        print("=" * 64)
        for number, item in enumerate(self.items, start=1):
            shortcut = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {number}. {item.label}{shortcut}")
        print(f"  0. {self.back_label}")
        print("  h. Help")

    def _find(self, choice):
        for number, item in enumerate(self.items, start=1):
            if choice == str(number) or (item.shortcut and choice == item.shortcut):
                return item
        return None

    def run(self):
        while True:
            self._show()
            choice = input("Choose an option: ").strip().lower()
            if choice == "0":
                return
            if choice == "h":
                show_help()
                continue
            item = self._find(choice)
            if item is None:
                print("Unknown option. Enter a number, a shortcut key, 'h' for help, or '0' to go back.")
                continue
            try:
                item.action()
            except (EOFError, KeyboardInterrupt):
                raise
            except DatabaseError as exc:
                print(str(exc))
            except Exception as exc:  # The menu must keep running after unexpected errors.
                log_error("menu", f"{self.title}: {exc!r}")
                print("An unexpected error occurred. The operation was cancelled; the system is still running.")
            if item.leave:
                return
