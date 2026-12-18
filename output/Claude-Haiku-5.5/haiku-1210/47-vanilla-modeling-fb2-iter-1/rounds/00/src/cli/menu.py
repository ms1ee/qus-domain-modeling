"""Reusable command-line menu framework and console input helpers."""

from dataclasses import dataclass
from typing import Callable, Optional

from utils.logger import log_error


class ExitApplication(Exception):
    """Raised to terminate the whole application from any menu."""


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Optional[Callable[[], None]] = None


DEFAULT_MENU_HELP = (
    "How to use this menu:\n"
    "  - Type the number of an option, or its shortcut letter, and press Enter.\n"
    "  - Type 0 to go back to the previous menu.\n"
    "  - Type ? to show this help.\n"
    "  - While entering data, type /cancel to abort the current operation."
)


def read_input(prompt: str) -> str:
    """Read one line from the console (EOFError propagates to the caller)."""
    return input(prompt)


def ask(prompt, validator=None, optional=False, allow_cancel=True):
    """Prompt until valid input is given. Returns the stripped text, "" for an
    empty optional answer, or None when the user cancels with /cancel."""
    while True:
        raw = read_input(prompt).strip()
        if allow_cancel and raw.lower() == "/cancel":
            print("Operation cancelled.")
            return None
        if raw == "" and optional:
            return ""
        if validator is None:
            if raw:
                return raw
            print("Input cannot be empty. Please try again (or type /cancel).")
            continue
        ok, message = validator(raw)
        if ok:
            return raw
        print(f"Invalid input: {message} Please try again (or type /cancel).")


def confirm(question: str) -> bool:
    """Ask a yes/no question; only 'y' or 'yes' confirms."""
    answer = read_input(f"{question} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def print_header(title: str) -> None:
    line = "=" * max(60, len(title) + 4)
    print(f"\n{line}\n  {title}\n{line}")


def print_table(headers, rows) -> None:
    """Print rows as a simple aligned text table."""
    columns = len(headers)
    widths = [len(str(h)) for h in headers]
    normalized = []
    for row in rows:
        cells = [str(cell) for cell in row] + [""] * (columns - len(row))
        normalized.append(cells)
        for index, cell in enumerate(cells[:columns]):
            widths[index] = max(widths[index], len(cell))
    header_line = "  ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for cells in normalized:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells[:columns])))


def _find_item(items, raw):
    low = raw.lower()
    for item in items:
        if low == item.key.lower():
            return item
        if item.shortcut and low == item.shortcut.lower():
            return item
    return None


def run_menu(title, items, back_label="Back to previous menu", help_text=None) -> None:
    """Display a menu and dispatch choices until the user goes back (option 0).

    Unexpected exceptions inside an action are logged and reported without
    terminating the program. ExitApplication and console-closing exceptions
    propagate.
    """
    while True:
        print_header(title)
        for item in items:
            shortcut = f" (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{shortcut}")
        print(f"  [0] {back_label}")
        print("  [?] Help")
        raw = read_input("Select an option: ").strip()
        if not raw:
            continue
        if raw == "0":
            return
        if raw == "?":
            print(help_text or DEFAULT_MENU_HELP)
            continue
        item = _find_item(items, raw)
        if item is None:
            print("Invalid option. Please choose a number or shortcut shown in the menu.")
            continue
        if item.action is None:
            continue
        try:
            item.action()
        except (ExitApplication, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # The program must keep running.
            log_error(f"menu action: {item.label}", repr(exc))
            print("[ERROR] An unexpected error occurred. The operation was cancelled.")
