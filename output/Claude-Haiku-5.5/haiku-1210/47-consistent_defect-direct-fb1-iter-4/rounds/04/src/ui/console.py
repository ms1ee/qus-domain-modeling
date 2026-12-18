"""Console helpers: prompts with validation, confirmations and table output."""
import getpass

MAX_CELL_WIDTH = 32


def prompt(text=""):
    """Read a stripped line of input. Exits cleanly when input is closed."""
    try:
        return input(text).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def read_secret(text):
    """Read a password without echo when the terminal supports it."""
    try:
        return getpass.getpass(text)
    except EOFError:
        print()
        raise SystemExit(0)
    except Exception:
        return prompt(text)


def prompt_field(label, validate, optional=False, secret=False):
    """Ask until the value passes validate(label-independent).

    Returns the value, '' for a blank optional field, or None when the user types
    'b' to go back (not available for secret fields).
    """
    while True:
        if secret:
            raw = read_secret(f"{label}: ")
        else:
            raw = prompt(f"{label}: ")
            if raw.lower() == "b":
                return None
        if raw == "" and optional:
            return ""
        ok, error = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error}")


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = prompt(f"{message} [yes/no]: ").lower()
    return answer in ("y", "yes")


def show_result(ok, message):
    status = "OK" if ok else "FAILED"
    print(f"\n[{status}] {message}")


def pause():
    prompt("Press Enter to continue...")


def _cell(value):
    text = "" if value is None else str(value)
    if len(text) > MAX_CELL_WIDTH:
        text = text[: MAX_CELL_WIDTH - 3] + "..."
    return text


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records found)")
        return
    headers = [title for _, title in columns]
    body = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [len(header) for header in headers]
    for line in body:
        for index, cell in enumerate(line):
            widths[index] = max(widths[index], len(cell))
    print("  " + "  ".join(header.ljust(widths[i]) for i, header in enumerate(headers)))
    print("  " + "  ".join("-" * width for width in widths))
    for line in body:
        print("  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)))
