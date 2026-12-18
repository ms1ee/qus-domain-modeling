"""Shared command-line helpers: prompts, validated input, tables and the menu runner."""
import getpass
import traceback

from utils.logger import log_error
from utils.validators import validator

CANCEL_WORD = "/cancel"
MAX_COLUMN_WIDTH = 30


class CancelInput(Exception):
    """Raised when the user types /cancel at any prompt."""


class MenuItem:
    """One selectable entry in a menu."""

    def __init__(self, key, label, action, shortcut=None):
        self.key = key
        self.label = label
        self.action = action
        self.shortcut = shortcut


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_result(ok, message):
    print(f"[SUCCESS] {message}" if ok else f"[FAILED] {message}")


def ask(label):
    """Read one line. Raises CancelInput when the user types /cancel."""
    raw = input(f"{label}: ").strip()
    if raw.lower() == CANCEL_WORD:
        raise CancelInput()
    return raw


def ask_valid(label, checker, allow_empty=False):
    """Prompt until checker(value) passes. Empty input is returned only when allowed."""
    while True:
        raw = ask(label)
        if not raw and allow_empty:
            return ""
        ok, message = checker(raw)
        if ok:
            return raw
        print(f"  [Input error] {message} (type {CANCEL_WORD} to cancel)")


def ask_password(label="Password", confirm_twice=True):
    """Hidden password prompt with strength validation and optional confirmation."""
    while True:
        pwd = getpass.getpass(f"{label} (hidden): ")
        if pwd.strip().lower() == CANCEL_WORD:
            raise CancelInput()
        ok, message = validator.validate_password(pwd)
        if not ok:
            print(f"  [Input error] {message} (type {CANCEL_WORD} to cancel)")
            continue
        if confirm_twice:
            again = getpass.getpass("Confirm password (hidden): ")
            if again != pwd:
                print("  [Input error] Passwords do not match. Please try again.")
                continue
        return pwd


def confirm(message):
    """Yes/no confirmation. Default is No."""
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def _fmt(value):
    text = "" if value is None else str(value).replace("\n", " ")
    if len(text) > MAX_COLUMN_WIDTH:
        text = text[: MAX_COLUMN_WIDTH - 3] + "..."
    return text


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header) pairs."""
    if not rows:
        print("  (no records found)")
        return
    headers = [header for _, header in columns]
    body = [[_fmt(row.get(key)) for key, _ in columns] for row in rows]
    widths = [max(len(headers[i]), *(len(line[i]) for line in body)) for i in range(len(headers))]
    row_format = "  " + "  ".join("{:<" + str(w) + "}" for w in widths)
    print(row_format.format(*headers))
    print("  " + "  ".join("-" * w for w in widths))
    for line in body:
        print(row_format.format(*line))
    print(f"  Total: {len(rows)}")


def run_menu(title, items, back_label="Back", help_action=None):
    """Run a menu loop until the user goes back or an action returns True.

    Reserved keys: '0' and 'q' go back, '?' opens help (when provided).
    Each item may also be selected by its shortcut letter.
    """
    while True:
        print_title(title)
        for item in items:
            hint = f"  (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{hint}")
        print(f"  [0] {back_label}  (shortcut: q)")
        if help_action is not None:
            print("  [?] Help")
        choice = input("Select an option: ").strip().lower()
        if choice in ("0", "q"):
            return
        if choice == "?" and help_action is not None:
            help_action()
            continue
        selected = None
        for item in items:
            if choice == item.key or (item.shortcut and choice == item.shortcut):
                selected = item
                break
        if selected is None:
            print("  Invalid option. Please try again.")
            continue
        try:
            leave = selected.action()
        except CancelInput:
            print("  Operation cancelled.")
            continue
        except EOFError:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("MENU", f"{selected.label}: {exc}\n{traceback.format_exc()}")
            print("  [ERROR] An unexpected error occurred. The operation was not completed.")
            continue
        if leave is True:
            return
