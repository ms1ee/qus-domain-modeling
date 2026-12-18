"""Console helpers: prompts, input validation, menus with shortcut keys, and formatted output."""
import getpass

from config.settings import BACK_TOKEN
from utils.logger import log_error


class ExitProgram(Exception):
    """Raised to terminate the program gracefully."""


class CancelOperation(Exception):
    """Raised when the user types the back token at a prompt."""


class MenuItem:
    def __init__(self, label, shortcut, action):
        self.label = label
        self.shortcut = shortcut.lower()
        self.action = action


SEPARATOR = "-" * 64


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def read_password(prompt="Password: "):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    except Exception:
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitProgram()


def ask_valid(prompt, check, optional=False):
    """Prompt until the value passes check. Returns the input string ('' if optional and skipped).

    Raises CancelOperation when the user types the back token.
    """
    while True:
        raw = ask(prompt)
        if raw == BACK_TOKEN:
            raise CancelOperation()
        if raw == "" and optional:
            return ""
        ok, message = check(raw)
        if ok:
            return raw
        show_error(message)


def ask_yes_no(message):
    while True:
        answer = ask(f"{message} [y/N]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        show_error("Please answer y or n.")


def pause():
    ask("\nPress Enter to continue...")


def print_title(title):
    print("\n" + SEPARATOR)
    print(f" {title}")
    print(SEPARATOR)


def show_success(message):
    print(f"[SUCCESS] {message}")


def show_error(message):
    print(f"[ERROR] {message}")


def show_info(message):
    print(f"[INFO] {message}")


def report(ok, message):
    if ok:
        show_success(message)
    else:
        show_error(message)


def _cell(value):
    return "-" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, min(len(_cell(row.get(key))), 40))
        widths.append(min(width, 40))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for row in rows:
        line = "  ".join(
            _cell(row.get(key))[:width].ljust(width)
            for (key, _), width in zip(columns, widths)
        )
        print(line)


def run_menu(title, items, exit_label="Back"):
    """Display a menu and dispatch selections until the user goes back.

    Action callables returning True close this menu. Menus accept numbers, shortcut
    letters, '0'/'q' to go back, and '?' for help.
    """
    while True:
        print_title(title)
        for number, item in enumerate(items, start=1):
            print(f"  {number}. {item.label:<40} [{item.shortcut}]")
        print(f"  0. {exit_label:<40} [q]")
        print(f"  ?. {'Help':<40} [?]")
        choice = ask("\nSelect an option: ").lower()
        if choice in ("0", "q"):
            return
        if choice == "?":
            from cli.help_info import help_menu
            help_menu()
            continue
        selected = None
        for number, item in enumerate(items, start=1):
            if choice == str(number) or choice == item.shortcut:
                selected = item
                break
        if selected is None:
            show_error("Invalid option. Please try again (or press '?' for help).")
            continue
        try:
            result = selected.action()
        except ExitProgram:
            raise
        except CancelOperation:
            show_info("Operation cancelled.")
            continue
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu_action", f"{selected.label}: {exc!r}")
            show_error("An unexpected error occurred. The operation was cancelled; the system is still running.")
            continue
        if result is True:
            return
