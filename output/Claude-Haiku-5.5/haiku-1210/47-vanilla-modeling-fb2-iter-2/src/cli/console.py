"""Console input/output helpers shared by all menus."""
import getpass


class InputClosed(Exception):
    """Raised when standard input is closed (e.g. Ctrl+D / end of piped input)."""


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise InputClosed()


def ask_password(prompt="Password: "):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise InputClosed()


def ask_validated(prompt, validate_fn, optional=False):
    """Prompt until the value passes validate_fn.

    Returns the value, "" for a skipped optional field, or None if the user typed :q.
    """
    hint = " (Enter to skip)" if optional else ""
    while True:
        value = ask(f"{prompt}{hint} [:q to cancel]: ")
        if value == ":q":
            return None
        if optional and value == "":
            return ""
        ok, msg = validate_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {msg}")


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = ask(f"{message} Type 'yes' to confirm: ").lower()
    return answer in ("y", "yes")


def pause():
    ask("\nPress Enter to continue...")


def _cell(value, width):
    text = "" if value is None else str(value)
    if len(text) > width:
        text = text[: max(width - 2, 1)] + ".."
    return text.ljust(width)


def print_table(rows, columns):
    """Print dict rows. columns: list of (key, title, width)."""
    if not rows:
        print("  (no records)")
        return
    header = " | ".join(_cell(title, width) for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        print("  " + " | ".join(_cell(row.get(key), width) for key, _, width in columns))
