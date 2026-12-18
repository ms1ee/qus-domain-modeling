"""Generic multi-level command menu with numeric keys, shortcut keys and help."""
from cli.console import ExitRequested, ask, confirm, pause, print_error, print_header, print_info
from utils.logger import log_error

BACK = "back"
EXIT = "exit"


class MenuItem:
    """A selectable menu entry. action() may return BACK or EXIT to leave the menu."""

    def __init__(self, key, label, action, shortcut=None):
        self.key = str(key).lower()
        self.label = label
        self.action = action
        self.shortcut = shortcut.lower() if shortcut else None


class Menu:
    """Runs a menu loop. Global keys: '?' help, 'q' quit system."""

    def __init__(self, title, items, help_callback=None):
        self.title = title
        self.items = items
        self.help_callback = help_callback

    def render(self):
        print_header(self.title)
        for item in self.items:
            shortcut = f"  (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{shortcut}")
        print("  [?] Help        [q] Quit system")

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut:
                return item
        return None

    def run(self):
        """Run the menu until BACK or EXIT is returned."""
        while True:
            self.render()
            choice = ask("Select an option").lower()
            if not choice:
                continue
            if choice == "?":
                if self.help_callback is not None:
                    self.help_callback()
                else:
                    print_info("Help is not available in this menu.")
                continue
            if choice == "q":
                if confirm("Exit the library management system?"):
                    return EXIT
                continue
            item = self._find(choice)
            if item is None:
                print_error(f"Invalid option '{choice}'. Enter a number or a shortcut key.")
                pause()
                continue
            try:
                result = item.action()
            except ExitRequested:
                raise
            except Exception as exc:  # keep the program alive on unexpected errors
                log_error("menu_action", f"{item.label}: {exc}")
                print_error("An unexpected error occurred. Please try again.")
                pause()
                continue
            if result in (BACK, EXIT):
                return result
