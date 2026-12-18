"""Input helpers: validated prompts, confirmations, cancellation and table printing."""

import getpass

CANCEL_KEY = "!"


class CancelOperation(Exception):
    """The user entered '!' to cancel the current operation."""


class ExitRequested(Exception):
    """The input stream was closed; the program should exit."""


def read_input(prompt_text=""):
    try:
        raw = input(prompt_text)
    except EOFError as exc:
        raise ExitRequested() from exc
    value = raw.strip()
    if value == CANCEL_KEY:
        raise CancelOperation()
    return value


def prompt_validated(label, check, optional=False):
    """Prompt until check(value) passes. Blank returns None when optional."""
    while True:
        value = read_input(f"{label}: ")
        if not value and optional:
            return None
        ok, message = check(value)
        if ok:
            return value
        print(f"  [INVALID] {message} Please try again (or '!' to cancel).")


def prompt_password(label):
    try:
        raw = getpass.getpass(f"{label}: ")
    except EOFError as exc:
        raise ExitRequested() from exc
    if raw == CANCEL_KEY:
        raise CancelOperation()
    return raw


def confirm(message):
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def _cell(value):
    return "" if value is None else str(value)


def _fit(text, width):
    return text if len(text) <= width else text[: max(width - 3, 0)] + "..."


def print_table(rows, columns):
    """Print rows (dicts) as a text table. columns is a list of (key, header)."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, header in columns:
        values = [_cell(row.get(key)) for row in rows]
        widths.append(min(max(len(header), *(len(v) for v in values)), 40))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        cells = [_fit(_cell(row.get(key)), width) for (key, _), width in zip(columns, widths)]
        print("  " + "  ".join(cell.ljust(width) for cell, width in zip(cells, widths)))
