"""Shared command-line helpers: multi-level menus, prompts, confirmations and tables."""
import getpass

from utils.logger import log_error

EXIT = "exit"
LOGOUT = "logout"
BACK = "back"
BACK_KEY = "b"
HELP_KEY = "?"
CANCEL_TOKEN = "/cancel"


def banner(title):
    width = 64
    print()
    print("=" * width)
    print(title.center(width))
    print("=" * width)


def ask(prompt):
    return input(prompt).strip()


def ask_valid(prompt, checker):
    """Prompt until checker(text) passes. Returns the text, or None if the user cancels."""
    while True:
        raw = ask(prompt)
        if raw.lower() == CANCEL_TOKEN:
            print("Operation cancelled.")
            return None
        ok, error = checker(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error} (type {CANCEL_TOKEN} to cancel)")


def read_password(prompt):
    try:
        return getpass.getpass(prompt)
    except Exception:
        return input(prompt)


def confirm(question):
    return ask(f"{question} [y/N]: ").lower() in ("y", "yes")


def show_result(success, message):
    print(("[SUCCESS] " if success else "[ERROR] ") + message)


def pause():
    input("Press Enter to continue...")


def print_table(headers, rows):
    if not rows:
        print("(no records)")
        return
    text_rows = [["" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = " | ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for row in text_rows:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
    print(f"({len(rows)} record(s))")


class Menu:
    """A numbered menu with shortcut letters. Actions return None, EXIT, LOGOUT or BACK."""

    def __init__(self, title, items, help_topic="general", allow_back=True, back_label="Back"):
        self.title = title
        self.items = items
        self.help_topic = help_topic
        self.allow_back = allow_back
        self.back_label = back_label

    def _show(self):
        from cli.help_text import HELP_TOPICS  # noqa: F401  (ensures help module is loaded)
        banner(self.title)
        for index, (key, label, _) in enumerate(self.items, start=1):
            print(f"  {index}. {label}  [{key}]")
        if self.allow_back:
            print(f"  {BACK_KEY}. {self.back_label}")
        print(f"  {HELP_KEY}. Help for this menu")

    def _resolve(self, choice):
        if choice.isdigit():
            number = int(choice)
            if 1 <= number <= len(self.items):
                return self.items[number - 1][2]
            return None
        for key, _, action in self.items:
            if key == choice:
                return action
        return None

    def run(self):
        from cli.help_text import show_help
        while True:
            self._show()
            choice = ask("Select an option: ").lower()
            if not choice:
                continue
            if choice == HELP_KEY:
                show_help(self.help_topic)
                continue
            if choice == BACK_KEY and self.allow_back:
                return BACK
            action = self._resolve(choice)
            if action is None:
                print("Invalid option. Enter a number or shortcut key, '?' for help"
                      + (", or 'b' to go back." if self.allow_back else "."))
                continue
            try:
                result = action()
            except (EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:
                log_error("menu", f"{type(exc).__name__}: {exc}")
                print("An unexpected error occurred and was logged. Returning to the menu.")
                continue
            if result in (EXIT, LOGOUT):
                return result
