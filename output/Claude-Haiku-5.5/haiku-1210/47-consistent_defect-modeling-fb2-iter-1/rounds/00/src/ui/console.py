"""Console input helpers with validation, cancellation and formatted output."""
import getpass

from config.settings import CANCEL_TOKEN


class CancelOperation(Exception):
    """Raised when the user types the cancel token (/back) at a prompt."""


def print_title(title):
    print("\n" + "=" * 62)
    print(f" {title}")
    print("=" * 62)


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def _read(text):
    try:
        return input(text)
    except EOFError:
        raise CancelOperation()


def read_choice(prompt="Select an option: "):
    """Read a menu choice. End-of-input is treated as '0' (back/exit)."""
    try:
        return input(prompt).strip().lower()
    except EOFError:
        return "0"


def ask(prompt, validator=None, allow_empty=False, default=None):
    """Ask for text input until it is valid. Raises CancelOperation on the cancel token."""
    while True:
        value = _read(f"{prompt} (type {CANCEL_TOKEN} to cancel): ").strip()
        if value.lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if value == "" and default is not None:
            return default
        if value == "" and allow_empty:
            return ""
        if validator is None:
            if value:
                return value
            print_error("Input cannot be empty.")
            continue
        valid, error = validator(value)
        if valid:
            return value
        print_error(error)


def ask_password(prompt, validator=None, allow_empty=False):
    """Ask for a password without echoing it."""
    while True:
        try:
            raw = getpass.getpass(f"{prompt} (type {CANCEL_TOKEN} to cancel): ")
        except EOFError:
            raise CancelOperation()
        if raw.strip().lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if raw == "" and allow_empty:
            return ""
        if validator is None:
            return raw
        valid, error = validator(raw)
        if valid:
            return raw
        print_error(error)


def confirm(question):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    while True:
        answer = _read(f"{question} [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print_error("Please answer y (yes) or n (no).")


def pause():
    _read("Press Enter to continue...")
