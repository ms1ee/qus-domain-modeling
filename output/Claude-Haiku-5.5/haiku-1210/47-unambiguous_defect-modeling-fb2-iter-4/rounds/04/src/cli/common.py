"""Shared CLI helpers: menu navigation, prompts, confirmation and tables."""
import getpass

from cli.help_info import show_help_menu
from utils.logger import log_error
from utils.validators import validator

CANCEL_WORD = "/cancel"
SEPARATOR = "=" * 64


class MenuSignal(Exception):
    """Base class for navigation control flow (not errors)."""


class BackToPrevious(MenuSignal):
    """Return to the previous menu level."""


class ReturnToMain(MenuSignal):
    """Return to the main menu."""


class QuitProgram(MenuSignal):
    """Exit the program."""


class CancelOperation(Exception):
    """User typed /cancel at a prompt."""


def print_title(title):
    print("\n" + SEPARATOR)
    print(f" {title}")
    print(SEPARATOR)


def _fmt(value):
    if value is None or value == "":
        return "-"
    return str(value)


def print_table(headers, rows):
    if not rows:
        print("(no records)")
        return
    str_rows = [[_fmt(c) for c in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in str_rows:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def read_input(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise QuitProgram()


def ask(prompt, validator=None, required=True, allow_empty=False):
    """Prompt until a valid value is entered. '/cancel' aborts the operation."""
    while True:
        raw = read_input(prompt)
        if raw.lower() == CANCEL_WORD:
            raise CancelOperation()
        if raw == "":
            if allow_empty:
                return ""
            if validator is None:
                if required:
                    print("This field is required.")
                    continue
                return ""
        if validator is None:
            return raw
        ok, msg = validator(raw)
        if ok:
            return raw
        print(f"Invalid input: {msg}")


def ask_secret(prompt, validator=None, allow_empty=False):
    """Hidden password prompt with optional validation."""
    while True:
        try:
            raw = getpass.getpass(prompt)
        except EOFError:
            raise QuitProgram()
        if raw == CANCEL_WORD:
            raise CancelOperation()
        if raw == "" and allow_empty:
            return ""
        if validator is None:
            return raw
        ok, msg = validator(raw)
        if ok:
            return raw
        print(f"Invalid input: {msg}")


def ask_new_password():
    while True:
        pwd = ask_secret("Password (6-20 characters): ", validator.validate_password)
        confirm_pwd = ask_secret("Confirm password: ")
        if pwd == confirm_pwd:
            return pwd
        print("Passwords do not match. Please try again.")


def ask_yes_no(prompt):
    return read_input(prompt + " (y/n): ").lower() in ("y", "yes")


def confirm(message):
    """Critical-action confirmation: user must type 'yes'."""
    answer = read_input(f"{message} Type 'yes' to confirm: ").lower()
    return answer == "yes"


def _run_handler(handler):
    try:
        handler()
    except CancelOperation:
        print("Operation cancelled.")
    except MenuSignal:
        raise
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("CLI", f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. The operation was not completed; details were logged.")


def run_menu(title, options, allow_back=True):
    """Display a menu.

    options: list of (key, shortcut_alias_or_None, label, handler).
    Global keys: h = help, b = back, m = main menu, q = quit.
    """
    while True:
        print_title(title)
        for key, alias, label, _ in options:
            hint = f"   (shortcut: {alias})" if alias else ""
            print(f"  [{key}] {label}{hint}")
        nav = "  [h] Help   "
        if allow_back:
            nav += "[b] Back   "
        nav += "[m] Main menu   [q] Quit"
        print(nav)
        choice = read_input("Select an option: ").lower()
        if choice == "":
            continue
        if choice == "h":
            show_help_menu()
            continue
        if choice == "b" and allow_back:
            raise BackToPrevious()
        if choice == "m":
            raise ReturnToMain()
        if choice == "q":
            raise QuitProgram()
        for key, alias, _, handler in options:
            if choice == key.lower() or (alias and choice == alias.lower()):
                _run_handler(handler)
                break
        else:
            print("Unknown option. Enter a number or shortcut, or h for help.")
