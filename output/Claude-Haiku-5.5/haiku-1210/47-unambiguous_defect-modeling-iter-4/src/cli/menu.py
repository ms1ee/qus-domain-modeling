"""Generic multi-level command menu with numeric and letter shortcuts."""
from dataclasses import dataclass
from typing import Callable, Optional, Union

from cli import help_text
from cli.prompts import InputCancelled
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError
from utils.logger import log_error


def safe_call(func):
    """Run a menu action. Errors are reported to the user and never crash the program.

    Returns the action's return value ('leave', 'exit' or None).
    """
    try:
        return func()
    except InputCancelled:
        print("\nOperation cancelled.")
        return None
    except EOFError:
        return "exit"
    except DatabaseError as exc:
        log_error("ui_action", str(exc))
        print("A database error occurred. Please try again later. Details were written to the log.")
        return None
    except BusinessRuleError as exc:
        print(exc)
        return None
    except Exception as exc:  # last-resort guard so the program keeps running
        log_error("ui_action", f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. The operation was cancelled; the system is still running.")
        return None


@dataclass
class MenuOption:
    key: str
    shortcut: str
    label: str
    action: Union[Callable[[], Optional[str]], "Menu"]


class Menu:
    """A menu level. Action return values: 'leave' returns to the parent, 'exit' quits the program."""

    def __init__(self, title, options, required_role=None, back_label="Back"):
        self.title = title
        self.options = options
        self.required_role = required_role
        self.back_label = back_label

    def _find(self, choice: str):
        for option in self.options:
            if choice == option.key or choice == option.shortcut.lower():
                return option
        return None

    def check_permission(self) -> bool:
        user = auth_service.current_user
        if user is None:
            print("Access denied: please log in first.")
            return False
        if self.required_role == "admin" and not user.is_admin:
            print("Access denied: administrator privileges are required.")
            return False
        return True

    def show(self) -> None:
        print(f"\n===== {self.title} =====")
        for option in self.options:
            print(f"  [{option.key}] {option.label:<42} (shortcut: {option.shortcut})")
        print(f"  [0] {self.back_label:<42} (type 0)")
        print("  [h] Help (input formats, functions, shortcut keys)")

    def run(self) -> str:
        if not self.check_permission():
            return "back"
        while True:
            self.show()
            try:
                choice = input("Select an option: ").strip().lower()
            except EOFError:
                return "exit"
            except KeyboardInterrupt:
                return "back"
            if choice in ("0", "back"):
                return "back"
            if choice in ("h", "help"):
                if safe_call(help_text.show_help) == "exit":
                    return "exit"
                continue
            option = self._find(choice)
            if option is None:
                print("Invalid option. Choose a listed number or shortcut.")
                continue
            if isinstance(option.action, Menu):
                if option.action.run() == "exit":
                    return "exit"
                continue
            result = safe_call(option.action)
            if result == "exit":
                return "exit"
            if result == "leave":
                return "back"
