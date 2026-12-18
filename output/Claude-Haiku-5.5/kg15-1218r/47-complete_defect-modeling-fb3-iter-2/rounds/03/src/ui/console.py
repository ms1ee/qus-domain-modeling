"""Shared console helpers: prompts, validated input, confirmations, tables and messages."""
import getpass

CANCEL_TOKEN = "!cancel"
MAX_CELL_WIDTH = 40


class ExitApplication(Exception):
    """Raised to leave the whole application."""


class InputAborted(Exception):
    """Raised when standard input is closed or interrupted."""


def prompt(message=""):
    try:
        return input(message).strip()
    except (EOFError, KeyboardInterrupt):
        raise InputAborted()


def read_password(label="Password"):
    try:
        return getpass.getpass(f"{label}: ")
    except (EOFError, KeyboardInterrupt):
        raise InputAborted()
    except Exception:  # getpass unavailable in some terminals
        return prompt(f"{label}: ")


def prompt_validated(label, validate_fn, allow_empty=False):
    """Ask until the input passes validate_fn. Returns None if the user types !cancel."""
    while True:
        raw = prompt(f"{label} (or {CANCEL_TOKEN} to cancel): ")
        if raw.lower() == CANCEL_TOKEN:
            return None
        if raw == "" and allow_empty:
            return ""
        ok, msg = validate_fn(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg}")


def confirm(message):
    while True:
        answer = prompt(f"{message} [y/N]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("  Please answer y or n.")


def pause():
    prompt("Press Enter to continue...")


def print_header(title):
    line = "=" * 64
    print(line)
    print(title.center(64))
    print(line)


def print_result(ok, message):
    print(f"\n  [SUCCESS] {message}" if ok else f"\n  [FAILED] {message}")


def _cell(value):
    return "" if value is None else str(value)


def _fit(text, width):
    if len(text) <= width:
        return text
    if width > 3:
        return text[: width - 3] + "..."
    return text[:width]


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records found)")
        return
    texts = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for idx, (_, header) in enumerate(columns):
        width = max([len(header)] + [len(line[idx]) for line in texts])
        widths.append(min(width, MAX_CELL_WIDTH))

    def fmt(values):
        return "  " + " | ".join(_fit(value, width).ljust(width) for value, width in zip(values, widths))

    print(fmt([header for _, header in columns]))
    print("  " + "-+-".join("-" * width for width in widths))
    for line in texts:
        print(fmt(line))
