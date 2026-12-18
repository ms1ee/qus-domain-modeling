"""Console helpers: prompts, validation loops, messages, tables and permission guards."""
import functools
import getpass

from services.auth_service import auth_service
from utils.validators import validator

CANCEL_WORDS = (":back", ":b", ":cancel")


class CancelInput(Exception):
    """Raised when the user types ':back' to cancel the current form."""


class ExitProgram(Exception):
    """Raised when the user chooses to exit or input is closed."""


def ask(prompt):
    """Read a line of input. Raises CancelInput for ':back' and ExitProgram on end-of-input."""
    try:
        raw = input(prompt)
    except EOFError as exc:
        raise ExitProgram() from exc
    value = raw.strip()
    if value.lower() in CANCEL_WORDS:
        raise CancelInput()
    return value


def ask_password(prompt="Password: "):
    try:
        raw = getpass.getpass(prompt)
    except EOFError as exc:
        raise ExitProgram() from exc
    if raw.strip().lower() in CANCEL_WORDS:
        raise CancelInput()
    return raw


def ask_validated(prompt, check, allow_empty=False):
    """Re-prompt until the value passes check. Empty input is accepted if allow_empty."""
    while True:
        value = ask(prompt)
        if not value and allow_empty:
            return ""
        ok, message = check(value)
        if ok:
            return value
        print_error(message)


def ask_required(prompt, check=None):
    """Re-prompt until a non-empty value (optionally passing check) is entered."""
    while True:
        value = ask(prompt)
        if not value:
            print_error("This field cannot be empty.")
            continue
        if check is None:
            return value
        ok, message = check(value)
        if ok:
            return value
        print_error(message)


def ask_new_password():
    """Prompt for a new password twice and validate it."""
    while True:
        password = ask_password("New password (6-32 characters, no spaces): ")
        ok, message = validator.validate_password(password)
        if not ok:
            print_error(message)
            continue
        if ask_password("Confirm password: ") != password:
            print_error("Passwords do not match. Please try again.")
            continue
        return password


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = ask(f"{message} Type 'y' to confirm, anything else to cancel: ")
    return answer.lower() in ("y", "yes")


def pause():
    try:
        input("Press Enter to continue...")
    except EOFError as exc:
        raise ExitProgram() from exc


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_ok(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def print_result(success, message):
    if success:
        print_ok(message)
    else:
        print_error(message)


def _cell(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header) pairs."""
    if not rows:
        print_info("No records found.")
        return
    widths = []
    for key, header in columns:
        longest = max((len(_cell(row.get(key))) for row in rows), default=0)
        widths.append(min(max(len(header), longest), 40))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        line = "  ".join(
            _cell(row.get(key))[:width].ljust(width) for (key, _), width in zip(columns, widths)
        )
        print(line)


def ensure_logged_in():
    if not auth_service.is_logged_in():
        print_error("You must be logged in to perform this action.")
        return False
    return True


def ensure_admin():
    if not auth_service.is_admin():
        print_error("Permission denied: administrator privileges are required.")
        return False
    return True


def admin_only(func):
    """Decorator: run the function only if the session belongs to an administrator."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not ensure_admin():
            pause()
            return None
        return func(*args, **kwargs)
    return wrapper


def logged_in_only(func):
    """Decorator: run the function only if someone is logged in."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not ensure_logged_in():
            pause()
            return None
        return func(*args, **kwargs)
    return wrapper
