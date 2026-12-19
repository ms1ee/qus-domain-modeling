"""Console input/output helpers and the generic menu loop."""

import getpass
import traceback
from dataclasses import dataclass
from typing import Callable

from utils.logger import log_error


class CancelOperation(Exception):
    """Raised when the user types 'cancel' at a prompt."""


class ExitProgram(Exception):
    """Raised when the user asks to quit the whole system."""


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    handler: Callable[[], None]


def _read(prompt, secret=False):
    try:
        return getpass.getpass(prompt) if secret else input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask(prompt, validator_func=None, allow_empty=False, secret=False) -> str:
    """Prompt until the value passes validator_func. Type 'cancel' to abort."""
    while True:
        raw = _read(prompt, secret)
        value = raw if secret else raw.strip()
        if not secret and value.lower() == "cancel":
            raise CancelOperation()
        if value == "" and allow_empty:
            return ""
        if validator_func is None:
            return value
        valid, error = validator_func(value)
        if valid:
            return value
        print(f"  Invalid input: {error} Please try again (or type 'cancel').")


def confirm(message) -> bool:
    while True:
        answer = _read(f"{message} [y/n]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", ""):
            return False
        print("  Please enter y or n.")


def pause():
    _read("Press Enter to continue...")


def _format_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def print_rows(rows, columns):
    """Print dictionaries as a table. columns is a list of (key, title)."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, title in columns:
        cells = [_format_cell(row.get(key)) for row in rows]
        widths.append(max([len(title)] + [len(cell) for cell in cells]))
    print("  " + "  ".join(title.ljust(w) for (_, title), w in zip(columns, widths)))
    print("  " + "  ".join("-" * w for w in widths))
    for row in rows:
        print("  " + "  ".join(_format_cell(row.get(key)).ljust(w)
                               for (key, _), w in zip(columns, widths)))
    print(f"  Total: {len(rows)}")


def run_menu(title, items, help_text=""):
    """Show a menu until the user goes back (0). Accepts numbers or shortcut keys."""
    while True:
        print(f"\n===== {title} =====")
        for item in items:
            print(f"  [{item.key}] {item.label}  (shortcut: {item.shortcut})")
        print("  [0] Back    [?] Help    [q] Quit system")
        choice = _read("Select an option: ").strip().lower()
        if choice == "":
            continue
        if choice == "0":
            return
        if choice == "?":
            print(help_text or "No help available for this menu.")
            continue
        if choice == "q":
            raise ExitProgram()
        matched = [item for item in items
                   if choice in (item.key.lower(), item.shortcut.lower())]
        if not matched:
            print("  Invalid option. Enter a number or shortcut key, ? for help, 0 to go back, q to quit.")
            continue
        try:
            matched[0].handler()
        except CancelOperation:
            print("  Operation cancelled.")
        except ExitProgram:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(title, f"{exc}\n{traceback.format_exc()}")
            print(f"  An unexpected error occurred: {exc}. The operation was not completed.")
