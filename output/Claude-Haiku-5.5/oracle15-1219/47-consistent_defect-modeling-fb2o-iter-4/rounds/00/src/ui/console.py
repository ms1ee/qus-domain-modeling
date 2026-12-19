"""Console input/output helpers with validation, cancellation and confirmation."""
import getpass

CANCEL_WORDS = ("/back", "/cancel")


class InputAborted(Exception):
    """Raised when standard input is closed."""


def prompt(message=""):
    try:
        return input(message).strip()
    except EOFError as exc:
        raise InputAborted() from exc


def ask(message, validate=None, allow_empty=False):
    """Prompt until the value passes validate. Returns None if the user types /back."""
    while True:
        value = prompt(f"{message} (/back to cancel): ")
        if value.lower() in CANCEL_WORDS:
            return None
        if value == "":
            if allow_empty:
                return ""
            print("Error: input cannot be empty. Please try again.")
            continue
        if validate is None:
            return value
        ok, error = validate(value)
        if ok:
            return value
        print(f"Error: {error} Please try again.")


def ask_password(message, validate=None, allow_empty=False):
    """Hidden password prompt with the same semantics as ask()."""
    while True:
        try:
            value = getpass.getpass(f"{message} (/back to cancel): ")
        except EOFError as exc:
            raise InputAborted() from exc
        value = value.strip() if value.strip() == "" else value
        if value.lower() in CANCEL_WORDS:
            return None
        if value == "":
            if allow_empty:
                return ""
            print("Error: password cannot be empty. Please try again.")
            continue
        if validate is None:
            return value
        ok, error = validate(value)
        if ok:
            return value
        print(f"Error: {error} Please try again.")


def confirm(message):
    answer = prompt(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    prompt("Press Enter to continue...")


def show_result(ok, message):
    print(("[OK] " if ok else "[FAILED] ") + str(message))


def print_title(title):
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def print_table(rows, columns):
    """Print rows (list of dicts) as a text table. columns: list of (key, header)."""
    if not rows:
        print("No records found.")
        return
    limit = 40
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            value = row.get(key)
            text = "" if value is None else str(value)
            width = max(width, min(len(text), limit))
        widths.append(width)
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        cells = []
        for (key, _), width in zip(columns, widths):
            value = row.get(key)
            text = "" if value is None else str(value)
            if len(text) > limit:
                text = text[:limit - 3] + "..."
            cells.append(text.ljust(width))
        print("  ".join(cells))
