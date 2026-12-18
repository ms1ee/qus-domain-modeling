"""Console helpers: menus, prompts, confirmations and table output."""

import getpass

from services.auth_service import auth_service
from ui.help import show_help
from utils.logger import log_error

BACK_KEYS = ("0", "b", "back")
QUIT_KEYS = ("q", "quit", "exit")
HELP_KEYS = ("h", "help", "?")
CANCEL_TOKEN = "!cancel"


class ExitProgram(Exception):
    """Raised to shut the application down gracefully."""


class OperationCancelled(Exception):
    """Raised when the user types !cancel at a prompt."""


def read_input(prompt: str = "") -> str:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask(label, validate=None, required=True):
    """Prompt for a value, validating it in real time. Raises OperationCancelled on !cancel."""
    while True:
        value = read_input(f"{label} [{CANCEL_TOKEN} to cancel]: ").strip()
        if value.lower() == CANCEL_TOKEN:
            raise OperationCancelled()
        if not value:
            if not required:
                return ""
            print("Error: this field cannot be empty.")
            continue
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"Error: {message}")
                continue
        return value


def ask_password(label, validate=None, required=True):
    """Prompt for a password without echoing it."""
    while True:
        try:
            value = getpass.getpass(f"{label} [{CANCEL_TOKEN} to cancel]: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitProgram()
        if value.strip().lower() == CANCEL_TOKEN:
            raise OperationCancelled()
        if not value:
            if not required:
                return ""
            print("Error: password cannot be empty.")
            continue
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"Error: {message}")
                continue
        return value


def confirm(message: str) -> bool:
    """Ask for explicit confirmation of a critical operation."""
    answer = read_input(f"{message} Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer in ("y", "yes")


def report_result(ok: bool, message: str) -> None:
    print(("[SUCCESS] " if ok else "[FAILED] ") + message)


def require_login():
    """Return the logged-in user, or print an error and return None."""
    user = auth_service.current_user
    if user is None:
        print("Error: you must log in first.")
    return user


def require_admin() -> bool:
    """Verify administrator privileges before a privileged operation."""
    user = auth_service.current_user
    if user is None or not user.admin:
        print("Access denied: administrator privileges are required.")
        return False
    return True


def print_title(text: str) -> None:
    print()
    print(f"--- {text} ---")


def _cell(value) -> str:
    return "" if value is None else str(value)


def print_table(rows, columns) -> None:
    """Print dictionaries as an aligned table. columns: list of (key, title)."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, title in columns:
        width = len(title)
        for row in rows:
            width = max(width, min(len(_cell(row.get(key))), 30))
        widths.append(width)
    header = " | ".join(title.ljust(w) for (_, title), w in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        print(" | ".join(_cell(row.get(key))[:w].ljust(w) for (key, _), w in zip(columns, widths)))


class MenuItem:
    """One selectable entry in a menu."""

    def __init__(self, label, action, shortcut=None):
        self.label = label
        self.action = action
        self.shortcut = shortcut


class Menu:
    """A command-line menu with numbers, shortcut keys, help and back/exit navigation."""

    def __init__(self, title, items, is_root=False):
        self.title = title
        self.items = list(items)
        self.is_root = is_root

    def _find(self, choice):
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(self.items):
                return self.items[index]
            return None
        for item in self.items:
            if item.shortcut and item.shortcut == choice:
                return item
        return None

    def show(self) -> None:
        print()
        print("=" * 60)
        print(self.title.center(60))
        print("=" * 60)
        for index, item in enumerate(self.items, start=1):
            key = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {index:>2}. {item.label}{key}")
        back = "Exit system" if self.is_root else "Back to previous menu"
        print(f"   0. {back}   (q = exit system)")
        print("   h. Help")

    def run(self) -> str:
        """Run the menu loop. Returns 'back' or 'exit'."""
        while True:
            self.show()
            choice = read_input("Select option: ").strip().lower()
            if not choice:
                continue
            if choice in BACK_KEYS:
                return "exit" if self.is_root else "back"
            if choice in QUIT_KEYS:
                return "exit"
            if choice in HELP_KEYS:
                show_help()
                continue
            item = self._find(choice)
            if item is None:
                print("Invalid option. Please try again or press h for help.")
                continue
            try:
                result = item.action()
            except ExitProgram:
                raise
            except OperationCancelled:
                print("Operation cancelled.")
                continue
            except Exception as exc:  # keep the program running on unexpected errors
                log_error("menu", f"{self.title}: {exc!r}")
                print("An unexpected error occurred. Please try again.")
                continue
            if result == "exit":
                return "exit"
