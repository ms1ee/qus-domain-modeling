"""Console helpers: menus with shortcut keys, validated prompts, confirmations and tables."""
from dataclasses import dataclass
from typing import Callable

from utils.logger import log_error

CANCEL_TOKEN = "/cancel"


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    handler: Callable[[], None]


def print_title(title):
    line = "=" * 64
    print()
    print(line)
    print(f" {title}")
    print(line)


def print_info(message):
    print(f"[INFO] {message}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_warning(message):
    print(f"[WARNING] {message}")


def print_result(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def ask_valid(label, validate_fn, required=True):
    """Prompt until the input passes validate_fn.

    Returns the stripped input, "" for skipped optional input, or None when the user
    types /cancel.
    """
    while True:
        raw = input(f"{label}: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            return None
        if not raw and not required:
            return ""
        ok, error = validate_fn(raw)
        if ok:
            return raw
        print_error(error)


def confirm(message):
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("\nPress Enter to continue...")


def print_table(headers, rows):
    if not rows:
        print("  (no records found)")
        return

    def clip(value, width=40):
        text = "" if value is None else str(value)
        return text if len(text) <= width else text[: width - 3] + "..."

    table = [[clip(v) for v in row[: len(headers)]] for row in rows]
    widths = [len(h) for h in headers]
    for row in table:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    print("  " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in table:
        print("  " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def run_menu(title, items, back_label="Back", allow_help=True):
    """Display a menu and dispatch the chosen item until the user goes back.

    Every item can be selected by its number or its shortcut letter. '0' or 'q' goes back;
    'h' opens help (when allowed).
    """
    while True:
        print_title(title)
        for item in items:
            shortcut = f" (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{shortcut}")
        print(f"  [0] {back_label} (shortcut: q)")
        if allow_help:
            print("  Type 'h' at any menu to open help.")
        choice = input("Select an option: ").strip().lower()
        if choice in ("0", "q"):
            return
        if allow_help and choice == "h":
            from cli.help_menu import show_help_menu  # local import avoids a cycle

            show_help_menu()
            continue
        selected = None
        if choice:
            for item in items:
                if choice == item.key.lower() or choice == item.shortcut.lower():
                    selected = item
                    break
        if selected is None:
            print_error("Invalid option. Please choose a number or shortcut from the menu.")
            continue
        try:
            selected.handler()
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:  # keep the program running on unexpected failures
            log_error("menu", f"{title} / {selected.label}: {exc}")
            print_error("An unexpected error occurred. The operation was cancelled and logged.")
