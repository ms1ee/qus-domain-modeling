"""Console helpers: printing, validated prompts, confirmations and tables."""
import getpass

CANCEL_WORDS = ("/back", "/cancel")
MAX_INPUT_LENGTH = 200
_TABLE_CELL_MAX = 30


class CancelInput(Exception):
    """Raised when the user types /back or /cancel inside a prompt."""


def print_title(text):
    print()
    print("=" * 64)
    print(text.center(64))
    print("=" * 64)


def print_section(text):
    print(f"\n-- {text} --")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def print_result(success, message):
    if success:
        print_success(message)
    else:
        print_error(message)


def ask(prompt, check=None, allow_empty=False, max_length=MAX_INPUT_LENGTH):
    """Prompt until a valid value is entered. Returns the stripped text.

    `check` is a validator returning (bool, message). Empty input returns ""
    when allow_empty is True. Raises CancelInput for /back or /cancel.
    """
    while True:
        raw = input(prompt)
        stripped = raw.strip()
        if stripped.lower() in CANCEL_WORDS:
            raise CancelInput()
        if len(raw) > max_length:
            print_error(f"Input is too long (maximum {max_length} characters).")
            continue
        if stripped == "":
            if allow_empty:
                return ""
            print_error("Input cannot be empty. Type /back to cancel.")
            continue
        if check is not None:
            ok, message = check(stripped)
            if not ok:
                print_error(message)
                continue
        return stripped


def ask_password(prompt, check=None, allow_empty=False):
    """Hidden password prompt. Returns the raw password, or None if left empty with allow_empty."""
    while True:
        raw = getpass.getpass(prompt)
        if raw.strip().lower() in CANCEL_WORDS:
            raise CancelInput()
        if raw == "" and allow_empty:
            return None
        if check is not None:
            ok, message = check(raw)
            if not ok:
                print_error(message)
                continue
        return raw


def ask_change(label, current, check=None, clearable=False):
    """Prompt for a new value. Enter keeps the current value (returns None).

    When clearable is True, typing '-' returns '' meaning "clear the field".
    """
    shown = "-" if current in (None, "") else str(current)
    hint = " (Enter = keep" + (", - = clear" if clearable else "") + ")"
    prompt = f"{label} [{shown}]{hint}: "
    while True:
        raw = input(prompt)
        text = raw.strip()
        if text.lower() in CANCEL_WORDS:
            raise CancelInput()
        if text == "":
            return None
        if clearable and text == "-":
            return ""
        if len(raw) > MAX_INPUT_LENGTH:
            print_error(f"Input is too long (maximum {MAX_INPUT_LENGTH} characters).")
            continue
        if check is not None:
            ok, message = check(text)
            if not ok:
                print_error(message)
                continue
        return text


def confirm(message):
    """Ask a yes/no question. Returns True only for yes."""
    while True:
        answer = input(f"{message} [yes/no]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", ""):
            return False
        print_error("Please answer 'yes' or 'no'.")


def pause():
    input("\nPress Enter to continue...")


def _fmt(value):
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if value is None or value == "":
        return "-"
    return str(value)


def _cut(text, width):
    if len(text) <= width:
        return text
    return text[: max(0, width - 3)] + "..."


def print_table(rows, columns):
    """Print rows as a text table. columns: list of (row key, header) pairs."""
    if not rows:
        print_info("No records found.")
        return
    headers = [header for _, header in columns]
    data = [[_fmt(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        longest = max([len(line[index]) for line in data] + [len(header)])
        widths.append(min(longest, _TABLE_CELL_MAX))

    def format_line(values):
        return " | ".join(_cut(value, width).ljust(width) for value, width in zip(values, widths))

    print(format_line(headers))
    print("-+-".join("-" * width for width in widths))
    for line in data:
        print(format_line(line))
    print(f"({len(rows)} record(s))")
