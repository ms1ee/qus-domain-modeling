"""Console helpers: validated input, confirmations and the multi-level menu framework."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "/back"


class BackToMenu(Exception):
    """Raised when the user cancels the current form by typing /back."""


class ExitProgram(Exception):
    """Raised when the user asks to quit the whole program."""


def read_input(prompt):
    """Read a line from the user. Raises BackToMenu for /back and ExitProgram at end of input."""
    try:
        value = input(prompt)
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise ExitProgram()
    value = value.strip()
    if value.lower() == CANCEL_TOKEN:
        raise BackToMenu()
    return value


def read_secret(prompt):
    """Read a password without echoing it."""
    try:
        value = getpass.getpass(prompt)
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise ExitProgram()
    if value.strip().lower() == CANCEL_TOKEN:
        raise BackToMenu()
    return value


def read_valid(prompt, checker, optional=False):
    """Read input until checker(value) accepts it. Empty optional input returns ''."""
    while True:
        value = read_input(prompt)
        if value == "" and optional:
            return ""
        ok, message = checker(value)
        if ok:
            return value
        print(f"  ! {message} (type /back to cancel)")


def read_confirm(message):
    """Ask a yes/no question. Only 'y' or 'yes' confirms."""
    return read_input(f"{message} [y/N]: ").lower() in ("y", "yes")


def print_banner(title):
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def show_shortcut_help():
    print("\nShortcut keys:")
    print("  <number> or the letter in brackets selects a menu item.")
    print("  h = show this help   b = back to the previous menu   q = quit the program")
    print("  /back = cancel the current form and return to the menu\n")


class MenuEntry:
    """A selectable menu item. An action of None returns to the parent menu."""

    def __init__(self, number, shortcut, label, action=None):
        self.number = number
        self.shortcut = shortcut
        self.label = label
        self.action = action


class Menu:
    """A command menu that dispatches numbered or shortcut-key choices."""

    def __init__(self, title, entries):
        self.title = title
        self.entries = entries

    def _render(self):
        print_banner(self.title)
        for entry in self.entries:
            print(f"  [{entry.number}] ({entry.shortcut}) {entry.label}")
        print("  [h] Help   [q] Quit")

    def _match(self, choice):
        for entry in self.entries:
            if choice in (entry.number, entry.shortcut):
                return entry
        return None

    def run(self):
        """Show the menu until a back entry is chosen or the user cancels."""
        while True:
            self._render()
            try:
                choice = read_input("Choose an option: ").lower()
            except BackToMenu:
                return
            if not choice:
                continue
            if choice in ("q", "quit", "exit"):
                raise ExitProgram()
            if choice in ("h", "help"):
                show_shortcut_help()
                continue
            entry = self._match(choice)
            if entry is None:
                print("Invalid option. Please try again.")
                continue
            if entry.action is None:
                return
            try:
                entry.action()
            except BackToMenu:
                print("Operation cancelled.")
            except ExitProgram:
                raise
            except Exception as exc:
                log_error("menu", f"{self.title}: {type(exc).__name__}: {exc}")
                print("An unexpected error occurred. The operation was aborted; the system is still running.")
