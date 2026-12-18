"""Console helpers: prompts with validation, confirmations, menus and tables."""
import getpass
from collections import namedtuple

from utils.validators import validator

CANCEL_WORD = "/cancel"
MAX_INPUT_LENGTH = 200

MenuItem = namedtuple("MenuItem", ["number", "shortcut", "label", "action"])


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt."""


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_section(title):
    print(f"\n--- {title} ---")


def print_menu(title, items):
    print_title(title)
    for item in items:
        print(f"  [{item.number}] {item.label:<38} shortcut: {item.shortcut}")


def read_choice(items):
    """Read a menu selection by number or shortcut key. Returns the MenuItem or None."""
    raw = input("Select an option: ").strip().lower()
    if raw == "":
        return None
    for item in items:
        if raw == item.number.lower() or raw == item.shortcut.lower():
            return item
    print("Invalid option. Please try again.")
    return None


def ask(prompt, validator_fn=None, optional=False, max_length=MAX_INPUT_LENGTH):
    """Prompt for text until it is valid. Returns '' for skipped optional fields."""
    while True:
        raw = input(f"{prompt}: ").strip()
        if raw.lower() == CANCEL_WORD:
            raise CancelInput()
        if len(raw) > max_length:
            print(f"Input is too long (max {max_length} characters).")
            continue
        if raw == "":
            if optional:
                return ""
            print("Input cannot be empty.")
            continue
        if validator_fn is not None:
            ok, err = validator_fn(raw)
            if not ok:
                print(f"Invalid input: {err}")
                continue
        return raw


def ask_password(prompt, optional=False):
    """Prompt for a password without echo. Returns None for a skipped optional password."""
    while True:
        raw = getpass.getpass(f"{prompt}: ")
        if raw.strip().lower() == CANCEL_WORD:
            raise CancelInput()
        if optional and raw == "":
            return None
        ok, err = validator.validate_password(raw)
        if ok:
            return raw
        print(f"Invalid input: {err}")


def confirm(message):
    """Ask for explicit confirmation. Only 'y' or 'yes' confirms."""
    answer = input(f"{message} Type 'y' to confirm: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("\nPress Enter to continue...")


def print_message(success, message):
    prefix = "[OK]" if success else "[ERROR]"
    print(f"\n{prefix} {message}")


def _text(value):
    if value is None or value == "":
        return "-"
    return str(value)


def print_table(rows, columns, max_width=32):
    """Print dict rows as a table. columns is a list of (key, header) pairs."""
    if not rows:
        print("No records found.")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, min(len(_text(row.get(key))), max_width))
        widths.append(width)
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        cells = []
        for (key, _), width in zip(columns, widths):
            text = _text(row.get(key))
            if len(text) > width:
                text = text[:width - 3] + "..." if width > 3 else text[:width]
            cells.append(text.ljust(width))
        print("  ".join(cells).rstrip())
    print(f"{len(rows)} record(s).")
