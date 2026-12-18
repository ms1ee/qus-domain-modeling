"""Reusable command menu with number and shortcut-key navigation."""
from ui.console import CancelOperation, ExitRequested, console
from utils.logger import log_error

DEFAULT_HELP = ("Type the number or the shortcut letter in brackets to choose an option. "
                "b = back, q = quit, ? = help, /back = cancel the current entry.")
GENERIC_ERROR = "An unexpected error occurred; the operation was cancelled. The system is still running."


class Menu:
    """A menu is a title plus options of (shortcut, label, handler).

    A handler returning the string "back" closes the menu."""

    def __init__(self, title, options, allow_back=True, help_text=None):
        self.title = title
        self.options = options
        self.allow_back = allow_back
        self.help_text = help_text or DEFAULT_HELP

    def render(self):
        print("\n" + "=" * 62)
        print(f" {self.title}")
        print("=" * 62)
        for index, (shortcut, label, _) in enumerate(self.options, start=1):
            print(f"  {index:>2}. {label:<38} [{shortcut}]")
        nav = "b=back  " if self.allow_back else ""
        print(f"\n Keys: number or shortcut | {nav}q=quit | ?=help")

    def _find(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.options):
                return self.options[index - 1][2]
            return None
        for shortcut, _, handler in self.options:
            if shortcut == choice:
                return handler
        return None

    def run(self):
        while True:
            self.render()
            try:
                choice = console.read("Select: ").lower()
            except CancelOperation:
                choice = "b"
            if not choice:
                continue
            if choice in ("b", "back"):
                if self.allow_back:
                    return
                print("There is no previous menu. Choose 'x' (Exit system) to leave.")
                continue
            if choice in ("q", "quit", "exit"):
                raise ExitRequested()
            if choice in ("?", "help"):
                print("\n" + self.help_text)
                continue
            handler = self._find(choice)
            if handler is None:
                print("Invalid option. Enter a number or a shortcut key shown in brackets.")
                continue
            try:
                result = handler()
            except CancelOperation:
                print("Operation cancelled.")
                continue
            except ExitRequested:
                raise
            except KeyboardInterrupt:
                raise ExitRequested()
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"MENU:{self.title}", repr(exc))
                print(GENERIC_ERROR)
                continue
            if result == "back":
                return
