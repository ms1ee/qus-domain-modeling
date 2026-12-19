"""Generic multi-level menu with numbered keys, letter shortcuts and back navigation."""
from dataclasses import dataclass
from typing import Callable

from ui.console import CancelOperation, ask, print_title

BACK_KEYS = ("0", "b", "back")


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    handler: Callable[[], object]


class Menu:
    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def run(self):
        """Show the menu until the user goes back. A handler returning True closes this menu."""
        while True:
            print_title(self.title)
            for item in self.items:
                print(f"  [{item.key}] {item.label:<40} (shortcut: {item.shortcut})")
            print(f"  [0] {self.back_label}  (shortcut: b)")
            print("  Type a number or shortcut key. Type /cancel to abort an operation.")
            try:
                choice = ask("Select an option").lower()
            except CancelOperation:
                return
            if choice in BACK_KEYS:
                return
            matched = next((i for i in self.items if choice in (i.key.lower(), i.shortcut.lower())), None)
            if matched is None:
                print("  Invalid option. Please choose from the menu.")
                continue
            try:
                should_close = matched.handler()
            except CancelOperation:
                print("\nOperation cancelled.")
                continue
            if should_close:
                return
