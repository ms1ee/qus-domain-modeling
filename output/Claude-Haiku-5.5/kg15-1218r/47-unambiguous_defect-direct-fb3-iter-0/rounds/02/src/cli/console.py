"""Console helpers: validated prompts, secure password entry, confirmations and tables."""
import getpass

from utils.validators import validator

CANCEL_TOKEN = "/cancel"


class ExitRequested(Exception):
    """Raised to leave the whole application."""


def prompt(message):
    try:
        return input(f"{message}: ").strip()
    except EOFError:
        raise ExitRequested()


def print_header(title):
    print()
    print("=" * 70)
    print(f" {title}")
    print("=" * 70)


def read_valid(message, validate):
    """Ask until the input passes validate(value). Returns the value, or None if cancelled."""
    while True:
        value = prompt(f"{message} (or {CANCEL_TOKEN} to cancel)")
        if value.lower() == CANCEL_TOKEN:
            return None
        valid, error = validate(value)
        if valid:
            return value
        print(f"  [Input error] {error}")


def read_password(message="Password", confirm_entry=True):
    """Ask for a new password (hidden input, validated). Returns the password or None if cancelled."""
    while True:
        try:
            first = getpass.getpass(f"{message} (or {CANCEL_TOKEN} to cancel): ")
        except EOFError:
            raise ExitRequested()
        if first.strip().lower() == CANCEL_TOKEN:
            return None
        valid, error = validator.validate_password(first)
        if not valid:
            print(f"  [Input error] {error}")
            continue
        if confirm_entry:
            try:
                second = getpass.getpass("Confirm password: ")
            except EOFError:
                raise ExitRequested()
            if second != first:
                print("  [Input error] Passwords do not match. Please try again.")
                continue
        return first


def read_login_password():
    """Hidden password prompt for login. Returns the password or None if cancelled."""
    try:
        value = getpass.getpass(f"Password (or {CANCEL_TOKEN} to cancel): ")
    except EOFError:
        raise ExitRequested()
    if value.strip().lower() == CANCEL_TOKEN:
        return None
    return value


def confirm(message):
    """Yes/no confirmation for critical operations."""
    while True:
        answer = prompt(f"{message} [y/n]").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  Please answer y or n.")


def report(success, message):
    print(f"  [{'SUCCESS' if success else 'FAILED'}] {message}")


def pause():
    try:
        input("Press Enter to continue...")
    except EOFError:
        raise ExitRequested()


def print_table(rows, columns):
    """Print rows as a text table. columns: list of (key, label, width)."""
    header = " | ".join(label.ljust(width) for _, label, width in columns)
    print(header)
    print("-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key, "")
            text = "" if value is None else str(value)
            if len(text) > width:
                text = text[:max(width - 1, 0)] + "~"
            cells.append(text.ljust(width))
        print(" | ".join(cells))
    print(f"Total: {len(rows)} record(s)")
