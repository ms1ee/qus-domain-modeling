"""Shared command-line helpers: input handling, navigation, menus and tables."""
import getpass

from services.auth_service import auth_service
from utils.validators import validator

NAV_BACK = "/b"
NAV_HELP = "/h"
NAV_EXIT = "/x"


class BackToMenu(Exception):
    """Raised when the user types /b to return to the previous menu."""


class ExitProgram(Exception):
    """Raised when the user asks to leave the program."""


def read_input(prompt_text="> "):
    """Read one line with navigation shortcuts (/b, /h, /x) handled."""
    while True:
        try:
            raw = input(prompt_text)
        except EOFError:
            raise ExitProgram()
        except KeyboardInterrupt:
            print()
            raise ExitProgram()
        value = raw.strip()
        lowered = value.lower()
        if lowered == NAV_BACK:
            raise BackToMenu()
        if lowered == NAV_EXIT:
            raise ExitProgram()
        if lowered == NAV_HELP:
            from cli.help_menu import show_shortcut_help
            show_shortcut_help()
            continue
        return value


def read_secret(prompt_text="Password: "):
    """Read a password without echoing it."""
    try:
        raw = getpass.getpass(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    if raw.strip().lower() == NAV_BACK:
        raise BackToMenu()
    return raw


def ask_validated(label, check, optional=False):
    """Prompt until the value passes check(value) -> (ok, msg). Optional empty input -> None."""
    while True:
        suffix = " (optional, Enter to skip)" if optional else ""
        value = read_input(f"{label}{suffix}: ")
        if optional and value == "":
            return None
        ok, msg = check(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def ask_new_password():
    """Ask for a new password twice and validate it."""
    while True:
        first = read_secret("New password: ")
        ok, msg = validator.validate_password(first)
        if not ok:
            print(f"  [!] {msg}")
            continue
        second = read_secret("Confirm password: ")
        if first != second:
            print("  [!] Passwords do not match. Please try again.")
            continue
        return first


def confirm(question):
    """Ask for explicit confirmation of a critical operation."""
    answer = read_input(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def ensure_admin():
    """Permission check used by administrator-only actions."""
    if not auth_service.is_admin():
        print("Permission denied: administrator rights are required for this action.")
        return False
    return True


def print_header(title):
    print()
    print("-" * 64)
    print(f" {title}")
    print("-" * 64)


def _cell(value):
    text = "" if value is None else str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def print_table(headers, rows):
    """Print rows as an aligned text table."""
    if not rows:
        print("  (no records found)")
        return
    table = [[_cell(value) for value in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in table:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))
    print("  " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in table:
        print("  " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def print_menu(title, options, top_level):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)
    for key, alias, label, _handler in options:
        shortcut = f"{key}/{alias}" if alias else key
        print(f"  [{shortcut}] {label}")
    back_label = "Exit" if top_level else "Back"
    print(f"  [0] {back_label}   [h] Help   [q] Quit program")
    print("-" * 64)
    print("Shortcuts: /b = back, /h = help, /x = exit (usable at any input prompt)")


def run_menu(title, options, top_level=False):
    """Run a menu loop.

    options: list of (key, alias, label, handler). Handler is called without arguments.
    Returns when the user chooses 0 (back/exit).
    """
    from cli.help_menu import show_help_menu

    while True:
        print_menu(title, options, top_level)
        try:
            choice = read_input("Select an option: ").lower()
        except BackToMenu:
            if top_level:
                continue
            return
        if choice == "0":
            return
        if choice == "q":
            raise ExitProgram()
        if choice == "h":
            show_help_menu()
            continue
        selected = None
        for option in options:
            if choice and choice in (option[0], option[1]):
                selected = option
                break
        if selected is None:
            print("  [!] Invalid option. Please choose a number from the menu.")
            continue
        try:
            selected[3]()
        except BackToMenu:
            continue
