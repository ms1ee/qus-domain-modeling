"""Generic multi-level menu framework with numbered options, shortcut keys and navigation."""
from ui.console import CancelInput, pause, print_error, print_info, print_title
from utils.database import DatabaseError
from utils.logger import log_error


class ExitProgram(Exception):
    """Raised to quit the whole application."""


class MenuItem:
    """One menu option."""

    def __init__(self, label, handler, shortcut=None, submenu=False):
        self.label = label
        self.handler = handler
        self.shortcut = shortcut
        self.pause_after = not submenu


class Menu:
    """Displays options, dispatches input and handles errors safely.

    Global commands: number or shortcut letter to select, 'b' back (when allowed),
    '?' shortcut help, 'q' quit the program.
    """

    def __init__(self, title, items, allow_back=True):
        self.title = title
        self.items = items
        self.allow_back = allow_back

    def render(self):
        print_title(self.title)
        for number, item in enumerate(self.items, start=1):
            shortcut = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {number}. {item.label}{shortcut}")
        print()
        back_hint = "b = back" if self.allow_back else "b = not available here"
        print(f"Commands: number/shortcut = select | {back_hint} | ? = shortcut help | q = quit program")

    def find(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item.shortcut and item.shortcut == choice:
                return item
        return None

    def show_shortcuts(self):
        print_info("Shortcut keys in this menu:")
        for item in self.items:
            if item.shortcut:
                print(f"    {item.shortcut} -> {item.label}")
        print("    b -> back to previous menu")
        print("    q -> quit the program")
        print("    /back or /cancel -> cancel the current form")

    def _dispatch(self, item):
        try:
            item.handler()
        except CancelInput:
            print_info("Operation cancelled.")
        except ExitProgram:
            raise
        except DatabaseError as exc:
            log_error("MENU", f"{item.label}: {exc}")
            print_error("A database error occurred. The operation was not completed.")
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:  # The program must keep running.
            log_error("MENU", f"{item.label}: {exc!r}")
            print_error("An unexpected error occurred. Details were written to the log.")
        if item.pause_after:
            pause()

    def run(self):
        while True:
            self.render()
            choice = input("Select: ").strip().lower()
            if choice == "":
                continue
            if choice == "q":
                raise ExitProgram()
            if choice == "b":
                if self.allow_back:
                    return
                print_error("Back is not available in this menu. Use the exit option or 'q'.")
                continue
            if choice == "?":
                self.show_shortcuts()
                continue
            item = self.find(choice)
            if item is None:
                print_error("Unknown option. Type ? to see the shortcut keys.")
                continue
            self._dispatch(item)
