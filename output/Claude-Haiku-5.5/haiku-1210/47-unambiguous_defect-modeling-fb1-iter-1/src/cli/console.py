"""Shared console helpers: prompts, validated input, menus, confirmations and tables."""
import getpass

from services.auth_service import auth_service
from utils.logger import log_error, log_operation
from utils.validators import validator

SEPARATOR = "=" * 64


class ExitProgram(Exception):
    """Raised when the user chooses to quit the program."""


def print_header(title):
    print()
    print(SEPARATOR)
    print(f" {title}")
    print(SEPARATOR)


def print_message(success, message):
    print(("[OK] " if success else "[ERROR] ") + message)


def prompt(label):
    return input(f"{label}: ").strip()


def read_password(label):
    try:
        return getpass.getpass(f"{label}: ")
    except (OSError, RuntimeError):
        return input(f"{label}: ")


def ask_valid(label, check, allow_empty=False):
    """Prompt until the value passes check(value) -> (bool, message)."""
    while True:
        value = prompt(label)
        if allow_empty and value == "":
            return ""
        ok, message = check(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def ask_update_value(label, check):
    """Optional value for updates: Enter keeps the current value (returns None)."""
    while True:
        value = prompt(f"{label} (Enter to keep current)")
        if value == "":
            return None
        ok, message = check(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def ask_new_password(label="Password (6-20 characters)"):
    while True:
        password = read_password(label)
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {message}")
            continue
        if read_password("Confirm password") != password:
            print("  Passwords do not match. Please try again.")
            continue
        return password


def confirm(question):
    answer = prompt(f"{question} Type 'yes' to confirm, anything else to cancel").lower()
    return answer in ("yes", "y")


def _cell(value, limit=30):
    text = "" if value is None else str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def print_table(rows, columns):
    if not rows:
        print("  (no records found)")
        return
    cells = [[_cell(row.get(col)) for col in columns] for row in rows]
    widths = [max(len(col), *(len(line[i]) for line in cells)) for i, col in enumerate(columns)]
    header = " | ".join(col.ljust(width) for col, width in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for line in cells:
        print("  " + " | ".join(value.ljust(width) for value, width in zip(line, widths)))
    print(f"  Total: {len(rows)} record(s)")


def show_shortcut_help():
    print_header("Shortcut keys")
    print("  Type the menu number or the letter shown in brackets, e.g. '1' or 'w'.")
    print("  0 / b : go back to the previous menu")
    print("  h     : show help for the current menu")
    print("  q     : quit the program from any menu")


def run_menu(title, options, allow_back=True, help_handler=None):
    """Display a menu until the user goes back.

    options: list of (shortcut_key, label, handler) tuples.
    """
    while True:
        print_header(title)
        for number, (key, label, _handler) in enumerate(options, start=1):
            print(f"  {number}. {label} [{key}]")
        if allow_back:
            print("  0. Back [b]")
        print("  h. Help    q. Quit")
        choice = prompt("Select an option").lower()
        if allow_back and choice in ("0", "b"):
            return
        if choice == "q":
            raise ExitProgram()
        if choice == "h":
            (help_handler or show_shortcut_help)()
            continue
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(options):
                selected = options[index - 1]
        else:
            for option in options:
                if option[0] == choice:
                    selected = option
                    break
        if selected is None:
            print_message(False, "Unknown option. Please try again.")
            continue
        try:
            selected[2]()
        except (ExitProgram, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"menu:{title}", repr(exc))
            print_message(False, "An unexpected error occurred. The operation was cancelled.")


def require_login():
    if not auth_service.is_logged_in():
        print_message(False, "You must log in first.")
        return False
    return True


def require_admin():
    if not require_login():
        return False
    if not auth_service.is_admin():
        log_operation("access_denied", auth_service.current_user["StudentId"], "administrator function")
        print_message(False, "Access denied: administrator privileges are required.")
        return False
    return True


def current_student_id():
    return auth_service.current_user["StudentId"]
