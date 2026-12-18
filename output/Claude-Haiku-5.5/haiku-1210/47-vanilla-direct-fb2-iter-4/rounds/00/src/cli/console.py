"""Shared command-line helpers and the generic multi-level menu engine."""
import getpass

from utils.logger import log_error
from utils.validators import validator

EXIT_MENU = "__exit_menu__"


class QuitProgram(Exception):
    """Raised to terminate the whole program."""


class BackToMenu(Exception):
    """Raised when the user types 'b' to return to the previous menu."""


def read_input(prompt=""):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise QuitProgram()


def read_choice(prompt="Select: "):
    raw = read_input(prompt)
    if raw.lower() == "b":
        raise BackToMenu()
    return raw


def read_password(prompt="Password: "):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise QuitProgram()


def read_valid(prompt, validate_func, optional=False):
    """Prompt until the input passes validate_func. Returns the stripped text, or None if optional and blank."""
    while True:
        raw = read_input(prompt)
        if raw.lower() == "b":
            raise BackToMenu()
        if raw == "" and optional:
            return None
        ok, error = validate_func(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error} (type 'b' to go back)")


def read_valid_password(prompt="Password (6-32 characters): "):
    while True:
        raw = read_password(prompt)
        ok, error = validator.validate_password(raw)
        if ok:
            return raw
        print(f"  Invalid password: {error}")


def confirm(message):
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    read_input("\nPress Enter to continue...")


def print_header(title):
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def show_result(success, message):
    tag = "[SUCCESS]" if success else "[FAILED]"
    print(f"\n  {tag} {message}\n")


def print_table(rows, columns, max_width=30):
    """Print rows as a text table. columns: list of (key, label)."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, label in columns:
        width = len(label)
        for row in rows:
            value = row.get(key)
            width = max(width, len("" if value is None else str(value)))
        widths.append(min(width, max_width))
    header = " | ".join(label.ljust(w) for (_, label), w in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for (key, _), w in zip(columns, widths):
            value = "" if row.get(key) is None else str(row.get(key))
            if len(value) > w:
                value = value[:w - 3] + "..." if w > 3 else value[:w]
            cells.append(value.ljust(w))
        print("  " + " | ".join(cells))
    print(f"  ({len(rows)} record(s))")


def show_general_help():
    print("\n  Enter an option number or its shortcut key.")
    print("  b = back to previous menu, h = help, q = quit the system.")
    print("  Confirmation prompts accept y (yes) or n/Enter (no).")
    print("  Typing 'b' at any input prompt cancels the current action.\n")


class Menu:
    """A menu with numbered options, shortcut keys and navigation."""

    def __init__(self, title, options, root=False):
        """options: list of (shortcut_key, label, handler). handler may return EXIT_MENU."""
        self.title = title
        self.options = options
        self.root = root

    def render(self):
        print_header(self.title)
        for number, (key, label, _handler) in enumerate(self.options, start=1):
            print(f"  [{number}] {label}  (shortcut: {key})")
        if not self.root:
            print("  [b] Back to previous menu")
        print("  [h] Help    [q] Quit system")

    def _find(self, choice):
        for number, (key, _label, handler) in enumerate(self.options, start=1):
            if choice == str(number) or choice == key:
                return handler
        return None

    def run(self):
        while True:
            self.render()
            choice = read_input("Select an option: ").lower()
            if not choice:
                continue
            if choice == "h":
                show_general_help()
                continue
            if choice == "q":
                raise QuitProgram()
            if choice == "b" and not self.root:
                return
            handler = self._find(choice)
            if handler is None:
                print("  Unknown option. Please try again (or 'h' for help).")
                continue
            try:
                result = handler()
            except BackToMenu:
                continue
            except QuitProgram:
                raise
            except Exception as exc:
                log_error(f"MENU:{self.title}", str(exc))
                print("  An unexpected error occurred. The operation was cancelled.")
                continue
            if result == EXIT_MENU:
                return
