"""Shared console helpers: menus, validated prompts, confirmations and tables."""

import getpass

BACK_KEY = "b"
HELP_KEY = "h"
QUIT_KEY = "q"
CANCEL_TOKEN = "/b"
WIDTH = 70

GENERAL_HELP = """
GENERAL HELP
  Menus:      type the option number or its shortcut letter, then press Enter.
  [h]         show this help at any menu.
  [b]         go back to the previous menu.
  [q]         quit the program from any menu.
  Prompts:    type /b at any input prompt to cancel the current operation.
  Dates:      use YYYY-MM-DD (for example 2024-09-01).
  Student ID: letters and digits only, up to 20 characters.
"""


class ExitProgram(Exception):
    """Raised to terminate the whole application."""


def print_title(title):
    print()
    print("=" * WIDTH)
    print(title.center(WIDTH))
    print("=" * WIDTH)


def print_menu(title, options):
    print_title(title)
    for key, label, shortcut in options:
        suffix = f"  ({shortcut})" if shortcut else ""
        print(f"  [{key}] {label}{suffix}")
    print("  [h] Help   [b] Back   [q] Quit program")


def choose(title, options, help_text=None):
    """Show a menu and return the selected option key, or 'b' for back.

    Raises ExitProgram when the user presses 'q'.
    """
    valid = {}
    for key, _label, shortcut in options:
        valid[key.lower()] = key
        if shortcut:
            valid[shortcut.lower()] = key
    while True:
        print_menu(title, options)
        raw = input("Select option: ").strip().lower()
        if raw == HELP_KEY:
            print(help_text or GENERAL_HELP)
            continue
        if raw == BACK_KEY:
            return BACK_KEY
        if raw == QUIT_KEY:
            raise ExitProgram()
        if raw in valid:
            return valid[raw]
        print("Invalid option. Please try again (type 'h' for help).")


def non_empty(value):
    """Generic check used for search keywords."""
    if value is None or not str(value).strip():
        return False, "This field cannot be empty."
    return True, ""


def ask(prompt, check=None, allow_empty=False):
    """Prompt until the input passes ``check``.

    Returns the stripped text, '' when an optional field was left blank, or
    None when the user cancels with /b.
    """
    while True:
        raw = input(f"{prompt} (/b to cancel): ")
        value = raw.strip()
        if value == CANCEL_TOKEN:
            return None
        if value == "" and allow_empty:
            return ""
        if check is None:
            if value:
                return value
            print("Input error: this field cannot be empty.")
            continue
        ok, message = check(value)
        if ok:
            return value
        print(f"Input error: {message}")


def ask_password(prompt):
    """Prompt for a password without echo. Returns the raw text, or None on /b."""
    full_prompt = f"{prompt} (/b to cancel): "
    try:
        raw = getpass.getpass(full_prompt)
    except (EOFError, OSError, RuntimeError):
        raw = input(full_prompt)
    if raw.strip() == CANCEL_TOKEN:
        return None
    return raw


def confirm(question):
    answer = input(f"{question} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def _cell(value):
    if value is None:
        return "-"
    text = str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def print_table(rows, columns):
    """Print rows (list of dict) using (key, header) column definitions."""
    if not rows:
        print("No records found.")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, len(_cell(row.get(key))))
        widths.append(min(width, 40))
    header_line = "  ".join(header.ljust(width) for (_k, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        line = "  ".join(_cell(row.get(key)).ljust(width)
                         for (key, _h), width in zip(columns, widths))
        print(line)
    print(f"\nTotal: {len(rows)} record(s)")


def pause():
    input("\nPress Enter to continue...")
