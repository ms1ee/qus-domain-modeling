"""Shared command-line helpers: prompts, confirmations, tables and multi-level menus."""
import getpass
from functools import wraps

from cli.help import show_help
from services.auth_service import auth_service
from utils.logger import log_error

CANCEL_TOKEN = "/cancel"
MAX_INPUT_LENGTH = 500
MENU_WIDTH = 64
BACK_KEYS = ("0", "q")


class ReturnToMenu(Exception):
    """Raised when the user types /cancel to abandon the current operation."""


class MenuOption:
    """A single entry in a menu: number key, letter shortcut, label and action."""

    def __init__(self, key, shortcut, label, action):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


def admin_only(func):
    """Decorator enforcing administrator permission before running a menu action."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: this function is available to administrators only.")
            return None
        return func(*args, **kwargs)
    return wrapper


def print_header(title):
    print()
    print("=" * MENU_WIDTH)
    print(title.center(MENU_WIDTH))
    print("=" * MENU_WIDTH)


def show_result(success, message):
    print(("[OK] " if success else "[ERROR] ") + str(message))


def ask(label, validate=None, allow_empty=False, secret=False):
    """Prompt until a valid value is entered. Raises ReturnToMenu on /cancel."""
    while True:
        prompt = f"{label} ({CANCEL_TOKEN} to cancel): "
        raw = getpass.getpass(prompt) if secret else input(prompt)
        text = raw if secret else raw.strip()
        if text == CANCEL_TOKEN:
            raise ReturnToMenu()
        if len(text) > MAX_INPUT_LENGTH:
            print("Error: input is too long.")
            continue
        if text == "":
            if allow_empty:
                return ""
            print("Error: this field cannot be empty.")
            continue
        if validate is not None:
            ok, msg = validate(text)
            if not ok:
                print(f"Error: {msg}")
                continue
        return text


def ask_int(label, minimum=0):
    """Prompt for a whole number not smaller than minimum."""
    def _check(text):
        try:
            value = int(text)
        except ValueError:
            return False, "Please enter a whole number."
        if value < minimum:
            return False, f"The value must be at least {minimum}."
        return True, ""
    return int(ask(label, _check))


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def _fmt(value):
    return "-" if value is None or value == "" else str(value)


def print_table(rows, columns):
    """Print rows as an aligned table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, min(len(_fmt(row.get(key))), 30))
        widths.append(width)
    header_line = " | ".join(header.ljust(w) for (_, header), w in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        line = " | ".join(_fmt(row.get(key))[:w].ljust(w) for (key, _), w in zip(columns, widths))
        print(line)


def run_menu(title, options, top_level=False):
    """Display a menu and dispatch the selected action.

    Returns 'exit' when the system should close, or 'back' when a sub-menu should close.
    Actions may return 'back' (close this menu) or 'exit' (close everything).
    """
    back_text = "Exit system" if top_level else "Back to previous menu"
    while True:
        print_header(title)
        for opt in options:
            print(f"  [{opt.key}] {opt.label:<34} shortcut: {opt.shortcut}")
        print(f"  [0] {back_text:<34} shortcut: q")
        print(f"  [h] {'Help':<34} shortcut: h")
        try:
            choice = input("Select an option: ").strip().lower()
        except EOFError:
            return "exit"
        if choice in BACK_KEYS:
            return "exit" if top_level else "back"
        if choice == "h":
            show_help()
            continue
        selected = next((o for o in options
                         if choice in (o.key.lower(), o.shortcut.lower())), None)
        if selected is None:
            print("Invalid option. Please choose a number or shortcut key shown above.")
            continue
        try:
            result = selected.action()
        except ReturnToMenu:
            print("Operation cancelled.")
            continue
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:  # noqa: BLE001
            log_error("menu", f"{selected.label}: {exc}")
            print("An unexpected error occurred. The operation was not completed; "
                  "see logs/system.log for details.")
            continue
        if result == "exit":
            return "exit"
        if result == "back" and not top_level:
            return "back"
