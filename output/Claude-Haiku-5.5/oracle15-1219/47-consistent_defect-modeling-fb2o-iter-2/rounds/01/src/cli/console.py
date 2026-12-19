"""Reusable console helpers: prompts, menus, confirmations and table output."""
import getpass

from config.settings import CANCEL_TOKEN

BACK = "__back__"


class CancelInput(Exception):
    """Raised when the user types the cancel token during an input prompt."""


def print_header(title):
    line = "=" * max(40, len(title) + 4)
    print(f"\n{line}\n  {title}\n{line}")


def print_table(headers, rows):
    """Print rows as an aligned text table."""
    str_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print("  ".join("-" * w for w in widths))
    for row in str_rows:
        print(fmt.format(*row))


def ask(prompt, check=None, allow_empty=False, default=None):
    """Prompt for a value, re-asking until it passes check. Typing the cancel token raises CancelInput."""
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            raise CancelInput()
        if not raw:
            if default:
                return default
            if allow_empty:
                return ""
            print("[INVALID] This field cannot be empty.")
            continue
        if check is not None:
            ok, err = check(raw)
            if not ok:
                print(f"[INVALID] {err}")
                continue
        return raw


def ask_secret(prompt):
    """Prompt for a hidden value (passwords)."""
    raw = getpass.getpass(f"{prompt}: ")
    if raw.strip().lower() == CANCEL_TOKEN:
        raise CancelInput()
    return raw


def confirm(message):
    """Yes/no confirmation. Anything other than 'y' or 'yes' means no."""
    raw = input(f"{message} [y/N]: ").strip().lower()
    return raw in ("y", "yes")


def show_shortcut_help():
    print("\nShortcut keys:")
    print("  <number>  choose the numbered option")
    print("  <letter>  choose the option by its bracketed shortcut letter (case-insensitive)")
    print("  0         go back to the previous menu (or log out / exit at the top level)")
    print("  ?         show this shortcut help")
    print(f"  {CANCEL_TOKEN}  cancel the current input form at any prompt")


def choose(title, options, back_label="Back"):
    """Show a menu and return the key of the chosen option, or BACK.

    options: list of (key, shortcut_letter, label)
    """
    while True:
        print_header(title)
        for index, (_key, shortcut, label) in enumerate(options, 1):
            print(f"  {index}. {label}  [{shortcut}]")
        print(f"  0. {back_label}")
        raw = input("Select an option (? for shortcut help): ").strip()
        choice = raw.lower()
        if choice == "?":
            show_shortcut_help()
            continue
        if choice == "0":
            return BACK
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return options[int(choice) - 1][0]
        for key, shortcut, _label in options:
            if choice == shortcut.lower():
                return key
        print("[INVALID] Unknown choice. Enter a number, a shortcut letter, 0 to go back, or ? for help.")
