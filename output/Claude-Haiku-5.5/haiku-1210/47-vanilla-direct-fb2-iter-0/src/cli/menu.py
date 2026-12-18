"""Generic multi-level command-line menu with numeric and shortcut navigation."""
from cli.console import CancelOperation, print_error, print_info, print_title, read_line
from cli.help_text import show_context_help
from services.auth_service import auth_service
from utils.database import DatabaseError
from utils.logger import log_error


class MenuItem:
    def __init__(self, number, shortcut, label, action):
        self.number = number
        self.shortcut = shortcut
        self.label = label
        self.action = action


class Menu:
    """Runs a menu loop. An action returning True ends this menu (and requests the parent to end)."""

    def __init__(self, title, items, back_label="Back to previous menu", help_topic="general"):
        self.title = title
        self.items = items
        self.back_label = back_label
        self.help_topic = help_topic

    def _show(self):
        print_title(self.title)
        for item in self.items:
            print(f"  {item.number}. {item.label:<38} [{item.shortcut}]")
        print(f"  0. {self.back_label:<38} [q]")
        print("  ?. Show help")

    def _find(self, choice):
        for item in self.items:
            if choice == str(item.number) or choice == item.shortcut:
                return item
        return None

    def run(self):
        while True:
            self._show()
            choice = read_line("Select an option: ").strip().lower()
            if choice == "":
                continue
            if choice in ("0", "q"):
                return False
            if choice == "?":
                show_context_help(self.help_topic)
                continue
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Enter a number or shortcut key, '?' for help, 0/q to go back.")
                continue
            if self._execute(item):
                return True

    def _execute(self, item):
        try:
            return item.action() is True
        except CancelOperation:
            print_info("Operation cancelled.")
        except DatabaseError as exc:
            print_error(str(exc))
        except EOFError:
            raise
        except Exception as exc:  # the menu must never crash the program
            log_error(f"menu {self.title}", repr(exc))
            print_error("An unexpected error occurred. The operation was not completed.")
        return False


def require_admin():
    if auth_service.is_admin():
        return True
    print_error("Access denied: administrator privileges are required for this function.")
    return False


def require_login():
    if auth_service.is_logged_in():
        return True
    print_error("Authentication required: please log in first.")
    return False
