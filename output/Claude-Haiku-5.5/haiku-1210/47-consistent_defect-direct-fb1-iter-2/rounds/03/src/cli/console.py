"""Console input/output helpers shared by all menus."""
import getpass

from utils.validators import clean_text

CANCEL_TOKEN = "/back"


class CancelAction(Exception):
    """Raised when the user types /back to abandon the current action."""


class ExitProgram(Exception):
    """Raised to terminate the application cleanly."""


def ask(prompt, secret=False):
    """Read one line of input.

    Raises CancelAction when the user types /back and ExitProgram at end of input.
    """
    try:
        raw = getpass.getpass(prompt) if secret else input(prompt)
    except EOFError:
        print()
        raise ExitProgram()
    raw = raw or ""
    if raw.strip().lower() == CANCEL_TOKEN:
        raise CancelAction()
    return raw if secret else raw.strip()


def ask_valid(prompt, validator_fn, secret=False):
    """Prompt until validator_fn accepts the input. Returns the accepted value."""
    while True:
        value = ask(prompt, secret=secret)
        ok, message = validator_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (type /back to cancel)")


def confirm(message):
    """Ask a yes/no question. Returns True only for 'y' or 'yes'."""
    answer = ask(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    try:
        input("\nPress Enter to continue...")
    except EOFError:
        raise ExitProgram()


def print_header(title):
    line = "=" * 60
    print(f"\n{line}\n{title.center(60)}\n{line}")


def _cell(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, label) tuples."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, label in columns:
        width = len(label)
        for row in rows:
            width = max(width, min(len(_cell(row.get(key))), 30))
        widths.append(min(width, 30))
    header = "  ".join(label.ljust(w)[:w] for (_, label), w in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        line = "  ".join(_cell(row.get(key)).ljust(w)[:w] for (key, _), w in zip(columns, widths))
        print("  " + line)
    print(f"  Total: {len(rows)} record(s)")


def print_kv(pairs):
    """Print aligned 'label : value' lines."""
    width = max((len(str(key)) for key, _ in pairs), default=0)
    for key, value in pairs:
        print(f"  {str(key).ljust(width)} : {_cell(value)}")


def clean(value):
    return clean_text(value)
