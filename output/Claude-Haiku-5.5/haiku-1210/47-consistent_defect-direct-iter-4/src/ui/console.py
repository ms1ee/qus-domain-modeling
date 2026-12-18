"""Shared console helpers: prompts, validated input, confirmations, tables and the menu engine."""
import getpass
from dataclasses import dataclass
from typing import Callable

from utils.logger import log_error


class ExitProgram(Exception):
    """Raised to terminate the whole program."""


class CancelAction(Exception):
    """Raised when the user presses Ctrl+C; cancels only the current operation."""


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_section(title):
    print(f"\n--- {title} ---")


def ask(prompt):
    """Read a line of text. Ctrl+D/EOF exits the program; Ctrl+C cancels the operation."""
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise CancelAction()


def _getpass(prompt):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        print()
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise CancelAction()


def ask_password(label, check, confirm=False):
    """Read a hidden password until ``check`` accepts it (optionally asking twice)."""
    while True:
        value = _getpass(f"{label}: ")
        ok, msg = check(value)
        if not ok:
            print(f"  [!] {msg}")
            continue
        if confirm:
            again = _getpass("Confirm password: ")
            if again != value:
                print("  [!] Passwords do not match. Please try again.")
                continue
        return value


def ask_valid(label, check, allow_empty=False):
    """Prompt until ``check`` accepts the input. Returns '' if empty and allowed."""
    while True:
        value = ask(f"{label}: ")
        if not value and allow_empty:
            return ""
        ok, msg = check(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = ask(f"{message} Type 'yes' to confirm, or press Enter to cancel: ").lower()
    return answer in ("yes", "y")


def print_table(rows, columns):
    """Print rows as an aligned table. ``columns`` is a list of (key, header) pairs."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, header in columns:
        cell_lengths = [len("" if r.get(key) is None else str(r.get(key))) for r in rows]
        widths.append(min(max([len(header)] + cell_lengths), 40))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        cells = []
        for (key, _), width in zip(columns, widths):
            value = "" if row.get(key) is None else str(row.get(key))
            cells.append(value[:width].ljust(width))
        print("  ".join(cells))


@dataclass
class MenuItem:
    key: str           # numeric choice, e.g. "1"
    shortcut: str      # word shortcut, e.g. "borrow"
    label: str
    action: Callable[[], object]   # returning True closes the menu


class Menu:
    """A menu level. Supports number and word shortcuts, 'b' back, 'h' help, 'q' quit."""

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def render(self):
        print_title(self.title)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<40} (shortcut: {item.shortcut})")
        if self.back_label:
            print(f"  [b] {self.back_label}")
        print("  [h] Help        [q] Quit program")

    def run(self):
        while True:
            self.render()
            try:
                choice = ask("Select an option: ").lower()
            except CancelAction:
                continue
            if not choice:
                continue
            if choice in ("q", "quit"):
                raise ExitProgram()
            if choice in ("h", "help", "?"):
                show_help()
                continue
            if choice in ("b", "back"):
                if self.back_label:
                    return
                print("  [!] There is no back option at this level.")
                continue
            item = next((i for i in self.items if choice in (i.key, i.shortcut)), None)
            if item is None:
                print("  [!] Invalid option. Enter a number, a shortcut word, or 'h' for help.")
                continue
            try:
                result = item.action()
            except ExitProgram:
                raise
            except CancelAction:
                print("  Operation cancelled.")
                continue
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", repr(exc))
                print("  [!] An unexpected error occurred. The operation was cancelled.")
                continue
            if result is True:
                return


def _print_input_help():
    print_title("Help: Input Formats")
    print("  Student ID : 1-20 letters or digits, no special characters")
    print("  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -")
    print("  Password   : 6-32 characters (input is hidden)")
    print("  Contact    : optional; phone number (digits, + - ( ) allowed) or e-mail")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended)")
    print("  Title      : 1-30 characters;  Author: 1-20;  Category: 1-10;  Publisher: 1-30")
    print("  Dates      : YYYY-MM-DD (the date must exist, e.g. 2024-02-29)")
    print("  Quantity   : non-negative whole number")
    print("  Examples   : student 20240001, date 2024-09-15, book ID 978-7-111-21382-6")


def _print_function_help():
    print_title("Help: Functions")
    print("  Regular users : borrow (max 5 books, 2 copies of one title), return,")
    print("                  reserve (queue for out-of-stock books), query books,")
    print("                  book status and personal circulation history.")
    print("  Administrators: user management (add/view/update/role/delete), book management")
    print("                  (add/update/delete/search), circulation management, system")
    print("                  statistics with charts, data import/export and backup/restore.")
    print("  Loans last 30 days; overdue items are flagged. Books with circulation records")
    print("  or users with active loans cannot be deleted.")


def _print_shortcut_help():
    print_title("Help: Shortcut Keys")
    print("  Enter a menu number (e.g. 1) or its shortcut word (e.g. borrow).")
    print("  b  - go back to the previous menu")
    print("  h  - show help at any menu")
    print("  q  - quit the program")
    print("  Ctrl+C - cancel the current operation and return to the menu")
    print("  Passwords are never echoed while typing.")


def show_help():
    """Interactive help with three topics."""
    while True:
        print_title("Help")
        print("  [1] Input format instructions")
        print("  [2] Function descriptions")
        print("  [3] Shortcut keys")
        print("  [b] Back")
        choice = ask("Select a help topic: ").lower()
        if choice in ("b", "back", ""):
            return
        if choice == "1":
            _print_input_help()
        elif choice == "2":
            _print_function_help()
        elif choice == "3":
            _print_shortcut_help()
        else:
            print("  [!] Invalid topic.")
