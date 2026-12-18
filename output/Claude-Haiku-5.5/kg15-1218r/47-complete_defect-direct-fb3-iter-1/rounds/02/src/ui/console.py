"""Console helpers: validated prompts, confirmations, titles and table printing."""
import getpass

from utils.validators import MAX_INPUT_LENGTH, validator

CANCEL_WORD = "cancel"


class CancelOperation(Exception):
    """Raised when the user types 'cancel' at a prompt."""


def prompt(text=""):
    return input(text).strip()


def read_password(label):
    """Read a password without echoing it when a terminal is available."""
    try:
        return getpass.getpass(label)
    except OSError:
        return input(label)


def ask(label, check=None, optional=False):
    """Prompt until a valid value is entered. Returns the stripped text ('' if optional and skipped)."""
    while True:
        raw = prompt(f"{label}: ")
        if raw.lower() == CANCEL_WORD:
            raise CancelOperation()
        if len(raw) > MAX_INPUT_LENGTH:
            print(f"  Input is too long (maximum {MAX_INPUT_LENGTH} characters).")
            continue
        if not raw:
            if optional:
                return ""
            print("  Input cannot be empty. Type 'cancel' to abort.")
            continue
        if check is not None:
            ok, error = check(raw)
            if not ok:
                print(f"  Invalid input: {error} Type 'cancel' to abort.")
                continue
        return raw


def ask_password(label):
    """Prompt for a password (hidden input) and validate it."""
    while True:
        raw = read_password(f"{label}: ")
        if raw.lower() == CANCEL_WORD:
            raise CancelOperation()
        ok, error = validator.validate_password(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error} Type 'cancel' to abort.")


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = prompt(f"{message} Type 'yes' to confirm: ").lower()
    return answer in ("yes", "y")


def print_title(title):
    line = "=" * 60
    print(f"\n{line}\n {title}\n{line}")


def _format_cell(value):
    if value is None or value == "":
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _truncate(text, width):
    return text if len(text) <= width else text[: width - 3] + "..."


def print_table(rows, columns, empty_message="No records found."):
    """Print rows (dict-like) as a table. columns is a list of (key, header) tuples."""
    if not rows:
        print(f"  {empty_message}")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, min(len(_format_cell(row.get(key))), 30))
        widths.append(min(width, 30))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        cells = [_truncate(_format_cell(row.get(key)), width).ljust(width)
                 for (key, _), width in zip(columns, widths)]
        print("  " + "  ".join(cells))
    print()
