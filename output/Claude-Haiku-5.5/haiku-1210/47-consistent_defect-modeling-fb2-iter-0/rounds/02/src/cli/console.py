"""Console helpers: prompts, menus, confirmations and formatted output."""
import getpass
from dataclasses import dataclass

HELP = "__help__"
BACK = "__back__"
CANCEL_WORD = "/b"


class CancelInput(Exception):
    """Raised when the user cancels the current input prompt."""


class QuitApplication(Exception):
    """Raised when the user chooses to exit the program."""


@dataclass(frozen=True)
class MenuItem:
    key: str
    shortcut: str
    label: str


def read_line(prompt):
    return input(prompt)


def ask(label, validator_func=None, optional=False):
    """Prompt until a valid value is entered. Returns the stripped text ('' if optional and skipped)."""
    while True:
        raw = read_line(f"{label}: ").strip()
        if raw.lower() == CANCEL_WORD:
            raise CancelInput()
        if raw == "":
            if optional:
                return ""
            print("  ! This field cannot be empty.")
            continue
        if validator_func is not None:
            valid, message = validator_func(raw)
            if not valid:
                print(f"  ! {message}")
                continue
        return raw


def ask_secret(label, validator_func=None, optional=False):
    """Prompt for a password without echoing it."""
    while True:
        raw = getpass.getpass(f"{label}: ")
        if raw == CANCEL_WORD:
            raise CancelInput()
        if raw == "":
            if optional:
                return ""
            print("  ! This field cannot be empty.")
            continue
        if validator_func is not None:
            valid, message = validator_func(raw)
            if not valid:
                print(f"  ! {message}")
                continue
        return raw


def confirm(question):
    answer = read_line(f"{question} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    read_line("Press Enter to continue...")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def _cell(value):
    if value is None:
        return ""
    text = str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def print_table(rows, columns):
    """Print rows (dicts) as a text table. columns is a list of (header, key) pairs."""
    if not rows:
        print("  (no records)")
        return
    texts = [[_cell(row.get(key)) for _, key in columns] for row in rows]
    widths = [len(header) for header, _ in columns]
    for line in texts:
        for index, cell in enumerate(line):
            widths[index] = max(widths[index], len(cell))
    header_line = " | ".join(header.ljust(widths[i]) for i, (header, _) in enumerate(columns))
    print(header_line)
    print("-" * len(header_line))
    for line in texts:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)))


def show_menu(title, items, allow_back=True):
    """Display a menu and return the selected item key, BACK or HELP.

    Raises QuitApplication when the user types 'q'.
    """
    line = "=" * 60
    print(f"\n{line}\n {title}\n{line}")
    for item in items:
        print(f"  [{item.key}] {item.label:<34} (shortcut: {item.shortcut})")
    footer = "[b] Back   " if allow_back else ""
    print(f"  {footer}[h] Help   [q] Quit")
    while True:
        raw = read_line("Select an option: ").strip().lower()
        for item in items:
            if raw and raw in (item.key, item.shortcut.lower()):
                return item.key
        if raw == "h":
            return HELP
        if raw == "q":
            raise QuitApplication()
        if raw == "b" and allow_back:
            return BACK
        print("  ! Invalid option. Enter a number, a shortcut letter, or h / b / q.")
