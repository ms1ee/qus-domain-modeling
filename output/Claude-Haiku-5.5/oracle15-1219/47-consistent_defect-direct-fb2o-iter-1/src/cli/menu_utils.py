"""Shared command-line helpers: menus, prompts, confirmations and validated input."""
from utils.logger import log_error

CANCEL_KEY = "!"


class ExitRequested(Exception):
    """Raised when the input stream is closed; the program exits cleanly."""


def prompt(message=""):
    try:
        return input(message).strip()
    except EOFError:
        raise ExitRequested()


def print_title(title):
    line = "=" * 60
    print(f"\n{line}\n{title.center(60)}\n{line}")


def print_result(ok, message):
    tag = "[SUCCESS]" if ok else "[FAILED]"
    print(f"\n{tag} {message}")


def pause():
    prompt("\nPress Enter to continue...")


def confirm(message):
    """Ask a yes/no question. Returns True only for 'y' or 'yes'."""
    answer = prompt(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def ask_valid(label, validate, optional=False):
    """Prompt until the input passes validate(value) -> (ok, msg).

    Returns the stripped value, '' for a skipped optional field, or None if the user cancels with '!'.
    """
    hint = f"(or '{CANCEL_KEY}' to cancel{', Enter to skip' if optional else ''})"
    while True:
        value = prompt(f"{label} {hint}: ")
        if value == CANCEL_KEY:
            return None
        if value == "" and optional:
            return ""
        ok, msg = validate(value)
        if ok:
            return value
        print(f"  Input error: {msg}")


class MenuItem:
    def __init__(self, key, shortcut, label, action=None, back=False):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action
        self.back = back


class Menu:
    """A menu loop. Options can be chosen by number or by letter shortcut.
    Typing '?' lists the shortcuts; the item with back=True returns to the previous menu."""

    def __init__(self, title, items):
        self.title = title
        self.items = items

    def show(self):
        print_title(self.title)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<38} (shortcut: {item.shortcut})")
        print("  Type '?' for shortcut help.")

    def _find(self, choice):
        text = choice.lower()
        for item in self.items:
            if text == item.key.lower() or (item.shortcut and text == item.shortcut.lower()):
                return item
        return None

    def _show_shortcuts(self):
        print("\nShortcut keys: enter the option number or its letter shortcut (case-insensitive).")
        print("Type '!' at any input prompt to cancel the current operation.")

    def run(self):
        while True:
            self.show()
            choice = prompt("Select an option: ")
            if choice == "":
                continue
            if choice == "?":
                self._show_shortcuts()
                continue
            item = self._find(choice)
            if item is None:
                print("Invalid option. Please try again.")
                continue
            if item.back:
                return
            try:
                if item.action is not None:
                    item.action()
            except (ExitRequested, KeyboardInterrupt):
                raise
            except Exception as exc:  # The program must not crash on unexpected errors.
                log_error(f"menu:{self.title}", repr(exc))
                print("\nAn unexpected error occurred. The operation was cancelled. See logs/system.log.")
