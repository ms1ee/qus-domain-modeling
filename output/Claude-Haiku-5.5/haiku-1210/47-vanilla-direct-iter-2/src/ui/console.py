"""Reusable console helpers: prompts, validation loops, confirmation, tables and menus."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "/cancel"
MAX_CELL_WIDTH = 40


def print_title(text):
    line = "=" * 64
    print(f"\n{line}\n {text}\n{line}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def read_line(prompt):
    return input(prompt).strip()


def ask(prompt, optional=False):
    """Ask for free text. Returns None if the user cancels with /cancel."""
    while True:
        value = read_line(prompt)
        if value.lower() == CANCEL_TOKEN:
            return None
        if value or optional:
            return value
        print_error("Input cannot be empty. Type /cancel to abort.")


def ask_valid(prompt, validate, optional=False):
    """Ask repeatedly until the value passes validate(value) -> (bool, error)."""
    while True:
        value = read_line(prompt)
        if value.lower() == CANCEL_TOKEN:
            return None
        if optional and not value:
            return ""
        valid, error = validate(value)
        if valid:
            return value
        print_error(error)


def ask_password(prompt, validate, confirm=True):
    """Ask for a password (hidden input) until it passes validation. Returns None on cancel."""
    while True:
        value = getpass.getpass(prompt)
        if value.strip().lower() == CANCEL_TOKEN:
            return None
        valid, error = validate(value)
        if not valid:
            print_error(error)
            continue
        if confirm:
            again = getpass.getpass("Confirm password: ")
            if again != value:
                print_error("Passwords do not match. Try again.")
                continue
        return value


def confirm(message):
    answer = read_line(f"{message} Type 'yes' to confirm, anything else to cancel: ").lower()
    return answer in ("y", "yes")


def pause():
    read_line("\nPress Enter to continue...")


def _truncate(value, width=MAX_CELL_WIDTH):
    text = "" if value is None else str(value)
    return text if len(text) <= width else text[: width - 3] + "..."


def print_table(rows, columns, headers=None):
    if not rows:
        print("(no records)")
        return
    headers = headers or columns
    cells = [[_truncate(row.get(column)) for column in columns] for row in rows]
    widths = [len(header) for header in headers]
    for cell_row in cells:
        widths = [max(width, len(value)) for width, value in zip(widths, cell_row)]
    header_line = " | ".join(header.ljust(width) for header, width in zip(headers, widths))
    print(header_line)
    print("-" * len(header_line))
    for cell_row in cells:
        print(" | ".join(value.ljust(width) for value, width in zip(cell_row, widths)))


class MenuItem:
    def __init__(self, number, shortcut, label, handler):
        self.number = str(number)
        self.shortcut = str(shortcut).lower()
        self.label = label
        self.handler = handler


class Menu:
    """A command menu. Handlers may return "logout" or "exit" to close the menu chain."""

    SIGNALS = ("logout", "exit")

    def __init__(self, title, items, help_text=""):
        self.title = title
        self.items = items
        self.help_text = help_text

    def _has_zero(self):
        return any(item.number == "0" for item in self.items)

    def _find(self, choice):
        for item in self.items:
            if choice == item.number or choice == item.shortcut:
                return item
        return None

    def show(self):
        print_title(self.title)
        for item in self.items:
            print(f"  [{item.number}] {item.label}  (shortcut: {item.shortcut.upper()})")
        if not self._has_zero():
            print("  [0] Back to previous menu")
        print("  [?] Help")

    def run(self):
        while True:
            self.show()
            choice = read_line("Select an option: ").lower()
            if choice in ("?", "help"):
                print(self.help_text or "No help is available for this menu.")
                pause()
                continue
            item = self._find(choice)
            if item is None:
                if choice in ("0", "back") and not self._has_zero():
                    return None
                print_error("Invalid option. Enter a number, a shortcut key, or ? for help.")
                continue
            try:
                signal = item.handler()
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:
                log_error("menu", f"{self.title}: {exc}")
                print_error("An unexpected error occurred. The operation was cancelled.")
                signal = None
            if signal in self.SIGNALS:
                return signal
