"""Console helpers: input prompts, validation loops and table printing."""
import getpass

CANCEL_TOKEN = "0"


def read_line(prompt=""):
    """Read one line from the user. End-of-input ends the program gracefully."""
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def prompt_valid(label, validate_fn):
    """Ask until the value is valid. Returns the value, or None if the user types 0."""
    while True:
        raw = read_line(f"{label} (0 to cancel): ")
        if raw == CANCEL_TOKEN:
            return None
        ok, msg = validate_fn(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg}")


def prompt_password(label="Password"):
    """Read a password without echo. Returns None if the user types 0."""
    try:
        value = getpass.getpass(f"{label} (0 to cancel): ")
    except EOFError:
        print()
        raise SystemExit(0)
    if value.strip() == CANCEL_TOKEN:
        return None
    return value


def ask_optional_update(label, validate_fn, allow_clear=True):
    """Optional field for updates. Returns None (keep), '' (clear) or the new value."""
    hint = ", '-' to clear" if allow_clear else ""
    while True:
        raw = read_line(f"{label} (Enter to keep{hint}): ")
        if raw == "":
            return None
        if allow_clear and raw == "-":
            return ""
        ok, msg = validate_fn(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg}")


def ask_optional(label, validate_fn):
    """Optional field for creation. Returns '' when skipped, or the valid value."""
    while True:
        raw = read_line(f"{label} (Enter to skip): ")
        if raw == "":
            return ""
        ok, msg = validate_fn(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg}")


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = read_line(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    read_line("Press Enter to continue...")


def print_table(headers, rows):
    """Print rows as an aligned text table."""
    if not rows:
        print("  (no records)")
        return
    text_rows = [[("" if cell is None else str(cell)) for cell in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    line = "  " + " | ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))
    print(line)
    print("  " + "-+-".join("-" * w for w in widths))
    for row in text_rows:
        print("  " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
