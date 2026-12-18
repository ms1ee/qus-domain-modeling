"""Shared console helpers: menus, validated prompts, confirmations and tables."""
import getpass

from utils.logger import log_error
from utils.validators import validator

CANCEL_KEY = "b"


class MainMenuRequested(Exception):
    """Raised when the user presses 'q' to return to the main menu."""


class Cancelled(Exception):
    """Raised when the user types 'b' at an input prompt."""


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_menu(title, options):
    print_header(title)
    for key, label, _handler in options:
        print(f"  [{key}] {label}")
    print("  " + "-" * 40)
    print("  [b] Back   [h] Help   [q] Main menu")


def read_choice(prompt="Enter your choice: ") -> str:
    return input(prompt).strip().lower()


def run_menu(title, options):
    """Run a menu loop. options is a list of (key, label, handler).

    Shortcut keys: option numbers, b = back, h = help, q = main menu.
    """
    while True:
        print_menu(title, options)
        choice = read_choice()
        if choice in ("b", "0"):
            return
        if choice == "q":
            raise MainMenuRequested()
        if choice == "h":
            from cli.help_info import show_help_menu  # lazy import avoids a cycle

            show_help_menu()
            continue
        selected = next((opt for opt in options if opt[0] == choice), None)
        if selected is None:
            print("  ! Invalid option. Enter a number shown in the menu, or h for help.")
            continue
        try:
            selected[2]()
        except Cancelled:
            print("  Operation cancelled.")
        except (MainMenuRequested, EOFError):
            raise
        except Exception as exc:  # keep the program running on unexpected failures
            log_error("MENU", f"{title}: {exc!r}")
            print("  ! An unexpected error occurred. The operation was aborted; the system is still running.")


def ask(label, required=True) -> str:
    """Prompt for text. Typing 'b' raises Cancelled."""
    while True:
        value = input(f"{label}: ").strip()
        if value.lower() == CANCEL_KEY:
            raise Cancelled()
        if value or not required:
            return value
        print("  ! This field cannot be empty (or type 'b' to cancel).")


def ask_valid(label, validate, required=True) -> str:
    """Prompt until the value passes validate(value) -> (bool, str)."""
    while True:
        value = ask(label, required=required)
        if not value:
            return ""
        ok, msg = validate(value)
        if ok:
            return value
        print(f"  ! {msg} Try again or type 'b' to cancel.")


def read_secret(label) -> str:
    return getpass.getpass(f"{label}: ")


def ask_password(label) -> str:
    """Prompt for a password (hidden input) that satisfies the password rules."""
    while True:
        value = read_secret(label)
        if value.strip().lower() == CANCEL_KEY:
            raise Cancelled()
        ok, msg = validator.validate_password(value)
        if ok:
            return value
        print(f"  ! {msg} Try again or type 'b' to cancel.")


def confirm(message) -> bool:
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("Press Enter to continue...")


def show_result(success, message):
    print(("  [OK] " if success else "  [FAILED] ") + message)


def print_table(headers, rows):
    texts = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in texts:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    fmt = "  " + "  ".join(f"{{:<{width}}}" for width in widths)
    print(fmt.format(*headers))
    print("  " + "  ".join("-" * width for width in widths))
    for row in texts:
        print(fmt.format(*row))
