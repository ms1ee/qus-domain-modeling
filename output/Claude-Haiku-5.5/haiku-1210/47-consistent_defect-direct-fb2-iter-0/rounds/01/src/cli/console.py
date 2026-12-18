"""Console helpers shared by all command-line screens."""

import getpass

from utils.logger import log_error

WIDTH = 72
CANCEL_WORD = "/cancel"


class ReturnToMain(Exception):
    """Raised to unwind all sub-menus and return to the main menu."""


class ExitProgram(Exception):
    """Raised to terminate the application."""


class CancelAction(Exception):
    """Raised when the user types /cancel at a prompt."""


GENERAL_HELP = """
GENERAL HELP
  Navigation : type an option number or its shortcut letter, then press Enter.
  0          : go back to the previous menu (exit / logout at the top level).
  h          : show this help screen.
  m          : return directly to the main menu.
  /cancel    : abort the current input form at any prompt.
  Shortcuts  : each option lists its one-letter shortcut in brackets.
  Dates      : YYYY-MM-DD (for example 2024-05-31).
  Student ID : 1-20 letters or digits.
  Password   : 6-40 characters.
"""


def read_input(prompt: str) -> str:
    """Read a line from the console; closing the input stream exits gracefully."""
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt) as exc:
        print()
        raise ExitProgram() from exc


def read_secret(prompt: str) -> str:
    """Read a password without echoing it."""
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt) as exc:
        print()
        raise ExitProgram() from exc


def prompt_validated(label: str, check, optional: bool = False):
    """Ask until the value passes check(value) -> (ok, error). Blank optional input returns None."""
    while True:
        raw = read_input(f"{label}: ").strip()
        if raw.lower() == CANCEL_WORD:
            raise CancelAction()
        if raw == "" and optional:
            return None
        ok, error = check(raw)
        if ok:
            return raw
        print(f"  ! {error}")


def confirm(message: str) -> bool:
    """Ask a yes/no question. Only 'y' or 'yes' confirms."""
    answer = read_input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def print_title(title: str) -> None:
    print()
    print("=" * WIDTH)
    print(f" {title}")
    print("=" * WIDTH)


def print_table(headers: list, rows: list) -> None:
    """Print rows as a simple aligned text table."""
    if not rows:
        print("  (no records)")
        return
    texts = [["-" if value is None else str(value) for value in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in texts:
        for i in range(min(len(row), len(headers))):
            widths[i] = max(widths[i], min(len(row[i]), 30))
    header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in texts:
        cells = []
        for i in range(len(headers)):
            cell = row[i] if i < len(row) else ""
            if len(cell) > 30:
                cell = cell[:27] + "..."
            cells.append(cell.ljust(widths[i]))
        print(("  " + "  ".join(cells)).rstrip())


def show_text(text: str) -> None:
    """Print a block of help text and wait for Enter."""
    print(text)
    read_input("Press Enter to continue...")


def run_action(action) -> None:
    """Execute a menu action; unexpected errors are logged and reported without crashing."""
    try:
        action()
    except (ReturnToMain, ExitProgram):
        raise
    except CancelAction:
        print("  Operation cancelled.")
    except Exception as exc:  # keep the program running on any unexpected error
        log_error("menu_action", repr(exc))
        print("  ! An unexpected error occurred. The operation was aborted; the system is still running.")


def run_menu(title: str, options: list, zero_label: str = "Back", help_text: str = GENERAL_HELP) -> None:
    """Show a menu until the user chooses 0. Options are (key, shortcut, label, handler)."""
    while True:
        print_title(title)
        for key, shortcut, label, _handler in options:
            hint = f"  (shortcut: {shortcut})" if shortcut else ""
            print(f"  [{key}] {label}{hint}")
        print(f"  [0] {zero_label}    [h] Help    [m] Main menu")
        choice = read_input("Select: ").strip().lower()
        if choice == "0":
            return
        if choice == "m":
            raise ReturnToMain()
        if choice == "h":
            show_text(help_text)
            continue
        if not choice:
            continue
        handler = None
        for key, shortcut, _label, action in options:
            if choice == key or (shortcut and choice == shortcut):
                handler = action
                break
        if handler is None:
            print("  Invalid option. Enter a listed number or shortcut, or 0 / h / m.")
            continue
        run_action(handler)
