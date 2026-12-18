"""Generic multi-level menu with numeric and shortcut-key selection."""
from dataclasses import dataclass
from typing import Callable, Optional

from ui.console import ask, print_error, print_title, ExitRequested
from utils.logger import log_error


@dataclass
class MenuItem:
    label: str
    action: Callable[[], Optional[bool]]
    shortcut: str = ""


class Menu:
    """A menu level. Items are selected by number or shortcut key.

    '0' or 'b' returns to the previous level, '?' shows help. An action returning
    True closes this menu (used for logout). ExitRequested propagates to the top level.
    """

    def __init__(self, title: str, items: list, help_text: str = "", back_label: str = "Back"):
        self.title = title
        self.items = items
        self.help_text = help_text
        self.back_label = back_label

    def _render(self):
        print_title(self.title)
        for index, item in enumerate(self.items, start=1):
            shortcut = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {index}. {item.label}{shortcut}")
        print(f"  0. {self.back_label} [b]")
        print("  [?] Help")

    def _find(self, choice: str) -> Optional[MenuItem]:
        if choice.isdigit():
            index = int(choice) - 1
            return self.items[index] if 0 <= index < len(self.items) else None
        for item in self.items:
            if item.shortcut and item.shortcut == choice:
                return item
        return None

    def run(self):
        while True:
            self._render()
            choice = ask("Select an option: ").lower()
            if choice in ("0", "b", "back"):
                return
            if choice == "?":
                print(self.help_text or "No help is available for this menu.")
                continue
            if choice == "":
                continue
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Enter a number, a shortcut key, '?' for help or 'b' to go back.")
                continue
            try:
                result = item.action()
            except ExitRequested:
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", repr(exc))
                print_error("An unexpected error occurred. The operation was cancelled.")
                continue
            if result is True:
                return
