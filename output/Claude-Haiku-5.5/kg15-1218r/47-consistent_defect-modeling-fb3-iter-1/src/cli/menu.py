"""Generic multi-level menu with numbered options, shortcut keys and back navigation."""
from dataclasses import dataclass
from typing import Callable

from cli.common import CancelInput, print_title
from cli.help_info import show_help_menu
from utils.logger import log_error


@dataclass
class MenuOption:
    label: str
    action: Callable[[], None]
    shortcut: str = ""
    exit_menu: bool = False


class Menu:
    """Displays options, dispatches user choices and returns when the user goes back or exits."""

    def __init__(self, title: str, options: list, back_label: str | None = "Back to previous menu"):
        self.title = title
        self.options = options
        self.back_label = back_label

    def _show(self) -> None:
        print_title(self.title)
        for number, option in enumerate(self.options, start=1):
            print(f"  [{number}] {option.label:<36} (shortcut: {option.shortcut})")
        if self.back_label:
            print(f"  [0] {self.back_label}")
        print("  [?] Help        (type /back at any prompt to cancel)")

    def _find(self, token: str):
        for number, option in enumerate(self.options, start=1):
            if token == str(number) or (option.shortcut and token == option.shortcut.lower()):
                return option
        return None

    def run(self) -> None:
        while True:
            self._show()
            token = input("Select an option: ").strip().lower()
            if not token:
                continue
            if token == "?":
                show_help_menu()
                continue
            if token in ("0", "back") and self.back_label:
                return
            option = self._find(token)
            if option is None:
                print("[Input error] Invalid option. Please try again.")
                continue
            try:
                option.action()
            except CancelInput:
                print("Operation cancelled.")
            except EOFError:
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error("menu_action", f"{option.label}: {type(exc).__name__}: {exc}")
                print("[ERROR] An unexpected error occurred. The operation was not completed.")
            if option.exit_menu:
                return
