"""Generic command-line menu framework and input helpers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from utils.logger import log_error

MenuAction = Callable[[], Optional[str]]
Checker = Callable[[str], tuple[bool, str]]
BACK_KEYS = ("0", "back")
HELP_KEYS = ("?",)


@dataclass(frozen=True)
class MenuItem:
    shortcut: str
    label: str
    action: MenuAction


def print_banner(title: str) -> None:
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def print_table(headers: Sequence[str], rows: Sequence[Sequence]) -> None:
    if not rows:
        print("(no records)")
        return
    text_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    fmt = "  ".join(f"{{:<{width}}}" for width in widths)
    print(fmt.format(*headers))
    print("  ".join("-" * width for width in widths))
    for row in text_rows:
        print(fmt.format(*row))


def pause() -> None:
    input("\nPress Enter to continue...")


def show_result(success: bool, message: str) -> None:
    prefix = "[OK] " if success else "[ERROR] "
    print(f"\n{prefix}{message}")
    pause()


def confirm(prompt: str) -> bool:
    answer = input(f"{prompt} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def ask(prompt: str, check: Optional[Checker] = None, allow_empty: bool = False) -> Optional[str]:
    """Prompt until a valid value is entered. Returns None if the user types 'cancel'."""
    while True:
        raw = input(f"{prompt} (or 'cancel'): ").strip()
        if raw.lower() == "cancel":
            return None
        if raw == "":
            if allow_empty:
                return ""
            print("This field cannot be empty. Please try again.")
            continue
        if check is not None:
            ok, message = check(raw)
            if not ok:
                print(f"Invalid input: {message}")
                continue
        return raw


def _find_item(choice: str, items: Sequence[MenuItem]) -> Optional[MenuItem]:
    if choice.isdigit():
        index = int(choice)
        if 1 <= index <= len(items):
            return items[index - 1]
        return None
    for item in items:
        if item.shortcut.lower() == choice:
            return item
    return None


def _show_menu_help() -> None:
    print("\nHow to navigate:")
    print("  - Type the item number or its shortcut letter and press Enter.")
    print("  - Type 0 to go back to the previous menu.")
    print("  - Type ? to show this help again.")
    print("  - Type 'cancel' at any input prompt to abort the current operation.")
    pause()


def run_menu(title: str, items: Sequence[MenuItem], back_label: str = "Back") -> Optional[str]:
    """Show a menu and dispatch selections.

    Returns None when the user goes back, or 'exit' / 'logout' when an action requests it.
    """
    while True:
        print_banner(title)
        for index, item in enumerate(items, start=1):
            print(f"  {index:>2}. {item.label:<40} [{item.shortcut}]")
        print(f"   0. {back_label:<40} [0]")
        print("   ?. Show shortcut help")
        choice = input("\nSelect an option: ").strip().lower()
        if choice in BACK_KEYS:
            return None
        if choice in HELP_KEYS:
            _show_menu_help()
            continue
        item = _find_item(choice, items)
        if item is None:
            print("Invalid option. Enter a number, a shortcut letter, 0 to go back or ? for help.")
            continue
        try:
            result = item.action()
        except Exception as exc:  # the program must never crash on an action
            log_error("menu_action", f"{title}: {exc}")
            print("An unexpected error occurred. The operation was cancelled.")
            continue
        if result in ("exit", "logout"):
            return result
