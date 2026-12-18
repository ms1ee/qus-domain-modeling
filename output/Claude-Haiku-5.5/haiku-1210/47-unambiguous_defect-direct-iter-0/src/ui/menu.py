"""Generic multi-level command menu with number and shortcut-key selection."""
from ui.console import ask, CancelInput, print_error, print_info, print_header
from ui.help import show_shortcut_help


class MenuOption:
    """One menu entry: number, shortcut letter, label and the action to run."""

    def __init__(self, number, shortcut, label, action):
        self.number = str(number)
        self.shortcut = str(shortcut).lower()
        self.label = label
        self.action = action


class Menu:
    """A menu loop. Returns when the user goes back (if allowed)."""

    def __init__(self, title, options, allow_back=True):
        self.title = title
        self.options = options
        self.allow_back = allow_back

    def _render(self):
        print_header(self.title)
        for option in self.options:
            print(f"  [{option.number}] {option.label:<40} (shortcut: {option.shortcut})")
        print("-" * 64)
        if self.allow_back:
            print("  [b] Back to previous menu     [?] Shortcut key help")
        else:
            print("  [?] Shortcut key help")

    def _find(self, choice):
        for option in self.options:
            if choice == option.number or choice == option.shortcut:
                return option
        return None

    def run(self):
        while True:
            self._render()
            try:
                choice = ask("Select an option: ").lower()
            except CancelInput:
                if self.allow_back:
                    return
                continue
            if choice == "?":
                show_shortcut_help()
                continue
            if choice in ("b", "back") and self.allow_back:
                return
            option = self._find(choice)
            if option is None:
                print_error(f"Invalid option '{choice}'. Enter a number, a shortcut key, or '?' for help.")
                continue
            try:
                option.action()
            except CancelInput:
                print_info("Operation cancelled. Returning to the menu.")
