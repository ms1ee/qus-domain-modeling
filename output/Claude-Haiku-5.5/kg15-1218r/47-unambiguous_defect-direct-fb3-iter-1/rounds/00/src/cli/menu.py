"""Generic multi-level menu engine with numbers, shortcut keys and help."""

from dataclasses import dataclass
from typing import Callable, Optional

from cli.console import SessionExit, pause, print_banner, read_line
from utils.logger import log_error

EXIT = "exit"
BACK_KEYS = ("0", "back")
HELP_KEYS = ("h", "help", "?")


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Callable[[], Optional[str]]


class Menu:
    """Displays options, dispatches input and returns when the user goes back."""

    def __init__(self, title, items, back_label="Back", help_func=None):
        self.title = title
        self.items = items
        self.back_label = back_label
        self.help_func = help_func

    def render(self):
        print_banner(self.title)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<34} shortcut: {item.shortcut}")
        print(f"  [0] {self.back_label:<34} shortcut: back")
        if self.help_func:
            print(f"  [h] {'Help':<34} shortcut: help")

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut.lower():
                return item
        return None

    def run(self):
        """Run the menu loop. Returns EXIT to end the program, otherwise None."""
        while True:
            self.render()
            choice = read_line("Select an option: ").strip().lower()
            if choice in BACK_KEYS:
                return None
            if choice in HELP_KEYS and self.help_func:
                self.help_func()
                continue
            item = self._find(choice)
            if item is None:
                print("Unknown option. Enter a number or a shortcut shown in the menu.")
                continue
            try:
                result = item.action()
            except SessionExit:
                raise
            except Exception as exc:
                log_error("menu_action", f"{item.label}: {exc}")
                print("An unexpected error occurred. The operation was cancelled.")
                continue
            if result == EXIT:
                return EXIT


class MenuScreen:
    """Base class for screens that build their own menu items."""

    title = "Menu"
    back_label = "Back"
    use_help = True

    def build_items(self):
        return []

    def run(self):
        help_func = None
        if self.use_help:
            from cli.help_menu import show_help_menu

            help_func = show_help_menu
        return Menu(self.title, self.build_items(), self.back_label, help_func).run()


def pause_after(message_printer):
    """Helper to print a message and wait for the user."""
    message_printer()
    pause()
