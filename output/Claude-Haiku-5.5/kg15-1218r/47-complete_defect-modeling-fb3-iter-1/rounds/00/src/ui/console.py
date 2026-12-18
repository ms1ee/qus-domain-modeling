"""Console input helpers and output formatting."""

from typing import Callable, Optional, Sequence

CANCEL_COMMAND = "/cancel"
MAX_INPUT_LENGTH = 200


class CancelAction(Exception):
    """Raised when the user types /cancel to abandon the current operation."""


class ExitProgram(Exception):
    """Raised to terminate the whole application."""


def read_input(label):
    """Read one line. Raises CancelAction for /cancel and ExitProgram at end of input."""
    try:
        raw = input(label)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    text = raw.strip()
    if text.lower() == CANCEL_COMMAND:
        raise CancelAction()
    return text


def prompt_text(label, validate: Optional[Callable] = None, allow_empty=False,
                max_length=MAX_INPUT_LENGTH):
    """Prompt until a valid value is entered. Empty input returns '' when allow_empty."""
    while True:
        value = read_input(f"{label}: ")
        if not value:
            if allow_empty:
                return ""
            print("Error: this field cannot be empty. Type /cancel to abort.")
            continue
        if len(value) > max_length:
            print(f"Error: input is too long (maximum {max_length} characters).")
            continue
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"Error: {message}")
                continue
        return value


def prompt_int(label, minimum=0, maximum=None):
    while True:
        value = read_input(f"{label}: ")
        try:
            number = int(value)
        except ValueError:
            print("Error: please enter a whole number.")
            continue
        if number < minimum:
            print(f"Error: the value must be at least {minimum}.")
            continue
        if maximum is not None and number > maximum:
            print(f"Error: the value must be at most {maximum}.")
            continue
        return number


def prompt_confirm(message):
    """Ask for a yes/no confirmation. Returns True only for 'y' or 'yes'."""
    answer = read_input(f"{message} (y/n): ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print("\n" + "=" * 64)
    print(title.center(64))
    print("=" * 64)


def print_table(headers: Sequence[str], rows: Sequence[Sequence]):
    if not rows:
        print("(no records)")
        return
    str_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in str_rows:
        for index, cell in enumerate(row):
            if index < len(widths):
                widths[index] = max(widths[index], len(cell))
    template = "  ".join("{:<" + str(width) + "}" for width in widths)
    print(template.format(*headers))
    print("  ".join("-" * width for width in widths))
    for row in str_rows:
        print(template.format(*row))


def pause():
    read_input("Press Enter to continue...")
