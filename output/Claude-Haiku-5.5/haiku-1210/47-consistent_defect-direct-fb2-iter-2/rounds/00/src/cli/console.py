"""Shared console helpers: menus, prompts, confirmations, tables and access guards."""
import functools
import getpass

from cli import help_text
from services.auth_service import auth_service
from utils.logger import log_error

CANCEL_TOKEN = "/cancel"


class MenuOption:
    """A menu entry with a label, an action callable and an optional shortcut letter."""

    def __init__(self, label, action, shortcut=None):
        self.label = label
        self.action = action
        self.shortcut = shortcut


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def show_result(ok, message):
    print(f"[OK] {message}" if ok else f"[Error] {message}")


def pause():
    input("Press Enter to continue...")


def ask(label, validate=None, allow_empty=False, secret=False):
    """Prompt until the input is valid. Returns the text, or None if the user cancels."""
    while True:
        raw = getpass.getpass(f"{label}: ") if secret else input(f"{label}: ")
        if not secret:
            raw = raw.strip()
        if raw == CANCEL_TOKEN:
            print("Cancelled.")
            return None
        if raw == "":
            if allow_empty:
                return ""
            if validate is None:
                print(f"[Input error] This field cannot be empty. (type {CANCEL_TOKEN} to cancel)")
                continue
        if validate is not None:
            ok, msg = validate(raw)
            if not ok:
                print(f"[Input error] {msg} (type {CANCEL_TOKEN} to cancel)")
                continue
        return raw


def collect_fields(specs):
    """Ask several fields in order. Each spec is (key, label, validator, allow_empty[, secret]).

    Returns a dict of key -> text, or None if the user cancels.
    """
    values = {}
    for spec in specs:
        key, label, validate = spec[0], spec[1], spec[2]
        allow_empty = spec[3] if len(spec) > 3 else False
        secret = spec[4] if len(spec) > 4 else False
        raw = ask(label, validate, allow_empty=allow_empty, secret=secret)
        if raw is None:
            return None
        values[key] = raw
    return values


def confirm(message):
    answer = input(f"{message} Type 'yes' to confirm: ").strip().lower()
    return answer in ("y", "yes")


def print_rows(rows, columns):
    """Print rows as a table. columns: list of (key, header, width)."""
    if not rows:
        print("(no records)")
        return
    header = " | ".join(f"{title:<{width}}" for _, title, width in columns)
    print(header)
    print("-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = "" if row.get(key) is None else str(row.get(key))
            cells.append(f"{value[:width]:<{width}}")
        print(" | ".join(cells))


def login_required(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("[Error] You must log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("[Error] Administrator permission is required for this function.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _match_option(options, choice):
    if choice.isdigit():
        index = int(choice)
        if 1 <= index <= len(options):
            return options[index - 1]
        return None
    for option in options:
        if option.shortcut and choice == option.shortcut:
            return option
    return None


def _run_action(action):
    try:
        action()
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:  # the program must keep running after unexpected errors
        log_error("menu_action", repr(exc))
        print("[Error] An unexpected error occurred. The operation was cancelled.")


def run_menu(title, options, back_label="Back", back_shortcut="b"):
    """Show a menu and dispatch choices until the back option is selected."""
    while True:
        print_header(title)
        for index, option in enumerate(options, start=1):
            tag = f" [{option.shortcut}]" if option.shortcut else ""
            print(f"  {index}. {option.label}{tag}")
        print(f"  0. {back_label} [{back_shortcut}]")
        print("  Type '?' for shortcut help.")
        choice = input("Select an option: ").strip().lower()
        if choice in ("0", back_shortcut):
            return
        if choice == "?":
            help_text.show_shortcut_help()
            continue
        selected = _match_option(options, choice)
        if selected is None:
            print("[Error] Invalid option. Please try again.")
            continue
        _run_action(selected.action)
