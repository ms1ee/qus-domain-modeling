"""Generic multi-option menu with numbers, shortcut keys, help and back navigation."""
from cli.console import ExitRequested, prompt
from cli.help import show_help
from utils.logger import log_error


class Menu:
    """options: list of (shortcut_letter, label, action_callable)."""

    def __init__(self, title, options):
        self.title = title
        self.options = options

    def render(self):
        print()
        print("=" * 70)
        print(f" {self.title}")
        print("=" * 70)
        for index, (shortcut, label, _) in enumerate(self.options, start=1):
            print(f"  [{index}] {label}  (shortcut: {shortcut})")
        print("  [?] Help    [b] Back")

    def find_action(self, choice):
        for index, (shortcut, _, action) in enumerate(self.options, start=1):
            if choice == str(index) or choice == shortcut:
                return action
        return None

    def run(self):
        while True:
            self.render()
            choice = prompt("Select an option").lower()
            if choice in ("b", "back"):
                return
            if choice == "?":
                show_help()
                continue
            action = self.find_action(choice)
            if action is None:
                print("  Invalid choice. Enter a number, a shortcut key, ? for help or b to go back.")
                continue
            try:
                action()
            except (ExitRequested, KeyboardInterrupt):
                raise
            except Exception as exc:  # Keep the system running on unexpected errors.
                log_error("MENU", f"{self.title}: {exc}")
                print("  An unexpected error occurred. The operation was cancelled; the system is still running.")
