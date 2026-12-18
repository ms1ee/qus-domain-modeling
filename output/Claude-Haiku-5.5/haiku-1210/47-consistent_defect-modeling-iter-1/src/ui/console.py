"""Console helpers: validated prompts, confirmations, tables and messages."""
import getpass

from utils.validators import validator


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt."""


class ExitRequested(Exception):
    """Raised when the user asks to quit the program."""


INPUT_FORMAT_HELP = """
Input format instructions:
  Student ID : 1-20 letters or digits, no spaces or special characters.
  Name       : 1-20 characters; Chinese or English letters, spaces, '.', '-', apostrophe.
  Password   : 6-40 characters (stored only as an MD5 hash).
  Contact    : optional, up to 30 characters; digits, letters, + - ( ) @ . and spaces.
  Book ID    : 1-30 characters; letters, digits and hyphen (ISBN recommended).
  Book title : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.
  Dates      : YYYY-MM-DD (e.g. 2024-03-15); must be a real calendar date.
  Quantities : non-negative whole numbers.
  At any prompt: /cancel returns to the previous menu, /help shows this text.
"""


def read_choice(prompt="Select an option"):
    try:
        return input(f"{prompt}: ").strip().lower()
    except EOFError:
        raise ExitRequested()


def ask(message, allow_empty=False):
    """Prompt for text with validation of empty input and special commands."""
    while True:
        try:
            raw = input(f"{message}: ")
        except EOFError:
            raise ExitRequested()
        value = raw.strip()
        lowered = value.lower()
        if lowered == "/cancel":
            raise CancelInput()
        if lowered == "/help":
            print(INPUT_FORMAT_HELP)
            continue
        if not value and not allow_empty:
            print("  [ERROR] Input cannot be empty. (Type /cancel to go back.)")
            continue
        return value


def ask_password(message, allow_empty=False):
    """Prompt for a password without echoing it."""
    while True:
        try:
            raw = getpass.getpass(f"{message}: ")
        except EOFError:
            raise ExitRequested()
        if raw == "/cancel":
            raise CancelInput()
        if not raw and not allow_empty:
            print("  [ERROR] Password cannot be empty.")
            continue
        return raw


def ask_int(message, allow_empty=False):
    """Prompt for a non-negative integer. Returns None when left blank (if allowed)."""
    while True:
        value = ask(message, allow_empty=allow_empty)
        if value == "":
            return None
        ok, error = validator.validate_non_negative_int(value, "Quantity")
        if ok:
            return int(value)
        print(f"  [ERROR] {error}")


def confirm(message):
    """Ask a yes/no question. Returns True only on explicit 'y'/'yes'."""
    while True:
        answer = ask(f"{message} [y/N]", allow_empty=True).lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("  [ERROR] Please answer 'y' or 'n'.")


def pause():
    try:
        input("\nPress Enter to continue...")
    except EOFError:
        raise ExitRequested()


def print_title(title):
    print()
    print("-" * 64)
    print(f" {title}")
    print("-" * 64)


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    text_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], min(len(cell), 40))
    line = " | ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print("  " + line)
    print("  " + "-" * len(line))
    for row in text_rows:
        print("  " + " | ".join(cell[:40].ljust(widths[i]) for i, cell in enumerate(row)))


def show_result(ok, message):
    tag = "[OK]" if ok else "[ERROR]"
    print(f"  {tag} {message}")
