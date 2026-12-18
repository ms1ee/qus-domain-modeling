"""Multi-level menu engine with numeric and shortcut-key navigation."""

from dataclasses import dataclass
from typing import Callable

from services.auth_service import auth_service
from ui.console import CancelAction, ExitProgram, print_header, read_input
from ui.help_menu import show_help
from utils.logger import log_error


@dataclass
class MenuItem:
    label: str
    handler: Callable[[], None]
    shortcut: str = ""
    admin_only: bool = False


def _find_item(items, choice):
    if choice.isdigit():
        index = int(choice)
        if 1 <= index <= len(items):
            return items[index - 1]
        return None
    for item in items:
        if item.shortcut and item.shortcut == choice:
            return item
    return None


def run_menu(title, items, back_label="Back"):
    """Display a menu until the user goes back (0). 'h' opens the help screens."""
    while True:
        print_header(title)
        for number, item in enumerate(items, start=1):
            hint = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {number}. {item.label}{hint}")
        print(f"  0. {back_label}")
        print("  h. Help (instructions and shortcut keys)")
        choice = read_input("Select an option: ").lower()
        if choice == "0":
            return
        if choice == "h":
            show_help()
            continue
        if not choice:
            continue
        item = _find_item(items, choice)
        if item is None:
            print("Invalid option. Please try again.")
            continue
        if item.admin_only and not auth_service.is_admin():
            print("Permission denied: administrator rights are required for this function.")
            log_error("permission", f"denied access to '{item.label}'")
            continue
        try:
            item.handler()
        except CancelAction:
            print("Action cancelled. Returning to the menu.")
        except ExitProgram:
            raise
        except Exception as exc:
            log_error(f"menu:{item.label}", repr(exc))
            print("An unexpected error occurred. The operation was aborted; the system is still running.")
