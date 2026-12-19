"""Reusable command-line building blocks: prompts, menus, tables and messages."""

import getpass

from utils.database import DB_ERRORS
from utils.logger import log_error

CANCEL_TOKENS = ("/back", "/cancel")
BACK_KEY = "0"
HELP_KEYS = ("h", "help")


def print_title(text: str) -> None:
    width = max(60, len(text) + 4)
    print()
    print("=" * width)
    print(f"  {text}")
    print("=" * width)


def print_section(text: str) -> None:
    print(f"\n--- {text} ---")


def print_success(message: str) -> None:
    print(f"[OK] {message}")


def print_error(message: str) -> None:
    print(f"[ERROR] {message}")


def print_info(message: str) -> None:
    print(f"[INFO] {message}")


def print_result(ok: bool, message: str) -> None:
    if ok:
        print_success(message)
    else:
        print_error(message)


def print_table(headers, rows) -> None:
    if not rows:
        print_info("No records found.")
        return
    text_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = " | ".join(str(header).ljust(widths[i]) for i, header in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in text_rows:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def prompt(text: str) -> str:
    return input(text).strip()


def prompt_validated(label, validate_fn, optional=False):
    """Prompt until the input passes validate_fn.

    Returns the input text, "" for a skipped optional field, or None when the user types /back.
    """
    hint = " (Enter to skip)" if optional else ""
    while True:
        raw = prompt(f"{label}{hint} [/back to cancel]: ")
        if raw.lower() in CANCEL_TOKENS:
            return None
        if optional and raw == "":
            return ""
        ok, message = validate_fn(raw)
        if not ok:
            print_error(message)
            continue
        if message:
            print_info(message)
        return raw


def prompt_password(label: str):
    """Read a password without echoing it. Returns None when the user types /back."""
    raw = getpass.getpass(f"{label}: ")
    if raw.strip().lower() in CANCEL_TOKENS:
        return None
    return raw


def confirm(message: str) -> bool:
    answer = prompt(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause() -> None:
    prompt("\nPress Enter to continue...")


class MenuItem:
    """One selectable entry in a menu."""

    def __init__(self, label: str, action, shortcut=None):
        self.label = label
        self.action = action
        self.shortcut = shortcut


def run_action(action):
    """Run a menu action, catching errors so the program keeps running."""
    try:
        return action()
    except (KeyboardInterrupt, EOFError):
        raise
    except DB_ERRORS as exc:
        log_error("menu_action", str(exc))
        print_error("A database error occurred. Please try again.")
        pause()
    except Exception as exc:  # Keep the program alive on unexpected errors.
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print_error("An unexpected error occurred. The operation was cancelled.")
        pause()
    return None


class Menu:
    """A numbered, shortcut-aware menu.

    An action may return "logout" or "exit" to propagate that signal to the caller.
    Entering 0 returns None; entering h opens the help callback when one is supplied.
    """

    def __init__(self, title: str, items, help_func=None, back_label: str = "Back"):
        self.title = title
        self.items = list(items)
        self.help_func = help_func
        self.back_label = back_label

    def _render(self) -> None:
        print_title(self.title)
        for number, item in enumerate(self.items, start=1):
            shortcut = f" [{item.shortcut}]" if item.shortcut else ""
            print(f"  {number}. {item.label}{shortcut}")
        print(f"  {BACK_KEY}. {self.back_label}")
        if self.help_func is not None:
            print("  h. Help (instructions and shortcut keys)")

    def _find(self, raw: str):
        if raw.isdigit():
            index = int(raw)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item.shortcut and item.shortcut == raw:
                return item
        return None

    def run(self):
        while True:
            self._render()
            raw = prompt("Select an option: ").lower()
            if not raw:
                continue
            if raw == BACK_KEY:
                return None
            if raw in HELP_KEYS and self.help_func is not None:
                self.help_func()
                continue
            item = self._find(raw)
            if item is None:
                print_error("Unknown option. Enter a number, a shortcut key, 'h' for help or '0' to go back.")
                continue
            signal = run_action(item.action)
            if signal in ("logout", "exit"):
                return signal
