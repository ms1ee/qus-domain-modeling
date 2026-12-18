"""Console helpers: input handling, validated prompts, tables and menus."""
import getpass

from utils.logger import log_error
from utils.validators import validator

BACK_TOKEN = "/back"


class ExitApp(Exception):
    """Raised to leave the whole program."""


class InputClosedError(Exception):
    """Raised when standard input is closed or interrupted."""


class OperationCancelled(Exception):
    """Raised when the user types /back inside a data-entry prompt."""


def read_input(prompt=""):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt) as exc:
        raise InputClosedError() from exc


def ask(label, validator_fn=None, optional=False):
    """Prompt until a valid value is entered. Returns the stripped text."""
    while True:
        raw = read_input(f"{label}: ").strip()
        if raw.lower() == BACK_TOKEN:
            raise OperationCancelled()
        if raw == "":
            if optional:
                return ""
            print("  This field is required.")
            continue
        if validator_fn is not None:
            ok, error = validator_fn(raw)
            if not ok:
                print(f"  Invalid input: {error}")
                continue
        return raw


def ask_password(label="Password (6-40 characters)"):
    """Prompt for a password without echo, validated for length."""
    while True:
        try:
            raw = getpass.getpass(f"{label}: ")
        except (EOFError, KeyboardInterrupt) as exc:
            raise InputClosedError() from exc
        if raw == BACK_TOKEN:
            raise OperationCancelled()
        ok, error = validator.validate_password(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error}")


def confirm(message):
    """Ask a yes/no question. Returns True only for yes."""
    answer = read_input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    read_input("Press Enter to continue...")


def print_result(ok, message):
    print(f"  [{'OK' if ok else 'Error'}] {message}")


def print_header(title):
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def _text(value):
    return "" if value is None else str(value)


def _cell(text, width):
    if len(text) > width:
        text = text[: width - 3] + "..." if width > 3 else text[:width]
    return text.ljust(width)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, len(_text(row.get(key))))
        widths.append(min(width, 40))
    header_line = " | ".join(_cell(header, w) for (_, header), w in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        line = " | ".join(_cell(_text(row.get(key)), w) for (key, _), w in zip(columns, widths))
        print("  " + line)


def show_shortcut_help():
    print_header("Shortcut keys and navigation")
    print("  Type the item number or the letter shown in [brackets], then press Enter.")
    print("  0       Go back to the previous menu (exit from the main menu)")
    print("  ?       Show this shortcut help")
    print("  /back   Cancel the current data-entry prompt and return to the menu")
    print("  Ctrl+C  Exit the program at any time")


class Menu:
    """A numbered/shortcut menu. Items are (shortcut, label, handler) tuples."""

    def __init__(self, title, items):
        self.title = title
        self.items = items

    def _show(self):
        print_header(self.title)
        for index, (shortcut, label, _) in enumerate(self.items, start=1):
            print(f"  {index}. {label}  [{shortcut}]")
        print("  0. Back    ?. Shortcut help")

    def _resolve(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.items):
                return self.items[index - 1][2]
            return None
        for shortcut, _, handler in self.items:
            if choice == shortcut:
                return handler
        return None

    def run(self):
        """Show the menu until the user goes back."""
        while True:
            self._show()
            choice = read_input("Select an option: ").strip().lower()
            if choice in ("0", "back"):
                return
            if choice == "?":
                show_shortcut_help()
                continue
            handler = self._resolve(choice)
            if handler is None:
                print("  Unknown option. Enter a number or a shortcut letter.")
                continue
            try:
                handler()
            except OperationCancelled:
                print("  Operation cancelled.")
            except (ExitApp, InputClosedError):
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", repr(exc))
                print("  An unexpected error occurred. The operation was not completed; see logs/system.log.")
