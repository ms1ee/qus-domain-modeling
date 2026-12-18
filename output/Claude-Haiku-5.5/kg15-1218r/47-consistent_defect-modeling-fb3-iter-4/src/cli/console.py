"""Shared console helpers: prompts, validated input, confirmations, menus and permission guards."""
import functools
import getpass
from dataclasses import dataclass
from typing import Callable, Optional

from services.auth_service import auth_service
from utils.logger import log_error
from utils.validators import validator

CANCEL_TOKEN = "/back"


class ExitProgram(Exception):
    """Raised to leave the whole application."""


@dataclass
class MenuOption:
    label: str
    action: Callable[[], None]
    shortcut: str = ""


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask_password(prompt: str = "Password: ") -> str:
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def print_header(title: str) -> None:
    print("\n" + "=" * 64)
    print(title.center(64))
    print("=" * 64)


def print_success(message: str) -> None:
    print(f"[OK] {message}")


def print_error(message: str) -> None:
    print(f"[ERROR] {message}")


def print_info(message: str) -> None:
    print(f"[INFO] {message}")


def pause() -> None:
    ask("\nPress Enter to continue...")


def print_result(success: bool, message: str) -> None:
    if success:
        print_success(message)
    else:
        print_error(message)


def ask_valid(label: str, validate_fn, optional: bool = False, default: str | None = None) -> Optional[str]:
    """Prompt until the input is valid.

    Returns the text, "" for a skipped optional field, the default when Enter is pressed,
    or None when the user types /back to cancel.
    """
    hint = ""
    if default:
        hint += f" [default: {default}]"
    elif optional:
        hint += " (Enter to skip)"
    while True:
        raw = ask(f"{label}{hint} [{CANCEL_TOKEN} to cancel]: ")
        if raw == CANCEL_TOKEN:
            return None
        if raw == "":
            if default is not None:
                return default
            if optional:
                return ""
        valid, message = validate_fn(raw)
        if valid:
            return raw
        print_error(message)


def ask_new_password() -> Optional[str]:
    """Ask for a new password twice. Returns None if the user leaves the input empty."""
    print_info("Password must be 6-40 characters. Leave empty to cancel.")
    while True:
        first = ask_password("New password (hidden): ")
        if first == "":
            return None
        valid, message = validator.validate_password(first)
        if not valid:
            print_error(message)
            continue
        second = ask_password("Confirm password (hidden): ")
        if second != first:
            print_error("The two passwords do not match. Please try again.")
            continue
        return first


def ask_confirm(message: str) -> bool:
    answer = ask(f"{message} Type 'yes' to confirm: ").lower()
    return answer == "yes"


def admin_required(func):
    """Decorator: verify administrator permission before running a menu action."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print_error("Administrator permission is required for this operation.")
            return None
        return func(*args, **kwargs)
    return wrapper


def login_required(func):
    """Decorator: verify that a user is logged in before running a menu action."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print_error("Please log in first.")
            return None
        return func(*args, **kwargs)
    return wrapper


def run_action(action: Callable[[], None]) -> None:
    """Run a menu action; unexpected exceptions are logged and never crash the program."""
    try:
        action()
    except ExitProgram:
        raise
    except Exception as exc:  # noqa: BLE001 - the menu must stay alive
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print_error("An unexpected problem occurred. The operation was cancelled; the system is still running.")


def run_menu(title: str, options: list[MenuOption], back_label: str = "Back to previous menu") -> None:
    """Show a numbered menu with shortcut letters until the user goes back or quits."""
    while True:
        print_header(title)
        for index, option in enumerate(options, start=1):
            hint = f"  [{option.shortcut}]" if option.shortcut else ""
            print(f"  {index}. {option.label}{hint}")
        print(f"  0. {back_label}  [b]")
        print("  h. Help        q. Quit program")
        choice = ask("\nSelect an option: ").lower()

        if choice in ("0", "b"):
            return
        if choice == "q":
            raise ExitProgram()
        if choice == "h":
            from cli.help_info import show_help
            show_help()
            continue

        selected = None
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            selected = options[int(choice) - 1]
        else:
            for option in options:
                if option.shortcut and option.shortcut == choice:
                    selected = option
                    break
        if selected is None:
            print_error("Invalid option. Enter a number, a shortcut letter, h for help, or 0 to go back.")
            continue
        run_action(selected.action)
