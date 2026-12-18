"""Console helpers shared by all menus: prompts, validated input, tables and the menu loop."""
import getpass
from dataclasses import dataclass
from typing import Callable, Optional

CANCEL_WORD = "/cancel"
WIDTH = 66


class ExitRequested(Exception):
    """Raised when the user chooses to exit the whole program."""


@dataclass
class MenuItem:
    label: str
    shortcut: str
    action: Callable[[], None]
    submenu: bool = False


def print_header(title: str) -> None:
    print()
    print("=" * WIDTH)
    print(f" {title}")
    print("=" * WIDTH)


def print_info(message: str) -> None:
    print(f"  [+] {message}")


def print_error(message: str) -> None:
    print(f"  [!] {message}")


def print_result(result) -> bool:
    """Print a (success, message) tuple and return the success flag."""
    ok, message = result
    if ok:
        print_info(message)
    else:
        print_error(message)
    return ok


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_secret(prompt: str) -> str:
    return getpass.getpass(prompt).strip()


def ask_valid(prompt, validate, optional=False, secret=False) -> Optional[str]:
    """Prompt until validate(value) passes. Returns None when the user cancels."""
    while True:
        full_prompt = f"{prompt} ({CANCEL_WORD} to cancel): "
        raw = ask_secret(full_prompt) if secret else ask(full_prompt)
        if raw.lower() == CANCEL_WORD:
            return None
        if optional and raw == "":
            return ""
        ok, message = validate(raw)
        if ok:
            return raw
        print_error(message)


def ask_optional(prompt: str) -> str:
    return ask(f"{prompt} (Enter to skip): ")


def confirm(message: str) -> bool:
    answer = ask(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def _cell(value) -> str:
    return "-" if value is None or value == "" else str(value)


def print_table(rows, columns) -> None:
    """Print rows (dicts) as a text table. columns is a list of (key, label)."""
    if not rows:
        print_info("No records found.")
        return
    widths = []
    for key, label in columns:
        width = len(label)
        for row in rows:
            width = max(width, min(len(_cell(row.get(key))), 30))
        widths.append(width)
    header = "  ".join(label.ljust(w) for (_, label), w in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        line = "  ".join(_cell(row.get(key))[:w].ljust(w) for (key, _), w in zip(columns, widths))
        print("  " + line)


def pause() -> None:
    ask("\n  Press Enter to continue...")


def run_menu(title, items, help_func=None) -> None:
    """Display a menu and dispatch selections by number or shortcut key until 0 (back)."""
    while True:
        print_header(title)
        for number, item in enumerate(items, start=1):
            print(f"  {number}. {item.label:<42} [{item.shortcut}]")
        print("  0. Back / Exit")
        print("  ?. Help")
        choice = ask("\n  Select an option: ").lower()
        if not choice:
            continue
        if choice in ("0", "back", "exit"):
            return
        if choice in ("?", "help"):
            if help_func is not None:
                help_func()
            else:
                print_info("Type an option number or its shortcut key. Use 0 to go back.")
            pause()
            continue
        selected = None
        for number, item in enumerate(items, start=1):
            if choice == str(number) or choice == item.shortcut.lower():
                selected = item
                break
        if selected is None:
            print_error("Invalid option. Please try again.")
            continue
        selected.action()
        if not selected.submenu:
            pause()
