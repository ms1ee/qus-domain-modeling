"""Reusable multi-level command menu with numeric and shortcut navigation."""
import sqlite3
from dataclasses import dataclass
from typing import Callable, Optional

from ui.console import CancelOperation, print_error, print_info, print_title, read_choice
from utils.logger import log_error


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Optional[Callable[[], None]] = None  # None means "leave this menu"


class Menu:
    def __init__(self, title, items, back_label=None, help_text=None):
        self.title = title
        self.items = items
        self.back_label = back_label
        self.help_text = help_text

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut:
                return item
        return None

    def _show(self):
        print_title(self.title)
        for item in self.items:
            print(f"  {item.key:>2}. {item.label:<38} [{item.shortcut}]")
        if self.back_label:
            print(f"   0. {self.back_label:<38} [q]")
        if self.help_text:
            print("   h. Help: show usage and shortcut keys")

    def _execute(self, item):
        try:
            item.action()
        except CancelOperation:
            print_info("Operation cancelled. Returning to the previous menu.")
        except sqlite3.Error as exc:
            log_error(f"menu:{self.title}", str(exc))
            print_error("A database error occurred. Please try again later.")
        except Exception as exc:  # The program must keep running.
            log_error(f"menu:{self.title}", repr(exc))
            print_error("An unexpected error occurred. The system is still running.")

    def run(self):
        while True:
            self._show()
            choice = read_choice().strip().lower()
            if not choice:
                continue
            if choice == "q" and self.back_label:
                return
            if choice == "0" and self.back_label:
                return
            item = self._find(choice)
            if item is None:
                if choice == "h" and self.help_text:
                    print(self.help_text)
                    continue
                print_error("Invalid option. Enter a number or shortcut key shown in the menu.")
                continue
            if item.action is None:
                return
            self._execute(item)
