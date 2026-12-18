"""Multi-level menu system with numeric and shortcut-key navigation."""
from cli import help_text
from cli.console import BackToMenu, ExitRequested, prompt
from utils.logger import log_error

EXIT_MENU = "__exit_menu__"


class MenuItem:
    """One selectable menu entry. action is a zero-argument callable."""

    def __init__(self, label, action, shortcut=None):
        self.label = label
        self.action = action
        self.shortcut = shortcut.lower() if shortcut else None


class Menu:
    """A menu level. '0' or 'q' returns to the parent level; '?' shows shortcut help."""

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = list(items)
        self.back_label = back_label
        seen = set()
        for item in self.items:
            if item.shortcut:
                if item.shortcut in seen or item.shortcut in ("0", "q", "?"):
                    raise ValueError(f"Duplicate or reserved shortcut '{item.shortcut}' in {title}")
                seen.add(item.shortcut)

    def render(self):
        print()
        print(f"=== {self.title} ===")
        for index, item in enumerate(self.items, start=1):
            shortcut = f" ({item.shortcut})" if item.shortcut else ""
            print(f"  [{index}]{shortcut} {item.label}")
        print(f"  [0] {self.back_label} (or q)")
        print("  [?] Shortcut help")

    def _resolve(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item.shortcut == choice:
                return item
        return None

    def run(self):
        """Display the menu until the user goes back (or the item returns EXIT_MENU)."""
        while True:
            self.render()
            choice = prompt("Enter choice: ").lower()
            if choice == "":
                continue
            if choice in ("0", "q"):
                return
            if choice == "?":
                help_text.show_shortcut_help()
                continue
            item = self._resolve(choice)
            if item is None:
                print("Invalid choice. Enter a number or a shortcut key shown in the menu.")
                continue
            try:
                result = item.action()
            except BackToMenu:
                print("Operation cancelled.")
                continue
            except ExitRequested:
                raise
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"MENU:{self.title}", f"{type(exc).__name__}: {exc}")
                print("An unexpected error occurred; the operation was aborted. The system is still running.")
                continue
            if result == EXIT_MENU:
                return
