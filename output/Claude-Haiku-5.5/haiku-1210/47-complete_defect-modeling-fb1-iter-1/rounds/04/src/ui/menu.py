"""Generic menu runner: numbered items, shortcut letters, back and help."""
from dataclasses import dataclass
from typing import Callable, Optional

from ui.console import (CancelOperation, ExitProgram, PermissionDenied, print_error,
                        print_info, print_title, read_input)
from ui.help_text import show_help
from utils.database import DatabaseError
from utils.logger import log_error


@dataclass
class MenuItem:
    key: str
    label: str
    action: Callable[[], None]
    shortcut: Optional[str] = None


def run_action(action, context):
    """Run a menu action and turn any failure into a friendly message."""
    try:
        action()
    except CancelOperation:
        print_info("Operation cancelled.")
    except ExitProgram:
        raise
    except PermissionDenied as exc:
        print_error(str(exc))
    except DatabaseError as exc:
        print_error(str(exc))
    except Exception as exc:  # the program must keep running
        log_error(f"menu:{context}", repr(exc))
        print_error("An unexpected error occurred. The operation was not completed "
                    "(details were written to the log).")


def run_menu(title, items, back_label="Back"):
    """Show a menu until the user goes back. 0 or 'b' returns; 'h' shows help."""
    while True:
        print_title(title)
        for item in items:
            hint = f"  (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  {item.key}. {item.label}{hint}")
        print(f"  0. {back_label}")
        print("  h. Help")
        choice = read_input("\nSelect an option: ").strip().lower()
        if not choice:
            continue
        if choice in ("0", "b"):
            return
        if choice == "h":
            show_help()
            continue
        selected = None
        for item in items:
            if choice == item.key.lower() or (item.shortcut and choice == item.shortcut.lower()):
                selected = item
                break
        if selected is None:
            print_error("Invalid option. Use a number, a shortcut letter, 'h' for help or '0' to go back.")
            continue
        run_action(selected.action, title)
