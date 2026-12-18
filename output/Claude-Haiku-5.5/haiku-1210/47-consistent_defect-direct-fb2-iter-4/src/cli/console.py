"""Console input and output helpers shared by all menus."""

import getpass

from utils.validators import validator

CANCEL_WORDS = ("/cancel", "/back")
RULE = "=" * 64


class CancelInput(Exception):
    """Raised when the user types /cancel or /back to abandon the current form."""


def read_line(label):
    raw = input(label)
    text = raw.strip()
    if text.lower() in CANCEL_WORDS:
        raise CancelInput()
    return text


def read_secret(label):
    raw = getpass.getpass(label)
    if raw.strip().lower() in CANCEL_WORDS:
        raise CancelInput()
    return raw


def ask(label, allow_empty=False):
    while True:
        text = read_line(f"{label}: ")
        if text or allow_empty:
            return text
        print("  ! This field cannot be empty. (Type /cancel to go back)")


def ask_valid(label, validate, allow_empty=False):
    """Prompt until the validator accepts the input (real-time validation)."""
    while True:
        text = read_line(f"{label}: ")
        if not text and allow_empty:
            return ""
        ok, error = validate(text)
        if ok:
            return text
        print(f"  ! {error} (Type /cancel to go back)")


def ask_optional(label, validate):
    """Return None when the user skips the field, otherwise a validated value."""
    while True:
        text = read_line(f"{label} (Enter to skip): ")
        if not text:
            return None
        ok, error = validate(text)
        if ok:
            return text
        print(f"  ! {error}")


def ask_password(label="Password", confirm_twice=False):
    while True:
        password = read_secret(f"{label} (6-40 characters): ")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  ! {error}")
            continue
        if confirm_twice:
            again = read_secret("Confirm password: ")
            if again != password:
                print("  ! Passwords do not match. Please try again.")
                continue
        return password


def confirm(question):
    """Ask a yes/no question. Only 'y' or 'yes' confirms."""
    answer = read_line(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print(RULE)
    print(f"  {title}")
    print(RULE)


def _cell(value):
    text = "" if value is None else str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def print_table(rows, columns):
    """Print rows as an aligned table. columns is a list of (key, header) pairs."""
    if not rows:
        print("  (no records)")
        return
    headers = [header for _, header in columns]
    body = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [max(len(headers[i]), *(len(line[i]) for line in body)) for i in range(len(columns))]
    print("  " + "  ".join(headers[i].ljust(widths[i]) for i in range(len(columns))))
    print("  " + "  ".join("-" * widths[i] for i in range(len(columns))))
    for line in body:
        print("  " + "  ".join(line[i].ljust(widths[i]) for i in range(len(columns))))
