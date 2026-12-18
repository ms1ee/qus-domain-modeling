"""Console helpers: validated input, password input, confirmations and messages."""
import getpass

from utils.validators import validator

CANCEL_WORD = "/back"
MAX_INPUT_LENGTH = 200


class ExitRequested(Exception):
    """Raised to leave the whole program (end of input, Ctrl+C, or exit)."""


def read_input(prompt=""):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def ask_text(label, check, allow_empty=False):
    """Prompt until check(value) passes. Returns the text, '' if skipped, or None if cancelled."""
    hint = f"type {CANCEL_WORD} to cancel"
    if allow_empty:
        hint += ", press Enter to skip"
    while True:
        value = read_input(f"{label} ({hint}): ")
        if value.lower() == CANCEL_WORD:
            return None
        if value == "":
            if allow_empty:
                return ""
            print("Input error: this field cannot be empty.")
            continue
        if len(value) > MAX_INPUT_LENGTH:
            print(f"Input error: input is too long (max {MAX_INPUT_LENGTH} characters).")
            continue
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            print("Input error: control characters are not allowed.")
            continue
        ok, message = check(value)
        if ok:
            return value
        print(f"Input error: {message}")


def collect_fields(specs):
    """specs: list of (label, check, allow_empty). Returns list of values or None if cancelled."""
    results = []
    for label, check, allow_empty in specs:
        value = ask_text(label, check, allow_empty)
        if value is None:
            return None
        results.append(value)
    return results


def ask_password(label="Password", validate=True, allow_empty=False):
    """Read a password without echo. Returns the password, '' if skipped."""
    while True:
        try:
            value = getpass.getpass(f"{label}: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitRequested()
        if value == "" and allow_empty:
            return ""
        if not validate:
            return value
        ok, message = validator.validate_password(value)
        if ok:
            return value
        print(f"Input error: {message}")


def confirm(question):
    answer = read_input(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    read_input("Press Enter to continue...")


def print_title(text):
    print()
    print(f"--- {text} ---")


def print_success(message):
    print(f"[SUCCESS] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def report(ok, message):
    """Show the outcome of an operation and wait for the user to acknowledge it."""
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()
