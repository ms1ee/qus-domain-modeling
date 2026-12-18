"""Console helpers: prompts with validation, tables, confirmations and a multi-level menu."""

import getpass

from utils.logger import log_error

CANCEL_WORD = "/cancel"
EXIT = "__exit__"


def ask(prompt, validate=None, optional=False, secret=False):
    """Prompt until valid input is entered. Returns None if the user cancels."""
    while True:
        try:
            raw = getpass.getpass(f"{prompt}: ") if secret else input(f"{prompt}: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if secret:
            value = raw
        else:
            value = raw.strip()
            if value.lower() == CANCEL_WORD:
                return None
        if value == "":
            if optional:
                return ""
            print("  Input cannot be empty. (type /cancel to abort)")
            continue
        if validate is None:
            return value
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (type {CANCEL_WORD} to cancel)")


def confirm(question) -> bool:
    """Ask a yes/no question. Only 'y' or 'yes' confirms."""
    answer = ask(f"{question} (y/n)", optional=True)
    return answer is not None and answer.lower() in ("y", "yes")


def pause() -> None:
    try:
        input("Press Enter to continue...")
    except (EOFError, KeyboardInterrupt):
        print()


def print_header(title: str) -> None:
    print()
    print(f"--- {title} ---")


def _cell(value) -> str:
    return "" if value is None else str(value)


def print_table(rows, columns) -> None:
    """Print dict rows as an aligned table. columns is a list of (key, label)."""
    if not rows:
        print("  (no records)")
        return
    headers = [label for _, label in columns]
    body = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [len(header) for header in headers]
    for line in body:
        for index, cell in enumerate(line):
            widths[index] = max(widths[index], min(len(cell), 40))
    fmt = "  " + " | ".join(f"{{:<{width}}}" for width in widths)
    print(fmt.format(*headers))
    print("  " + "-+-".join("-" * width for width in widths))
    for line in body:
        print(fmt.format(*[cell[:width] for cell, width in zip(line, widths)]))


class MenuItem:
    def __init__(self, label, handler, shortcut=None):
        self.label = label
        self.handler = handler
        self.shortcut = shortcut


class Menu:
    """A numbered menu with shortcut keys. run() returns None (back) or EXIT."""

    def __init__(self, title, items, allow_back=True, help_callback=None):
        self.title = title
        self.items = items
        self.allow_back = allow_back
        self.help_callback = help_callback

    def _render(self) -> None:
        print()
        print("=" * 60)
        print(f"  {self.title}")
        print("=" * 60)
        for index, item in enumerate(self.items, 1):
            shortcut = f"[{item.shortcut}]" if item.shortcut else ""
            print(f"  {index}. {item.label:<32} {shortcut}")
        if self.allow_back:
            print("  0. Back to previous menu        [0 or q]")
        if self.help_callback:
            print("  h. Help                         [h]")
        print("-" * 60)

    def _find(self, choice: str):
        if choice.isdigit():
            number = int(choice)
            if 1 <= number <= len(self.items):
                return self.items[number - 1]
            return None
        for item in self.items:
            if item.shortcut and item.shortcut == choice:
                return item
        return None

    def run(self):
        while True:
            self._render()
            try:
                choice = input("Select an option: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                return EXIT
            if not choice:
                continue
            if self.allow_back and choice in ("0", "q"):
                return None
            if self.help_callback and choice == "h":
                self.help_callback()
                continue
            item = self._find(choice)
            if item is None:
                print("  Invalid option. Enter a number or a shortcut key shown in brackets.")
                continue
            try:
                result = item.handler()
            except Exception as exc:  # keep the program running on unexpected errors
                log_error("MENU", f"{item.label}: {exc}")
                print("  An unexpected error occurred. The operation was cancelled; the program continues.")
                continue
            if result == EXIT:
                return EXIT
