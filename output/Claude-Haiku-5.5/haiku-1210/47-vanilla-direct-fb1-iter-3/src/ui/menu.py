"""Reusable console widgets: menus, validated prompts and confirmations."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "!"


class ExitProgram(Exception):
    """Raised to terminate the whole application."""


class CancelInput(Exception):
    """Raised when the user types '!' to cancel the current operation."""


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def prompt(label, validator=None, allow_empty=False, secret=False):
    """Ask for input until it passes the validator. Typing '!' cancels the operation."""
    hint = " (Enter to skip)" if allow_empty else ""
    while True:
        text = f"{label}{hint} [! to cancel]: "
        raw = getpass.getpass(text) if secret else input(text)
        value = raw if secret else raw.strip()
        if value == CANCEL_TOKEN:
            raise CancelInput()
        if not value and allow_empty:
            return ""
        if validator is not None:
            ok, message = validator(value)
            if not ok:
                print(f"  Invalid input: {message}")
                continue
        return value


def confirm(message):
    """Ask a yes/no question for critical operations. Only 'y' or 'yes' confirms."""
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


class Menu:
    """A numbered, shortcut-keyed menu. '0' or 'q' returns to the previous level."""

    def __init__(self, title, options, back_label="Back"):
        self.title = title
        self.options = options
        self.back_label = back_label

    def _render(self):
        print_header(self.title)
        for number, (key, label, _handler) in enumerate(self.options, start=1):
            print(f"  {number}. {label}  [{key}]")
        print(f"  0. {self.back_label}  [q]")

    def _find(self, choice):
        for number, (key, _label, handler) in enumerate(self.options, start=1):
            if choice == str(number) or choice == key:
                return handler
        return None

    def run(self):
        while True:
            self._render()
            try:
                choice = input("Select an option: ").strip().lower()
            except EOFError:
                raise
            if choice in ("0", "q"):
                return
            if not choice:
                continue
            handler = self._find(choice)
            if handler is None:
                print("Invalid option. Enter the number or the shortcut key shown in brackets.")
                continue
            try:
                handler()
            except CancelInput:
                print("Operation cancelled.")
            except (ExitProgram, EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:
                log_error("MENU", f"{type(exc).__name__}: {exc}")
                print("An unexpected error occurred. Details were written to the log; the system is still running.")
