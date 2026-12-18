"""Shared CLI infrastructure: menus, input helpers and permission checks."""
import getpass
import traceback

from services.auth_service import auth_service
from utils.logger import log_error

BACK = "back"


class ExitProgram(Exception):
    """Raised to terminate the whole program."""


class InputClosed(Exception):
    """Raised when standard input is closed."""


def read_input(prompt=""):
    try:
        return input(prompt)
    except EOFError as exc:
        raise InputClosed() from exc


def ask_password(label="Password"):
    try:
        return getpass.getpass(f"{label}: ")
    except EOFError as exc:
        raise InputClosed() from exc


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def pause():
    read_input("Press Enter to continue...")


def ask_text(label, validator_fn=None, optional=False):
    """Prompt for text with validation. Returns the text, '' for an optional blank,
    or None if the user typed 'cancel'."""
    while True:
        raw = read_input(f"{label}: ").strip()
        if raw.lower() == "cancel":
            return None
        if raw == "":
            if optional:
                return ""
            print_error("This field is required. Type 'cancel' to abort.")
            continue
        if validator_fn is not None:
            ok, msg = validator_fn(raw)
            if not ok:
                print_error(f"{msg} Please try again (or type 'cancel').")
                continue
        return raw


def collect_fields(specs):
    """specs: list of (key, label, validator_fn, optional). Returns dict or None on cancel."""
    values = {}
    for key, label, validator_fn, optional in specs:
        value = ask_text(label, validator_fn, optional)
        if value is None:
            return None
        values[key] = value
    return values


def confirm(message):
    while True:
        answer = read_input(f"{message} [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print_error("Please answer 'y' or 'n'.")


def require_login():
    if not auth_service.is_logged_in():
        print_error("Authentication required: please log in first.")
        return False
    return True


def require_admin():
    if not auth_service.is_logged_in():
        print_error("Authentication required: please log in first.")
        return False
    if not auth_service.is_admin():
        print_error("Permission denied: administrator privileges are required.")
        return False
    return True


def show_shortcut_help():
    print_header("SHORTCUT HELP")
    print("  Type the option number or its shortcut letter and press Enter.")
    print("  b  - go back to the previous menu")
    print("  ?  - show this shortcut help")
    print("  cancel - (at any input prompt) abort the current operation")


class MenuItem:
    def __init__(self, key, shortcut, label, action):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


class Menu:
    """A command menu. Each item action returns BACK to close this menu, or None to stay."""

    def __init__(self, title, items, allow_back=True):
        self.title = title
        self.items = items
        self.allow_back = allow_back

    def _render(self):
        print_header(self.title)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<42} (shortcut: {item.shortcut})")
        if self.allow_back:
            print("  [b] Back to previous menu")
        print("  [?] Shortcut help")

    def _find(self, choice):
        for item in self.items:
            if choice in (item.key.lower(), item.shortcut.lower()):
                return item
        return None

    def run(self):
        while True:
            self._render()
            choice = read_input("Select an option: ").strip().lower()
            if not choice:
                continue
            if choice == "?":
                show_shortcut_help()
                continue
            if choice == "b" and self.allow_back:
                return None
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Please choose from the menu or type '?' for help.")
                continue
            try:
                result = item.action()
            except (ExitProgram, InputClosed):
                raise
            except Exception as exc:
                log_error("menu", f"{self.title}: {exc!r} | {traceback.format_exc(limit=3)}")
                print_error("An unexpected error occurred. The operation was cancelled.")
                continue
            if result == BACK:
                return None
