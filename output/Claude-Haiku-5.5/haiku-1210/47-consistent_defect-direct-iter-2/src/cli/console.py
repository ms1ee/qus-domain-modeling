"""Console helpers: prompts, confirmations, tables and the generic menu loop."""
import getpass

from cli.help_info import show_help
from utils.errors import DatabaseError
from utils.logger import log_error

CANCEL_TOKEN = "/cancel"
RULE = "=" * 64


class QuitProgram(Exception):
    """Raised when the user asks to exit the application."""


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt."""


def read_input(prompt):
    """Read a stripped line. Raises CancelInput for /cancel and QuitProgram on end of input."""
    try:
        raw = input(prompt)
    except EOFError as exc:
        raise QuitProgram() from exc
    value = raw.strip()
    if value.lower() == CANCEL_TOKEN:
        raise CancelInput()
    return value


def read_secret(prompt):
    """Read a password without echo."""
    try:
        raw = getpass.getpass(prompt)
    except EOFError as exc:
        raise QuitProgram() from exc
    if raw.strip().lower() == CANCEL_TOKEN:
        raise CancelInput()
    return raw


def ask_valid(prompt, check=None, required=True):
    """Prompt until the input passes check. Empty optional input returns ''."""
    while True:
        value = read_input(prompt)
        if not value:
            if not required:
                return ""
            print("  ! This field cannot be empty.")
            continue
        if check is None:
            return value
        ok, error = check(value)
        if ok:
            return value
        print(f"  ! {error} (type /cancel to abort)")


def ask_yes_no(prompt):
    answer = read_input(f"{prompt} [y/N]: ").lower()
    return answer in ("y", "yes")


def confirm(message):
    """Require the user to type 'yes' before a critical operation."""
    try:
        answer = read_input(f"{message} Type 'yes' to confirm: ").lower()
    except CancelInput:
        return False
    return answer in ("yes", "y")


def print_header(title):
    print("\n" + RULE)
    print(f" {title}")
    print(RULE)


def _fmt(value):
    return "-" if value is None or value == "" else str(value)


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (key, label) tuples."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, label in columns:
        longest = max([len(label)] + [len(_fmt(row.get(key))) for row in rows])
        widths.append(min(longest, 40))
    print("  " + " | ".join(label[:w].ljust(w) for (_, label), w in zip(columns, widths)))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in rows:
        cells = [_fmt(row.get(key))[:w].ljust(w) for (key, _), w in zip(columns, widths)]
        print("  " + " | ".join(cells))


def run_action(handler):
    """Run one menu action, converting unexpected errors into friendly messages."""
    try:
        handler()
    except QuitProgram:
        raise
    except CancelInput:
        print("  Operation cancelled.")
    except DatabaseError as exc:
        log_error("CLI", str(exc))
        print("  ! A database error occurred. Please try again later.")
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("CLI", f"{type(exc).__name__}: {exc}")
        print("  ! An unexpected error occurred; the operation was aborted. See logs/system.log.")


def run_menu(title, options, allow_back=True, back_label="Back to previous menu"):
    """Generic menu loop. options: list of (key, label, handler)."""
    while True:
        print_header(title)
        for key, label, _ in options:
            print(f"  [{key}] {label}")
        shortcuts = ["[h] Help"]
        if allow_back:
            shortcuts.append(f"[b] {back_label}")
        shortcuts.append("[q] Quit")
        print("  " + "   ".join(shortcuts))
        try:
            choice = read_input("Select an option: ").lower()
        except CancelInput:
            continue
        if not choice:
            continue
        if choice == "q":
            raise QuitProgram()
        if choice == "h":
            show_help("menu")
            continue
        if choice == "b" and allow_back:
            return
        handler = next((h for key, _, h in options if key == choice), None)
        if handler is None:
            print("  ! Invalid option. Enter a number from the list, or h / b / q.")
            continue
        run_action(handler)
