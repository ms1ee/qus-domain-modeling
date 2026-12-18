"""Generic multi-level menu engine with number and letter shortcuts."""
from dataclasses import dataclass
from typing import Callable, List, Optional

from cli.console import ExitRequested, pause, print_header, read_input
from cli.help_info import show_help
from services.auth_service import auth_service
from utils.database import DatabaseError
from utils.logger import log_error


@dataclass
class MenuItem:
    key: str
    label: str
    action: Callable[[], None]
    shortcut: str = ""


class Menu:
    """Runs a menu loop until a back key is pressed. Exit requests propagate upward."""

    BACK_KEYS = ("0", "q", "back")
    HELP_KEYS = ("h", "help", "?")

    def __init__(self, title: str, items: List[MenuItem], help_topic: str = "general",
                 back_label: str = "Back", admin_only: bool = False, login_required: bool = False) -> None:
        self.title = title
        self.items = items
        self.help_topic = help_topic
        self.back_label = back_label
        self.admin_only = admin_only
        self.login_required = login_required

    def _find(self, choice: str) -> Optional[MenuItem]:
        for item in self.items:
            if choice == item.key or (item.shortcut and choice == item.shortcut):
                return item
        return None

    def _render(self) -> None:
        print_header(self.title)
        for item in self.items:
            shortcut = f"  (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{shortcut}")
        print(f"  [h] Help    [0] {self.back_label}")
        print()

    def _permitted(self) -> bool:
        if self.login_required and not auth_service.is_logged_in():
            print("Please log in first.")
            return False
        if self.admin_only and not auth_service.is_admin():
            print("Access denied: administrator privileges are required.")
            return False
        return True

    def run(self) -> None:
        while True:
            if not self._permitted():
                return
            self._render()
            choice = read_input("Your choice: ").strip().lower()
            if not choice:
                continue
            if choice in self.BACK_KEYS:
                return
            if choice in self.HELP_KEYS:
                show_help(self.help_topic)
                pause()
                continue
            item = self._find(choice)
            if item is None:
                print("Invalid option. Enter a number or shortcut, h for help, or 0 to go back.")
                continue
            try:
                item.action()
            except ExitRequested:
                raise
            except DatabaseError as exc:
                log_error("MENU_DATABASE", str(exc))
                print("A database error occurred. Please try again later.")
            except Exception as exc:  # the menu must keep the program running
                log_error("MENU", f"{type(exc).__name__}: {exc}")
                print("An unexpected error occurred. The operation was not completed.")
