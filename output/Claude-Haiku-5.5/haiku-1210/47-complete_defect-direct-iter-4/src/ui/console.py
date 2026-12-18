"""Shared console helpers: prompts, validation loops, tables and multi-level menus."""
from config import settings

EXIT_APP = "__exit_app__"
BACK_KEYS = ("0", "back")
HELP_KEYS = ("?", "help")
CANCEL_KEY = "!cancel"
LINE_WIDTH = 64


def print_banner(title):
    print()
    print("=" * LINE_WIDTH)
    print(title.center(LINE_WIDTH))
    print("=" * LINE_WIDTH)


def print_section(title):
    print(f"\n--- {title} ---")


def print_message(success, message):
    print(f"[OK] {message}" if success else f"[ERROR] {message}")


def ask(prompt_text=""):
    """Read one line. Returns the stripped text, or None if it is too long."""
    value = input(prompt_text).strip()
    if len(value) > settings.MAX_INPUT_LENGTH:
        print(f"[!] Input is too long (max {settings.MAX_INPUT_LENGTH} characters).")
        return None
    return value


def ask_validated(label, check, optional=False):
    """Prompt until check(value) passes.

    Returns the accepted string, "" for a skipped optional field,
    or None when the user types !cancel.
    """
    hint = " (optional, Enter to skip)" if optional else ""
    while True:
        value = ask(f"{label}{hint}: ")
        if value is None:
            continue
        if value.lower() == CANCEL_KEY:
            return None
        if value == "" and optional:
            return ""
        ok, message = check(value)
        if ok:
            return value
        print(f"[!] {message} Try again or type {CANCEL_KEY}.")


def confirm(message):
    """Ask a yes/no question. Default is no."""
    while True:
        answer = ask(f"{message} [y/N]: ")
        if answer is None:
            continue
        answer = answer.lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("[!] Please answer y or n.")


def wait_for_enter():
    input("\nPress Enter to continue...")


def print_table(rows, columns, headers=None):
    headers = headers or columns
    if not rows:
        print("(no records)")
        return
    table = []
    for row in rows:
        cells = []
        for column in columns:
            value = row.get(column)
            cells.append("-" if value is None or value == "" else str(value))
        table.append(cells)
    widths = [len(str(header)) for header in headers]
    for cells in table:
        for index, cell in enumerate(cells):
            widths[index] = max(widths[index], len(cell))
    fmt = "  ".join(f"{{:<{width}}}" for width in widths)
    print(fmt.format(*headers))
    print("  ".join("-" * width for width in widths))
    for cells in table:
        print(fmt.format(*cells))
    print(f"({len(table)} record(s))")


class MenuItem:
    def __init__(self, label, action, shortcut=None):
        self.label = label
        self.action = action
        self.shortcut = shortcut


class Menu:
    """A numbered menu with shortcut keys.

    run() returns None when the user goes back, or EXIT_APP when the
    whole program should exit.
    """

    def __init__(self, title, items, back_label="Back", allow_back=True):
        self.title = title
        self.items = items
        self.back_label = back_label
        self.allow_back = allow_back

    def _print_options(self):
        print_banner(self.title)
        for index, item in enumerate(self.items, start=1):
            shortcut = f" ({item.shortcut})" if item.shortcut else ""
            print(f"  [{index}] {item.label}{shortcut}")
        if self.allow_back:
            print(f"  [0] {self.back_label}")
        print("  Type '?' for help.")

    def run(self):
        while True:
            self._print_options()
            raw = ask("Select an option: ")
            if raw is None or raw == "":
                continue
            key = raw.lower()
            if key in HELP_KEYS:
                from ui.help_screen import show_help
                show_help()
                continue
            if key in BACK_KEYS and self.allow_back:
                return None
            chosen = None
            for index, item in enumerate(self.items, start=1):
                if key == str(index) or (item.shortcut and key == item.shortcut):
                    chosen = item
                    break
            if chosen is None:
                print("[!] Invalid option. Please choose from the menu.")
                continue
            result = chosen.action()
            if result == EXIT_APP:
                return EXIT_APP
