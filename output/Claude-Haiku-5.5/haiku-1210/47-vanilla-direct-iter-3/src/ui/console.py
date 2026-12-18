"""Console helpers: prompts, tables, confirmation and a reusable multi-level Menu class."""
import getpass
from collections import namedtuple

from utils.logger import log_error

CANCEL_WORD = "/cancel"

MenuItem = namedtuple("MenuItem", ["shortcut", "label", "handler", "submenu"], defaults=(False,))


class CancelInput(Exception):
    """Raised when the user types the cancel keyword at a prompt."""


def print_header(title):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def read_input(prompt=""):
    value = input(prompt)
    if value.strip() == CANCEL_WORD:
        raise CancelInput()
    return value.strip()


def read_secret(prompt=""):
    value = getpass.getpass(prompt)
    if value.strip() == CANCEL_WORD:
        raise CancelInput()
    return value


def prompt_field(label, check, required=True, default=None, secret=False):
    """Prompt until the value passes check(value) -> (bool, error). Returns str or None."""
    while True:
        if default is not None:
            suffix = f" [{default}]"
        elif not required:
            suffix = " (optional, Enter to skip)"
        else:
            suffix = ""
        prompt = f"{label}{suffix}: "
        raw = read_secret(prompt) if secret else read_input(prompt)
        if raw == "":
            if default is not None:
                return str(default)
            if not required:
                return None
        ok, error = check(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error} Please try again (or type {CANCEL_WORD}).")


def confirm(question):
    return read_input(f"{question} (y/N): ").lower() in ("y", "yes")


def pause():
    try:
        input("\nPress Enter to continue...")
    except EOFError:
        pass


def print_result(ok, message):
    status = "SUCCESS" if ok else "FAILED"
    print(f"\n[{status}] {message}")


def print_pairs(pairs):
    if not pairs:
        return
    width = max(len(label) for label, _ in pairs)
    for label, value in pairs:
        shown = "-" if value is None else value
        print(f"  {label.ljust(width)} : {shown}")


def print_table(rows, columns):
    """columns: list of (key, title, width)."""
    if not rows:
        print("  (no records found)")
        return
    header = " | ".join(title.ljust(width) for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "" if value is None else str(value)
            if len(text) > width:
                text = text[: width - 3] + "..." if width > 3 else text[:width]
            cells.append(text.ljust(width))
        print("  " + " | ".join(cells))
    print(f"  ({len(rows)} record(s))")


def show_shortcut_help():
    print_header("SHORTCUT KEYS")
    print("  Type the number or the shortcut letter shown in brackets.")
    print("  0 or q    returns to the previous menu.")
    print("  ?         shows this help in any menu.")
    print(f"  {CANCEL_WORD}  cancels the current input or operation.")


class Menu:
    """A numbered/shortcut menu. Items with submenu=True do not pause after running."""

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = list(items)
        self.back_label = back_label

    def _find(self, choice):
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(self.items):
                return self.items[index]
            return None
        for item in self.items:
            if item.shortcut == choice:
                return item
        return None

    def run(self, back_label=None):
        label = back_label or self.back_label
        while True:
            print_header(self.title)
            for number, item in enumerate(self.items, start=1):
                print(f"  {number:>2}. {item.label:<36} [{item.shortcut}]")
            print(f"   0. {label:<36} [q]")
            print("  Type a number or shortcut key. '?' shows help.")
            try:
                choice = read_input("Select an option: ").lower()
            except CancelInput:
                return
            if choice in ("0", "q"):
                return
            if choice == "?":
                show_shortcut_help()
                continue
            if choice == "":
                continue
            item = self._find(choice)
            if item is None:
                print("  Unknown option. Please try again.")
                continue
            try:
                item.handler()
            except CancelInput:
                print("  Operation cancelled.")
                continue
            except Exception as exc:  # The program must keep running after unexpected errors.
                log_error(f"MENU {item.label}", repr(exc))
                print("  An unexpected error occurred and the operation was cancelled. The system is still running.")
                continue
            if not item.submenu:
                pause()
