"""Console input helpers, output formatting and the generic multi-level menu engine."""
import getpass
from dataclasses import dataclass
from typing import Callable

from utils.logger import log_error


class ExitApplication(Exception):
    """Raised to terminate the program from any menu (EOF / Ctrl+C / exit)."""


def ask(prompt=""):
    try:
        return input(prompt).strip()
    except EOFError:
        raise ExitApplication()
    except KeyboardInterrupt:
        print()
        raise ExitApplication()


def ask_password(prompt=""):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise ExitApplication()
    except KeyboardInterrupt:
        print()
        raise ExitApplication()


def ask_valid(prompt, checker, optional=False, secret=False, allow_cancel=True):
    """Prompt until the checker accepts the input. Returns None if the user cancels."""
    while True:
        raw = ask_password(prompt) if secret else ask(prompt)
        stripped = raw.strip()
        if allow_cancel and stripped.lower() == "cancel":
            return None
        if stripped == "":
            if optional:
                return ""
            print("Error: This field cannot be empty. (Type 'cancel' to abort.)")
            continue
        value = raw if secret else stripped
        ok, message = checker(value)
        if ok:
            return value
        print(f"Error: {message}")


def confirm(message):
    answer = ask(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print("\n" + "=" * 64)
    print(title.center(64))
    print("=" * 64)


def print_table(rows, columns):
    """columns: list of (key, header, width)."""
    if not rows:
        print("No records found.")
        return
    header = " | ".join(label.ljust(width) for _, label, width in columns)
    print(header)
    print("-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "" if value is None else str(value)
            if len(text) > width:
                text = text[:max(width - 1, 0)] + "~"
            cells.append(text.ljust(width))
        print(" | ".join(cells))
    print(f"({len(rows)} record(s))")


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Callable[[], None]


class Menu:
    """A menu level. Numeric key, letter shortcut, or '0' to go back."""

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def _render(self):
        print_header(self.title)
        for item in self.items:
            print(f"  [{item.key}] {item.label}  (shortcut: {item.shortcut})")
        print(f"  [0] {self.back_label}")

    def _show_shortcuts(self):
        print("Shortcut keys in this menu:")
        for item in self.items:
            print(f"  {item.shortcut:<4} -> {item.label}")
        print("  0    -> " + self.back_label)

    def run(self):
        while True:
            self._render()
            choice = ask("Select an option ('?' lists shortcuts): ").lower()
            if choice == "0":
                return
            if choice == "?":
                self._show_shortcuts()
                continue
            match = next((i for i in self.items if choice in (i.key, i.shortcut.lower())), None)
            if match is None:
                print("Invalid option. Please try again.")
                continue
            try:
                match.action()
            except ExitApplication:
                raise
            except Exception as exc:
                log_error("menu", f"{self.title}: {exc!r}")
                print("An unexpected error occurred. The operation was cancelled; "
                      "the system is still running.")
