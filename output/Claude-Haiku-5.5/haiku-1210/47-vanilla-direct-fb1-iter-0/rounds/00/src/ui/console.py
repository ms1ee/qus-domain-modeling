"""Console helpers shared by all menus: prompts, shortcuts, menus, confirmations and tables."""

import getpass

from utils.database import DatabaseError
from utils.logger import log_error

BACK_SHORTCUT = "b"
HELP_SHORTCUTS = ("h", "?")
EXIT_RESULT = "exit"


class NavigateBack(Exception):
    """Raised when the user types the back shortcut ('b')."""


def print_title(title):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def show_result(ok, message):
    tag = "SUCCESS" if ok else "FAILED"
    print(f"\n[{tag}] {message}\n")


def prompt(label, secret=False, allow_empty=False):
    """Read one line. 'b' raises NavigateBack, 'h' shows help and re-prompts."""
    from ui.help import show_help

    while True:
        raw = getpass.getpass(f"{label}: ") if secret else input(f"{label}: ")
        if secret:
            if raw or allow_empty:
                return raw
            print("  Input cannot be empty.")
            continue
        text = raw.strip()
        lowered = text.lower()
        if lowered == BACK_SHORTCUT:
            raise NavigateBack()
        if lowered in HELP_SHORTCUTS:
            show_help()
            continue
        if text or allow_empty:
            return text
        print("  Input cannot be empty. (b = back, h = help)")


def ask(label, validate=None, allow_empty=False, secret=False):
    """Prompt until the value passes the validator (real-time validation)."""
    while True:
        text = prompt(label, secret=secret, allow_empty=allow_empty)
        if not text and allow_empty:
            return ""
        if validate is not None:
            ok, message = validate(text)
            if not ok:
                print(f"  Invalid input: {message}")
                continue
        return text


def confirm(message):
    """Ask for explicit confirmation of a critical action."""
    answer = prompt(f"{message} Type 'yes' to confirm (anything else cancels)", allow_empty=True)
    return answer.lower() in ("yes", "y")


def pause():
    input("Press Enter to continue...")


def _cell(value):
    text = "-" if value is None else str(value)
    if len(text) > 40:
        text = text[:37] + "..."
    return text


def print_table(headers, rows):
    if not rows:
        print("  (no records found)")
        return
    table = [[_cell(value) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in table:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    print("  " + "  ".join(header.ljust(widths[i]) for i, header in enumerate(headers)))
    print("  " + "  ".join("-" * width for width in widths))
    for row in table:
        print("  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def run_menu(title, items, root=False, exit_label=None):
    """Run a numbered/shortcut menu.

    items: list of (number, shortcut, label, handler). A handler may return
    EXIT_RESULT to close this menu. 'b' or option 0 leaves the menu.
    """
    label_exit = exit_label or ("Exit" if root else "Back")
    while True:
        print_title(title)
        for number, shortcut, label, _handler in items:
            print(f"  [{number}] {label}  (shortcut: {shortcut})")
        print(f"  [0] {label_exit}  (shortcut: b)")
        print("  Type 'h' at any prompt for help.")
        try:
            choice = prompt("Select an option").lower()
        except NavigateBack:
            if root:
                print("  Use option 0 to exit the system.")
                continue
            return
        if choice == "0":
            return
        selected = next((item for item in items if choice in (item[0], item[1])), None)
        if selected is None:
            print("  Unknown option. Please choose an option shown in the menu.")
            continue
        result = None
        try:
            result = selected[3]()
        except NavigateBack:
            print("  Operation cancelled.")
            continue
        except EOFError:
            raise
        except DatabaseError as exc:
            show_result(False, str(exc))
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"MENU:{title}", repr(exc))
            show_result(False, "An unexpected error occurred. The operation was not completed.")
        if result == EXIT_RESULT:
            return
