"""Multi-level menu engine with numeric selection, shortcut keys and error isolation."""
from ui.console import CancelInput, ExitProgram, ask, print_error, print_info
from ui.help_info import show_shortcut_help
from utils.logger import log_error


class Menu:
    """A menu of actions. Handlers may return 'EXIT' to leave the whole program."""

    def __init__(self, title, back_label="Back to previous menu"):
        self.title = title
        self.back_label = back_label
        self._items = []

    def add_item(self, label, handler, shortcut=None):
        self._items.append({
            "label": label,
            "handler": handler,
            "shortcut": shortcut.lower() if shortcut else None,
        })

    def _find(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self._items):
                return self._items[index - 1]
            return None
        for item in self._items:
            if item["shortcut"] and item["shortcut"] == choice:
                return item
        return None

    def show(self):
        print()
        print("=" * 60)
        print(f" {self.title}")
        print("=" * 60)
        for number, item in enumerate(self._items, start=1):
            hint = f"  [{item['shortcut']}]" if item["shortcut"] else ""
            print(f"  {number}. {item['label']}{hint}")
        print(f"  0. {self.back_label}  [0 / b]")
        print("  h. Shortcut key help  [h]")

    def run(self):
        while True:
            self.show()
            choice = ask("Enter option: ").lower()
            if choice in ("0", "b"):
                return None
            if choice in ("h", "?"):
                show_shortcut_help()
                continue
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Please choose a number or shortcut shown in the menu.")
                continue
            result = None
            try:
                result = item["handler"]()
            except CancelInput:
                print_info("Operation cancelled.")
            except ExitProgram:
                raise
            except Exception as exc:
                log_error(f"menu '{self.title}'", repr(exc))
                print_error("An unexpected error occurred. The operation was aborted; the system is still running.")
            if result == "EXIT":
                return "EXIT"
