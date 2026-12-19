"""Shared command-line helpers: prompts, menus, tables and status messages."""

import getpass

from cli.help_text import show_help
from utils.logger import log_error


class ExitRequested(Exception):
    """Raised when the user chooses to leave the program."""


class CancelAction(Exception):
    """Raised when the user types 'cancel' at a prompt."""


def print_title(title):
    bar = "=" * 64
    print(f"\n{bar}\n {title}\n{bar}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def report(ok, message):
    """Print a result message in success or error style."""
    if ok:
        print_success(message)
    else:
        print_error(message)


def read_line(prompt_text=""):
    try:
        return input(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def read_secret(prompt_text):
    try:
        return getpass.getpass(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def pause():
    read_line("Press Enter to continue...")


def ask(label, validate=None, optional=False, secret=False):
    """Prompt until a valid value is entered. Typing 'cancel' raises CancelAction."""
    suffix = " (Enter to skip)" if optional else ""
    prompt_text = f"{label}{suffix}: "
    while True:
        raw = read_secret(prompt_text) if secret else read_line(prompt_text)
        value = raw if secret else raw.strip()
        if not secret and value.lower() == "cancel":
            raise CancelAction()
        if not value:
            if optional:
                return ""
            print_error(f"{label} cannot be empty.")
            continue
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print_error(message)
                continue
        return value


def confirm(message):
    answer = read_line(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def choose(title, options):
    """Show a menu. options: list of (key, shortcut, label). Returns the selected key."""
    print_title(title)
    for key, shortcut, label in options:
        print(f"  [{key}] {label:<40} (shortcut: {shortcut})")
    print("  [h] Help")
    while True:
        raw = read_line("Select an option: ").strip().lower()
        if raw == "h":
            show_help()
            continue
        for key, shortcut, _ in options:
            if raw == key or raw == shortcut:
                return key
        print_error("Invalid option. Enter a number, a shortcut key, or 'h' for help.")


def print_table(rows, columns):
    """Print rows (list of dicts) using columns (list of (key, header))."""
    if not rows:
        print("  (no records found)")
        return
    texts = [["" if row.get(key) is None else str(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, (_, header) in enumerate(columns):
        widths.append(max([len(header)] + [len(line[index]) for line in texts]))
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print(header_line)
    print("-" * len(header_line))
    for line in texts:
        print("  ".join(cell.ljust(width) for cell, width in zip(line, widths)))


def run_guarded(action, *args):
    """Run a menu action, turning cancellations and unexpected errors into messages."""
    try:
        action(*args)
    except CancelAction:
        print_info("Operation cancelled.")
    except ExitRequested:
        raise
    except Exception as exc:  # the menu loop must never crash
        log_error(getattr(action, "__name__", "menu_action"), repr(exc))
        print_error("An unexpected error occurred. The operation was not completed.")
