"""Generic multi-level command menu with numeric and shortcut-key navigation."""
from dataclasses import dataclass
from typing import Callable

from cli.console import CancelInput, ExitRequested, ask
from utils.logger import log_error


@dataclass
class MenuOption:
    key: str
    shortcut: str
    label: str
    action: Callable[[], None]


class Menu:
    BACK_KEYS = ("0", "back")

    def __init__(self, title: str, options, allow_back: bool = True) -> None:
        self.title = title
        self.allow_back = allow_back
        self.options = [o if isinstance(o, MenuOption) else MenuOption(*o) for o in options]

    def _render(self) -> None:
        print(f"\n=== {self.title} ===")
        for opt in self.options:
            print(f"  [{opt.key}] {opt.label:<38} (shortcut: {opt.shortcut})")
        if self.allow_back:
            print("  [0] Back to previous menu            (shortcut: back)")
        print("  [?] Help")

    def _find(self, choice: str) -> MenuOption | None:
        for opt in self.options:
            if choice == opt.key.lower() or choice == opt.shortcut.lower():
                return opt
        return None

    def run(self) -> None:
        while True:
            self._render()
            choice = ask("Select: ").strip().lower()
            if choice == "?":
                from cli.help_menu import show_quick_help  # lazy import avoids a cycle
                show_quick_help()
                continue
            if self.allow_back and choice in self.BACK_KEYS:
                return
            option = self._find(choice)
            if option is None:
                print("  Invalid option. Enter a number or shortcut key, or '?' for help.")
                continue
            try:
                option.action()
            except CancelInput:
                print("  Operation cancelled.")
            except ExitRequested:
                raise
            except Exception as exc:  # the program must keep running
                log_error("MENU", f"{self.title} / {option.label}: {exc!r}")
                print("  An unexpected error occurred. The system is still running; details were logged.")
