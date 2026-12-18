"""Generic multi-level menu with numeric keys, shortcut letters and help."""
from cli.console import ExitRequested, print_error, read_input
from utils.logger import log_error

DEFAULT_HELP = (
    "Navigation help:\n"
    "  - Type the number or the shortcut letter shown next to an option and press Enter.\n"
    "  - Type 0 or q to go back to the previous menu.\n"
    "  - At any input prompt, type /back to cancel the current operation.\n"
    "  - Press Ctrl+C at any time to exit the program."
)


class MenuItem:
    def __init__(self, key, shortcut, label, action):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


class Menu:
    def __init__(self, title, items, back_label="Back", help_text=None):
        self.title = title
        self.items = list(items)
        self.back_label = back_label
        self.help_text = help_text or DEFAULT_HELP

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut:
                return item
        return None

    def render(self):
        width = 62
        print()
        print("=" * width)
        print(f" {self.title}")
        print("=" * width)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<36}(shortcut: {item.shortcut})")
        print(f"  [0] {self.back_label:<36}(shortcut: q)")
        print("  Enter ? for help.")

    def run(self):
        """Display the menu until the user goes back."""
        while True:
            self.render()
            choice = read_input("Select an option: ").lower()
            if choice == "":
                continue
            if choice in ("0", "q"):
                return
            if choice == "?":
                print(self.help_text)
                continue
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Please choose a number or shortcut from the menu.")
                continue
            try:
                item.action()
            except ExitRequested:
                raise
            except Exception as exc:  # Safety net: the program must keep running.
                log_error(f"MENU:{self.title}", repr(exc))
                print_error("An unexpected error occurred. The operation was cancelled.")
