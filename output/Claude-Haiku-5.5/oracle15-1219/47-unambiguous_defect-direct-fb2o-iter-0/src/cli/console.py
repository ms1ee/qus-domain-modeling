"""Console helpers: validated input, password entry, confirmations, tables and the menu runner."""
import getpass

from utils.logger import log_error
from utils.validators import validator

CANCEL_WORD = "/cancel"
MENU_EXIT = "menu-exit"


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt (or input ends)."""


def ask(prompt, allow_empty=False):
    """Read a line of input. Empty input is rejected unless allow_empty is True."""
    while True:
        try:
            raw = input(prompt)
        except EOFError as exc:
            raise CancelInput() from exc
        text = raw.strip()
        if text.lower() == CANCEL_WORD:
            raise CancelInput()
        if text or allow_empty:
            return text
        print("  This field cannot be empty. Type /cancel to go back.")


def ask_validated(prompt, check, allow_empty=False):
    """Read input and repeat until the check function accepts it. Blank input returns '' when allowed."""
    while True:
        text = ask(prompt, allow_empty=allow_empty)
        if not text:
            return ""
        ok, message = check(text)
        if ok:
            return text
        print(f"  Invalid input: {message}")


def ask_path(prompt, default=None):
    """Read a file path, removing surrounding quotes. Blank input returns the default."""
    text = ask(prompt, allow_empty=default is not None).strip().strip('"').strip("'")
    return text or default


def ask_password(prompt):
    """Read a password without echo when the terminal supports it."""
    try:
        return getpass.getpass(prompt)
    except EOFError as exc:
        raise CancelInput() from exc
    except Exception:
        try:
            return input(prompt)
        except EOFError as exc:
            raise CancelInput() from exc


def ask_new_password(prompt="Password (6-20 characters): "):
    """Ask for a valid password twice and return it once both entries match."""
    while True:
        password = ask_password(prompt)
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {message}")
            continue
        repeat = ask_password("Confirm password: ")
        if repeat != password:
            print("  Passwords do not match. Please try again.")
            continue
        return password


def confirm(message):
    """Ask for explicit confirmation of a critical operation."""
    answer = ask(f"{message} Type 'yes' to confirm, anything else to cancel: ", allow_empty=True)
    return answer.lower() in ("y", "yes")


def print_table(rows, columns):
    """Print dictionary rows as a simple aligned text table."""
    if not rows:
        print("  No records found.")
        return
    widths = {column: len(column) for column in columns}
    texts = []
    for row in rows:
        values = {column: "" if row.get(column) is None else str(row.get(column)) for column in columns}
        for column in columns:
            widths[column] = max(widths[column], len(values[column]))
        texts.append(values)
    header = " | ".join(column.ljust(widths[column]) for column in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for values in texts:
        print("  " + " | ".join(values[column].ljust(widths[column]) for column in columns))


class Menu:
    """A numbered, shortcut-key driven menu. Entering 0 or q returns to the previous menu."""

    def __init__(self, title, options, exit_label="Back"):
        self.title = title
        self.options = options  # list of (shortcut_letter, label, handler)
        self.exit_label = exit_label

    def _render(self):
        print(f"\n===== {self.title} =====")
        for index, (shortcut, label, _handler) in enumerate(self.options, 1):
            print(f"  {index:>2}. {label}  [{shortcut}]")
        print(f"   0. {self.exit_label}  [0 or q]")
        print("  Type 'h' to show shortcut help.")

    def _render_shortcuts(self):
        print("\nShortcut keys:")
        print("  0 / q : return to the previous menu")
        print("  h     : show this shortcut help")
        for shortcut, label, _handler in self.options:
            print(f"  {shortcut}     : {label}")
        print("  At any input prompt, type /cancel to abort the current operation.")

    def _find(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.options):
                return self.options[index - 1][2]
            return None
        for shortcut, _label, handler in self.options:
            if shortcut == choice:
                return handler
        return None

    def run(self):
        """Show the menu until the user leaves it or a handler requests MENU_EXIT."""
        while True:
            self._render()
            choice = input("Select an option: ").strip().lower()
            if choice in ("0", "q"):
                return None
            if choice == "h":
                self._render_shortcuts()
                continue
            handler = self._find(choice)
            if handler is None:
                print("  Unknown option. Enter a number, a shortcut key, or 'h' for help.")
                continue
            try:
                result = handler()
            except CancelInput:
                print("  Operation cancelled.")
                continue
            except EOFError:
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", str(exc))
                print("  An unexpected error occurred. The operation was not completed.")
                continue
            if result == MENU_EXIT:
                return MENU_EXIT
