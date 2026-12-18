"""Shared command-line helpers: prompts, tables, confirmations and the menu loop."""
import getpass

from utils.database import DatabaseError
from utils.logger import log_error
from utils.validators import validator

SIGNALS = ("exit", "logout")
LINE_WIDTH = 64


def prompt(message):
    return input(message).strip()


def prompt_password(message):
    return getpass.getpass(message)


def print_header(title):
    print("\n" + "=" * LINE_WIDTH)
    print(title.center(LINE_WIDTH))
    print("=" * LINE_WIDTH)


def print_info(message):
    print(f"  {message}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[!] {message}")


def pause():
    input("\nPress Enter to continue...")


def confirm(message):
    """Ask for an explicit 'yes' before a critical operation."""
    answer = prompt(f"{message} Type 'yes' to confirm: ").lower()
    return answer in ("yes", "y")


def read_yes_no(message):
    answer = prompt(f"{message} (y/n): ").lower()
    return answer in ("y", "yes")


def read_valid(message, validate, default=None):
    """Prompt until ``validate(value)`` accepts the input. Empty input returns ``default`` when given."""
    while True:
        value = prompt(message)
        if not value and default is not None:
            return default
        ok, error = validate(value)
        if ok:
            return value
        print_error(error)


def read_password_confirmed(message="Password: "):
    """Prompt for a password twice and check it meets the strength rules."""
    while True:
        first = prompt_password(message)
        ok, error = validator.validate_password(first)
        if not ok:
            print_error(error)
            continue
        second = prompt_password("Confirm password: ")
        if first != second:
            print_error("Passwords do not match. Please try again.")
            continue
        return first


def _text(value, limit=30):
    text = "" if value is None else str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def print_table(rows, columns):
    """Print dictionaries as a table. ``columns`` is a list of (key, label) pairs."""
    if not rows:
        print_info("No records found.")
        return
    cells = [[_text(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, (_, label) in enumerate(columns):
        widths.append(max([len(label)] + [len(line[index]) for line in cells]))
    header = " | ".join(label.ljust(widths[i]) for i, (_, label) in enumerate(columns))
    print(header)
    print("-" * len(header))
    for line in cells:
        print(" | ".join(line[i].ljust(widths[i]) for i in range(len(columns))))


def safe_call(handler):
    """Run a menu action; convert unexpected errors into friendly messages."""
    try:
        return handler()
    except (KeyboardInterrupt, EOFError):
        raise
    except DatabaseError:
        print_error("A database error occurred. Please try again later.")
        log_error("cli_action", "database error during menu action")
    except Exception as exc:  # the program must keep running
        print_error("An unexpected error occurred. The operation was cancelled.")
        log_error("cli_action", f"{type(exc).__name__}: {exc}")
    return None


def run_menu(title, items, back_result=None, back_label="Back to previous menu"):
    """Show a menu until the user goes back.

    ``items`` is a list of (shortcut_letter, label, handler). Handlers may return
    'exit' or 'logout', which are propagated to the caller. Returns ``back_result``
    when the user chooses the back option.
    """
    while True:
        print_header(title)
        for number, (shortcut, label, _) in enumerate(items, 1):
            print(f"  {number}. {label}  [{shortcut}]")
        print(f"  0. {back_label}  [q]")
        print("  Shortcut: h = help")
        choice = prompt("Select an option: ").lower()
        if choice in ("0", "q"):
            return back_result
        selected = None
        for number, (shortcut, _, handler) in enumerate(items, 1):
            if choice in (str(number), shortcut.lower()):
                selected = handler
                break
        if selected is None:
            if choice in ("h", "help", "?"):
                from cli.help import show_help

                show_help()
            else:
                print_error("Invalid option. Enter a number or a shortcut letter shown in the menu.")
            continue
        result = safe_call(selected)
        if result in SIGNALS:
            return result
