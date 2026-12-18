"""Reusable multi-level command menu with numbered options, shortcut keys and help."""

from dataclasses import dataclass
from typing import Callable, Optional

from cli import help_info
from cli.input_utils import CancelOperation, read_input
from utils.database import DatabaseError

EXIT = "__exit__"
HELP_KEY = "h"


@dataclass
class MenuOption:
    key: str
    label: str
    action: Callable[[], object]
    shortcut: Optional[str] = None


class Menu:
    """Displays options and dispatches the chosen action.

    Returns back_result when the user goes back, or EXIT if an action requests exit.
    """

    def __init__(self, title, options, back_label="Back", back_shortcut="b", back_result=None):
        self.title = title
        self.options = options
        self.back_label = back_label
        self.back_shortcut = back_shortcut
        self.back_result = back_result

    def render(self):
        width = 60
        print()
        print("=" * width)
        print(f" {self.title}")
        print("-" * width)
        for option in self.options:
            hint = f"  (shortcut: {option.shortcut})" if option.shortcut else ""
            print(f"  {option.key}. {option.label}{hint}")
        back_hint = f"  (shortcut: {self.back_shortcut})" if self.back_shortcut else ""
        print(f"  0. {self.back_label}{back_hint}")
        print("  h. Help  (shortcut: h)")
        print("=" * width)

    def run(self):
        while True:
            self.render()
            try:
                choice = read_input("Select an option: ").lower()
            except CancelOperation:
                if self.back_result == EXIT:
                    print("Use '0' or 'q' to exit the system.")
                    continue
                return self.back_result

            if not choice:
                continue
            if choice == "0" or (self.back_shortcut and choice == self.back_shortcut):
                return self.back_result
            if choice == HELP_KEY:
                help_info.show_help_menu()
                continue

            selected = None
            for option in self.options:
                if choice == option.key or (option.shortcut and choice == option.shortcut):
                    selected = option
                    break
            if selected is None:
                print("Invalid option. Please try again (type 'h' for help).")
                continue

            try:
                result = selected.action()
            except CancelOperation:
                print("Operation cancelled.")
                continue
            except DatabaseError as exc:
                print(f"[ERROR] {exc}")
                continue
            if result == EXIT:
                return EXIT
