"""Console helpers: input handling, validated prompts, confirmations, tables and menus."""

import getpass
from typing import Callable, List, Optional

from utils.logger import log_error

BACK = "back"
LOGOUT = "logout"
EXIT = "exit"
CANCEL_KEY = "0"


class ExitProgram(Exception):
    """Raised when input is closed or the user interrupts the program."""


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask_secret(prompt: str) -> str:
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask_validated(prompt: str, validate: Callable[[str], tuple], allow_empty=False,
                  secret=False) -> Optional[str]:
    """Prompt until the input is valid.

    Returns None when the user enters 0 to cancel, "" when empty input is allowed and given.
    """
    while True:
        raw = ask_secret(prompt) if secret else ask(prompt)
        if raw == CANCEL_KEY:
            return None
        if allow_empty and raw == "":
            return ""
        ok, message = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {message} Try again, or enter 0 to cancel.")


def confirm(message: str) -> bool:
    answer = ask(f"{message} Type 'yes' to confirm: ").lower()
    return answer in ("y", "yes")


def report(ok: bool, message: str):
    print(("[OK] " if ok else "[FAILED] ") + message)


def print_table(headers: List[str], rows: List[list]):
    if not rows:
        print("  (no records)")
        return
    table = []
    for row in rows:
        cells = ["-" if cell is None or cell == "" else str(cell) for cell in row]
        cells += ["-"] * (len(headers) - len(cells))
        table.append(cells[:len(headers)])
    widths = [len(header) for header in headers]
    for cells in table:
        for index, cell in enumerate(cells):
            widths[index] = max(widths[index], len(cell))
    print("  " + "  ".join(header.ljust(widths[i]) for i, header in enumerate(headers)))
    print("  " + "  ".join("-" * width for width in widths))
    for cells in table:
        print("  " + "  ".join(cells[i].ljust(widths[i]) for i in range(len(headers))))


class MenuItem:
    """One selectable menu entry with a numeric index and a shortcut key."""

    def __init__(self, key: str, label: str, action: Callable[[], object]):
        self.key = key
        self.label = label
        self.action = action


class Menu:
    """A command menu. Supports numbers, shortcut keys, 0 to go back and ? for help."""

    def __init__(self, title: str, items: List[MenuItem], back_label="Back", help_func=None):
        self.title = title
        self.items = items
        self.back_label = back_label
        self.help_func = help_func

    def _find(self, choice: str) -> Optional[MenuItem]:
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item.key == choice:
                return item
        return None

    def show(self):
        print()
        print("=" * 64)
        print(f" {self.title}")
        print("=" * 64)
        for index, item in enumerate(self.items, 1):
            print(f"  [{index}] {item.label:<34} (shortcut: {item.key.upper()})")
        print(f"  [0] {self.back_label}")
        print("  [?] Help")

    def run(self) -> Optional[str]:
        while True:
            self.show()
            choice = ask("Select an option: ").lower()
            if choice == "":
                continue
            if choice == "0":
                return BACK
            if choice == "?":
                if self.help_func is not None:
                    self.help_func()
                continue
            item = self._find(choice)
            if item is None:
                print("Invalid option. Use a number, a shortcut key, 0 to go back, or ? for help.")
                continue
            try:
                result = item.action()
            except ExitProgram:
                raise
            except Exception as exc:
                log_error("MENU", f"{item.label}: {exc}")
                print("An unexpected error occurred; the operation was cancelled. The system is still running.")
                continue
            if result in (LOGOUT, EXIT):
                return result
