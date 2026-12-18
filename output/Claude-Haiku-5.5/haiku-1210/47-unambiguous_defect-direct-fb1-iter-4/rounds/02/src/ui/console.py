"""Console helpers: validated prompts, multi-level menus, shortcuts and confirmations."""

import getpass

from utils.logger import log_error

EXIT = "exit"
BACK = "back"
CANCEL_TOKEN = "!cancel"


class CancelInput(Exception):
    """Raised when the user types !cancel at any prompt."""


def ask(prompt_text, allow_empty=False) -> str:
    """Read a stripped line. Typing !cancel raises CancelInput."""
    while True:
        text = input(f"{prompt_text}: ").strip()
        if text.lower() == CANCEL_TOKEN:
            raise CancelInput()
        if text or allow_empty:
            return text
        print("  This field cannot be empty. (Type !cancel to go back.)")


def ask_secret(prompt_text, allow_empty=False) -> str:
    """Read a password without echoing it. Typing !cancel raises CancelInput."""
    while True:
        text = getpass.getpass(f"{prompt_text}: ")
        if text.strip().lower() == CANCEL_TOKEN:
            raise CancelInput()
        if text or allow_empty:
            return text
        print("  This field cannot be empty. (Type !cancel to go back.)")


def ask_validated(prompt_text, validate, allow_empty=False) -> str:
    """Prompt until ``validate(text)`` returns (True, '') - real-time validation."""
    while True:
        text = ask(prompt_text, allow_empty=allow_empty)
        if allow_empty and not text:
            return ""
        valid, message = validate(text)
        if valid:
            return text
        print(f"  Invalid input: {message}")


def confirm(message) -> bool:
    """Ask a yes/no question for critical operations. Default is no."""
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("\nPress Enter to continue...")


def role_label(is_admin) -> str:
    return "Administrator" if int(is_admin or 0) == 1 else "Regular user"


def print_heading(title):
    print()
    print("-" * 60)
    print(f" {title}")
    print("-" * 60)


def print_table(rows, columns, headers=None, max_width=40):
    """Print a list of dict rows as a simple aligned text table."""
    if not rows:
        print("  (no records)")
        return
    headers = headers or columns

    def cell(row, column):
        value = row.get(column)
        text = "-" if value is None else str(value)
        return text if len(text) <= max_width else text[: max_width - 3] + "..."

    table = [[cell(row, column) for column in columns] for row in rows]
    widths = [len(header) for header in headers]
    for line in table:
        for index, value in enumerate(line):
            widths[index] = max(widths[index], len(value))
    header_line = "  ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print("  " + header_line)
    print("  " + "  ".join("-" * w for w in widths))
    for line in table:
        print("  " + "  ".join(value.ljust(widths[i]) for i, value in enumerate(line)))
    print(f"  Total: {len(rows)} record(s)")


class MenuItem:
    """One selectable entry in a menu. ``action`` returns None, BACK or EXIT."""

    def __init__(self, label, action, shortcut=None):
        self.label = label
        self.action = action
        self.shortcut = shortcut


def _run_action(item):
    try:
        return item.action()
    except CancelInput:
        print("  Operation cancelled.")
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:  # the program must never crash on a single action
        log_error("menu_action", f"{item.label}: {type(exc).__name__}: {exc}")
        print("  An unexpected error occurred. The operation was not completed; "
              "details were written to logs/system.log.")
    return None


class Menu:
    """A numbered menu with optional single-letter shortcut keys."""

    RESERVED_KEYS = ("0", "b", "h")

    def __init__(self, title, items, back_label="Back to previous menu"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def show(self):
        print()
        print("=" * 60)
        print(f" {self.title}")
        print("=" * 60)
        for number, item in enumerate(self.items, start=1):
            hotkey = f"[{item.shortcut}]" if item.shortcut else ""
            print(f"  {number:>2}. {item.label:<36}{hotkey}")
        print(f"   0. {self.back_label:<36}[b]")
        print("   Type h for help and shortcut keys.")

    def run(self):
        """Loop until the user goes back (BACK) or exits the program (EXIT)."""
        while True:
            self.show()
            try:
                choice = input("Select an option: ").strip().lower()
            except EOFError:
                return EXIT
            if choice in ("0", "b"):
                return BACK
            selected = None
            for number, item in enumerate(self.items, start=1):
                if choice == str(number) or (item.shortcut and choice == item.shortcut):
                    selected = item
                    break
            if selected is not None:
                result = _run_action(selected)
                if result == EXIT:
                    return EXIT
                continue
            if choice == "h":
                print_shortcut_help()
                pause()
                continue
            print("  Invalid option. Enter a number from the list, a shortcut key, or 0 to go back.")


def print_shortcut_help():
    print_heading("SHORTCUT KEYS")
    print("  Numbers 1-N select menu items, 0 or b goes back, h shows this help.")
    print("  Each menu item may also be selected with its letter shortcut shown in [brackets].")
    print("  At any input prompt, type !cancel to abandon the current operation.")
