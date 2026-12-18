"""Multi-level command menu system with shortcut keys."""
from cli.console import read_line
from utils.logger import log_error

EXIT_APP = "exit"


class MenuOption:
    def __init__(self, shortcut, label, action):
        self.shortcut = shortcut
        self.label = label
        self.action = action


def run_menu(title, options, root=False):
    """Display a menu and dispatch the user's choice.

    Users may type the option number or its shortcut key. '0' returns to the
    previous menu (or exits the system for the root menu). An action returning
    EXIT_APP ends the whole navigation chain.
    """
    while True:
        print(f"\n===== {title} =====")
        for index, option in enumerate(options, start=1):
            print(f"  [{index}] {option.label:<34} (shortcut: {option.shortcut})")
        print(f"  [0] {'Exit system' if root else 'Back to previous menu'}")
        choice = read_line("Select an option (number or shortcut): ").lower()
        if choice == "0":
            return EXIT_APP if root else None
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(options):
                selected = options[index - 1]
        else:
            for option in options:
                if option.shortcut == choice:
                    selected = option
                    break
        if selected is None:
            print("  Invalid option. Please choose a number or shortcut shown above.")
            continue
        try:
            result = selected.action()
        except (KeyboardInterrupt, SystemExit):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("MENU", f"{selected.label}: {exc}")
            print("  An unexpected error occurred. The operation was cancelled.")
            continue
        if result == EXIT_APP:
            return EXIT_APP
