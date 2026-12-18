"""Console helpers: validated prompts, confirmations, and table printing."""
import getpass

from utils.validators import validator


class ControlSignal(Exception):
    """Base class for navigation signals raised through the menu system."""


class CancelInput(ControlSignal):
    """Raised when the user types 'cancel' at a prompt."""


class LogoutRequested(ControlSignal):
    """Raised to return from a logged-in dashboard to the main menu."""


class ExitRequested(ControlSignal):
    """Raised to terminate the program."""


def ask(label, check=None, allow_empty=False, secret=False) -> str:
    """Prompt until the value passes the check. Type 'cancel' to abort (not for passwords)."""
    while True:
        raw = getpass.getpass(f"{label}: ") if secret else input(f"{label}: ")
        value = raw.strip()
        if not secret and value.lower() == "cancel":
            raise CancelInput()
        if not value:
            if allow_empty:
                return ""
            print("  ! This field cannot be empty.")
            continue
        if check is None:
            return value
        ok, error = check(value)
        if ok:
            return value
        print(f"  ! {error}")


def ask_new_password() -> str:
    """Ask for a new password twice and verify the strength rules."""
    while True:
        password = ask("New password (6-20 characters, no spaces)", validator.validate_password, secret=True)
        repeat = getpass.getpass("Confirm password: ")
        if password == repeat:
            return password
        print("  ! Passwords do not match. Please try again.")


def confirm(message) -> bool:
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def print_line(char="=", width=72) -> None:
    print(char * width)


def print_table(headers, rows) -> None:
    if not rows:
        print("  (no records)")
        return
    text_rows = [["" if cell is None else str(cell)[:40] for cell in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = " | ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in text_rows:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
