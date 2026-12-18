"""Generic multi-level menu with numbered options and shortcut keys."""
from dataclasses import dataclass
from typing import Callable

from cli.console import ask, print_error, print_header
from utils.logger import log_error


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Callable[[], None]


class Menu:
    """Displays options and dispatches the chosen action until the user exits."""

    def __init__(self, title, items, exit_label="Back to previous menu", exit_shortcut="b"):
        self.title = title
        self.items = list(items)
        self.exit_label = exit_label
        self.exit_shortcut = exit_shortcut.lower()

    def _render(self):
        print_header(self.title)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<36} (shortcut: {item.shortcut})")
        print(f"  [0] {self.exit_label:<36} (shortcut: {self.exit_shortcut})")

    def run(self):
        while True:
            self._render()
            choice = ask("Your choice: ").strip().lower()
            if choice in ("0", self.exit_shortcut):
                return
            item = next((i for i in self.items if choice in (i.key, i.shortcut)), None)
            if item is None:
                print_error("Invalid option. Enter a number or a shortcut letter shown in the menu.")
                continue
            try:
                item.action()
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", repr(exc))
                print_error("An unexpected error occurred. The operation was cancelled; the system is still running.")
