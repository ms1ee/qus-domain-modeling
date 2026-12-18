"""Multi-level menu framework with numeric and letter shortcuts."""
from cli.io_utils import CancelInput, ExitProgram, prompt
from utils.logger import log_error


class MenuItem:
    """One menu entry: a letter shortcut, a label and the action to run."""

    def __init__(self, shortcut, label, action):
        self.shortcut = shortcut.lower() if shortcut else ""
        self.label = label
        self.action = action


class Menu:
    """A menu level. '0' or 'back' returns to the parent; 'h' shows help; 'q' quits."""

    RESERVED = {"0", "back", "h", "help", "q", "quit", "exit"}

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def _render(self):
        print()
        print(f"=== {self.title} ===")
        for number, item in enumerate(self.items, start=1):
            shortcut = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {number}. {item.label}{shortcut}")
        print(f"  0. {self.back_label}")
        print("  Shortcuts: h = help, q = quit program, 0 = back, cancel = abort current step")

    def _find(self, choice):
        for number, item in enumerate(self.items, start=1):
            if choice == str(number) or (item.shortcut and choice == item.shortcut):
                return item
        return None

    def run(self):
        from cli.help import show_help_menu  # local import avoids circular dependency

        while True:
            self._render()
            try:
                choice = prompt("Select an option: ").lower()
            except CancelInput:
                return
            if choice in ("0", "back"):
                return
            item = self._find(choice)
            if item is None:
                if choice in ("q", "quit", "exit"):
                    raise ExitProgram()
                if choice in ("h", "help"):
                    show_help_menu()
                    continue
                print("Invalid option. Please choose a number or shortcut from the menu.")
                continue
            try:
                item.action()
            except CancelInput:
                print("Operation cancelled.")
            except ExitProgram:
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error("MENU", f"{self.title}: {exc}")
                print("An unexpected error occurred. The operation was aborted; the system is still running.")
