"""Input/output helpers and permission guards shared by all menus."""
from services.auth_service import auth_service
from utils.validators import validator


class ExitProgram(Exception):
    """Raised to terminate the whole application."""


class CancelInput(Exception):
    """Raised when the user types 'cancel' at a prompt."""


def prompt(message: str) -> str:
    """Read one line. Raises ExitProgram on end-of-input and CancelInput on 'cancel'."""
    try:
        value = input(message)
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise ExitProgram()
    value = value.strip()
    if value.lower() == "cancel":
        raise CancelInput()
    return value


def ask(label, check=None, optional=False) -> str:
    """Prompt until a valid value is entered (real-time validation)."""
    while True:
        value = prompt(f"{label}: ")
        if not value:
            if optional:
                return ""
            print("  This field cannot be empty. Type 'cancel' to abort.")
            continue
        if check is None:
            return value
        ok, message = check(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def ask_update(label, check, allow_clear=True):
    """Prompt for an optional update. Enter keeps the value (None); '-' clears it ('')."""
    while True:
        hint = " [Enter = keep, '-' = clear]" if allow_clear else " [Enter = keep]"
        value = prompt(f"{label}{hint}: ")
        if not value:
            return None
        if value == "-" and allow_clear:
            return ""
        ok, message = check(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def ask_new_password() -> str:
    """Ask for a password twice and make sure both entries match."""
    while True:
        password = ask("New password (6-20 characters)", validator.validate_password)
        if prompt("Confirm password: ") == password:
            return password
        print("  Passwords do not match. Please try again.")


def confirm(message: str) -> bool:
    """Ask for explicit confirmation of a critical action."""
    answer = prompt(f"{message} Type 'yes' to confirm: ")
    return answer.lower() == "yes"


def print_table(records, columns):
    """Print records as a text table. columns: list of (key, header, width)."""
    if not records:
        print("  No records found.")
        return
    header = " | ".join(title.ljust(width) for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for record in records:
        cells = []
        for key, _, width in columns:
            value = "" if record.get(key) is None else str(record.get(key))
            if len(value) > width:
                value = value[:width - 3] + "..." if width > 3 else value[:width]
            cells.append(value.ljust(width))
        print("  " + " | ".join(cells))
    print(f"  Total: {len(records)} record(s)")


def ensure_logged_in() -> bool:
    if auth_service.current_user is None:
        print("You must log in first.")
        return False
    return True


def ensure_admin() -> bool:
    if not auth_service.is_admin():
        print("Permission denied: administrator rights are required for this function.")
        return False
    return True
