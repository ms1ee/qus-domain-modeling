"""Shared console helpers: prompts with validation, menus, tables and confirmations."""
import getpass


class CancelInput(Exception):
    """Raised when the user types 'cancel' at a prompt."""


def print_header(title):
    line = "=" * 64
    print()
    print(line)
    print(f" {title}")
    print(line)


def _read(prompt, secret=False):
    text = f"{prompt}: "
    try:
        return getpass.getpass(text) if secret else input(text)
    except EOFError:
        print()
        raise SystemExit(0)


def ask(prompt, validator_fn=None, optional=False, secret=False):
    """Prompt until the value passes validator_fn (value -> (bool, error)). 'cancel' aborts."""
    while True:
        raw = _read(prompt, secret)
        value = raw if secret else raw.strip()
        if not secret and value.lower() == "cancel":
            raise CancelInput()
        if value == "" and optional:
            return ""
        if validator_fn is None:
            if value:
                return value
            print("  ! Input cannot be empty. Type 'cancel' to abort.")
            continue
        ok, error = validator_fn(value)
        if ok:
            return value
        print(f"  ! {error} Please try again (type 'cancel' to abort).")


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = _read(f"{message} Type 'yes' to confirm, anything else to cancel").strip().lower()
    return answer == "yes"


def pause():
    _read("Press Enter to continue")


def show_result(ok, message):
    print(("  [OK] " if ok else "  [X]  ") + message)


def menu(title, options):
    """Display a menu and return the selected option key. Options: (key, shortcut, label)."""
    print_header(title)
    for key, shortcut, label in options:
        print(f"  [{key}] {label:<42} (shortcut: {shortcut})")
    lookup = {}
    for key, shortcut, _ in options:
        lookup[key] = key
        lookup[shortcut.lower()] = key
    while True:
        raw = _read("Select an option").strip().lower()
        if raw in lookup:
            return lookup[raw]
        print("  ! Invalid option. Enter a number or a shortcut key shown in the menu.")


def print_table(rows, columns):
    """Print rows as a table. columns: list of (key, label, width)."""
    if not rows:
        print("  (no records found)")
        return
    header = " | ".join(label.ljust(width) for _, label, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = "" if row.get(key) is None else str(row.get(key))
            if len(value) > width:
                value = value[:max(width - 3, 1)] + "..."
            cells.append(value.ljust(width))
        print("  " + " | ".join(cells))
