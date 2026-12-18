"""Shared command-line helpers: input, validated prompts, menus and tables."""
import getpass

from config.settings import CANCEL_WORD
from utils.validators import validator


class ExitRequested(Exception):
    """Raised when the user asks to quit the whole program."""


def read_input(prompt_text: str) -> str:
    try:
        return input(prompt_text).strip()
    except EOFError:
        raise ExitRequested()


def read_password(prompt_text: str):
    """Read a password without echo. Returns None if the user cancels."""
    try:
        value = getpass.getpass(prompt_text)
    except EOFError:
        raise ExitRequested()
    if value == CANCEL_WORD:
        return None
    return value


def ask_valid(label, check, optional=False):
    """Prompt until check(value) passes. Returns the text, '' for skipped optional input, or None if cancelled."""
    while True:
        raw = read_input(f"{label}: ")
        if raw.lower() == CANCEL_WORD:
            return None
        if raw == "" and optional:
            return ""
        ok, msg = check(raw)
        if ok:
            return raw
        print(f"  Invalid input: {msg}")


def ask_new_password():
    """Prompt for a new password twice. Returns the password or None if cancelled."""
    while True:
        first = read_password("New password (6-40 characters, /cancel to abort): ")
        if first is None:
            return None
        ok, msg = validator.validate_password(first)
        if not ok:
            print(f"  Invalid input: {msg}")
            continue
        second = read_password("Confirm password: ")
        if second is None:
            return None
        if second != first:
            print("  Passwords do not match. Please try again.")
            continue
        return first


def ask_change(label, check, allow_clear=False):
    """Optional update prompt. Returns (changed, value); value is None when cleared."""
    hint = " (blank = keep, '-' = clear)" if allow_clear else " (blank = keep)"
    while True:
        raw = read_input(f"{label}{hint}: ")
        if raw == "":
            return False, None
        if allow_clear and raw == "-":
            return True, None
        ok, msg = check(raw)
        if ok:
            return True, raw
        print(f"  Invalid input: {msg}")


def confirm(question: str) -> bool:
    answer = read_input(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def resolve_choice(options, raw):
    """Map a typed number or shortcut letter to the option key."""
    for key, shortcut, _label in options:
        if raw == key or (shortcut and raw == shortcut):
            return key
    return None


def show_shortcuts():
    print("Shortcut keys: h = help | q = quit | 0 = back (or exit at the main menu)")
    print("Shortcut letters are shown in brackets next to each option; /cancel aborts an input prompt.")


def print_menu(title, options):
    print("\n" + "=" * 64)
    print(title)
    print("-" * 64)
    for key, shortcut, label in options:
        hint = f"[{shortcut}]" if shortcut else ""
        print(f"  {key:>2}. {label:<42} {hint}")
    print("-" * 64)
    print("  Shortcuts: h = help | q = quit | 0 = back")


def run_menu(title, options, handlers, help_func=None):
    """Generic menu loop. Key '0' returns to the parent menu (or runs its handler if present)."""
    while True:
        print_menu(title, options)
        raw = read_input("Enter choice: ").lower()
        if raw in ("h", "help", "?"):
            if help_func:
                help_func()
            else:
                show_shortcuts()
            continue
        if raw in ("q", "quit"):
            raise ExitRequested()
        key = resolve_choice(options, raw)
        if key is None:
            print("Invalid choice. Please try again, or press h for help.")
            continue
        if key == "0":
            handler = handlers.get("0")
            if handler:
                handler()
            return
        handler = handlers.get(key)
        if handler:
            handler()


def print_table(headers, rows):
    if not rows:
        print("(no records)")
        return
    texts = [[("" if value is None else str(value)) for value in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in texts:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], min(len(cell), 40))
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(line)
    print("| " + " | ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers)) + " |")
    print(line)
    for row in texts:
        cells = []
        for index, cell in enumerate(row):
            shown = cell if len(cell) <= 40 else cell[:37] + "..."
            cells.append(shown.ljust(widths[index]))
        print("| " + " | ".join(cells) + " |")
    print(line)
