"""Reusable multi-level command menu with numeric and letter shortcut keys."""
from ui.console import print_error, print_header, prompt
from utils.logger import log_error


class Menu:
    """Displays options and dispatches the selected handler. Returns when the user goes back."""

    def __init__(self, title, options, back_label="Back", back_shortcut="x"):
        self.title = title
        self.options = options  # list of (number, shortcut, label, handler)
        self.back_label = back_label
        self.back_shortcut = back_shortcut

    def _find_handler(self, choice):
        for number, shortcut, _label, handler in self.options:
            if choice in (number, shortcut):
                return handler
        return None

    def run(self):
        while True:
            print_header(self.title)
            for number, shortcut, label, _ in self.options:
                print(f"  [{number}] {label}  (shortcut: {shortcut})")
            print(f"  [0] {self.back_label}  (shortcut: {self.back_shortcut})")
            choice = prompt("Select an option: ").lower()
            if choice in ("0", self.back_shortcut):
                return
            handler = self._find_handler(choice)
            if handler is None:
                print_error("Invalid option. Enter a menu number or shortcut key.")
                continue
            try:
                handler()
            except (KeyboardInterrupt, EOFError):
                raise
            except Exception as exc:  # keep the program running on unexpected failures
                log_error(f"menu:{self.title}", repr(exc))
                print_error("An unexpected error occurred. The operation was cancelled.")
