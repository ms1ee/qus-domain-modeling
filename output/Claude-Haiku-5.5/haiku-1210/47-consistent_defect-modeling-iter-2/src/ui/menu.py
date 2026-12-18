"""Generic multi-level menu with numeric keys, shortcut keys and help."""
from ui.console import InputClosedError, print_error, print_title, read_input
from ui.help_screen import show_help
from utils.logger import log_error


class MenuItem:
    """One selectable menu entry. action() returns True to close the current menu."""

    def __init__(self, key, label, action, shortcut=None):
        self.key = key
        self.label = label
        self.action = action
        self.shortcut = shortcut


class Menu:
    """A menu screen. Back keys return to the parent menu."""

    def __init__(self, title, items, back_label="Back", back_keys=("0",)):
        self.title = title
        self.items = list(items)
        self.back_label = back_label
        self.back_keys = tuple(key.lower() for key in back_keys)

    def _find(self, choice):
        lowered = choice.lower()
        for item in self.items:
            if choice == item.key or (item.shortcut and lowered == item.shortcut.lower()):
                return item
        return None

    def _display(self):
        print_title(self.title)
        for item in self.items:
            shortcut = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {item.key}. {item.label}{shortcut}")
        print(f"  {self.back_keys[0]}. {self.back_label}")
        print("  h. Help")

    def run(self):
        while True:
            self._display()
            choice = read_input("Select an option: ")
            if not choice:
                continue
            lowered = choice.lower()
            if lowered in ("h", "help", "?"):
                show_help()
                continue
            if lowered in self.back_keys:
                return
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Enter a number, a shortcut key, or 'h' for help.")
                continue
            try:
                should_stop = item.action()
            except InputClosedError:
                raise
            except Exception as exc:  # the menu must survive unexpected failures
                log_error(f"MENU:{self.title}", repr(exc))
                print_error("An unexpected error occurred. The operation was cancelled; "
                            "the system is still running.")
                continue
            if should_stop:
                return
