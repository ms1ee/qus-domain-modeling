"""Console helpers: input prompts, confirmations, tables and the Menu system."""
import getpass

from utils.database import DatabaseError
from utils.logger import log_error

EXIT = "exit"
BACK_TOKEN = "/b"


class BackToPrevious(Exception):
    """Raised when the user cancels the current input (types /b)."""


def ask(label, check=None, allow_empty=False, secret=False):
    """Prompt until a valid value is entered. Type /b to cancel."""
    while True:
        prompt = f"{label}: "
        raw = getpass.getpass(prompt) if secret else input(prompt)
        value = raw if secret else raw.strip()
        if not secret and value == BACK_TOKEN:
            raise BackToPrevious()
        if secret and raw.strip() == BACK_TOKEN:
            raise BackToPrevious()
        if value.strip() == "":
            if allow_empty:
                return ""
            print("  [!] This field cannot be empty. (type /b to cancel)")
            continue
        if check is not None:
            ok, err = check(value)
            if not ok:
                print(f"  [!] {err}")
                continue
        return value


def confirm(question):
    """Ask a yes/no question. Default is no."""
    while True:
        answer = input(f"{question} [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("  Please answer 'y' or 'n'.")


def print_header(title):
    print()
    print("=" * 64)
    print(f"  {title}")
    print("-" * 64)


def pause():
    input("Press Enter to continue...")


def print_table(rows, columns):
    if not rows:
        print("  (no records)")
        return
    widths = {c: len(c) for c in columns}
    cells = []
    for row in rows:
        line = {}
        for col in columns:
            value = row.get(col)
            text = "" if value is None else str(value)
            if len(text) > 30:
                text = text[:27] + "..."
            line[col] = text
            widths[col] = max(widths[col], len(text))
        cells.append(line)
    print("  " + "  ".join(col.ljust(widths[col]) for col in columns))
    print("  " + "  ".join("-" * widths[col] for col in columns))
    for line in cells:
        print("  " + "  ".join(line[col].ljust(widths[col]) for col in columns))


def print_shortcut_help():
    print("\n  Shortcut keys: enter the number or the letter shown in brackets.")
    print("  '0' or 'back' returns to the previous menu. '?' shows this hint.")
    print("  While typing a value, '/b' cancels the current operation.\n")


class Menu:
    """A numbered menu with shortcut letters. Handlers are zero-argument callables."""

    def __init__(self, title, items):
        self.title = title
        self.items = items  # list of (shortcut, label, handler)

    def _match(self, choice):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item[0] == choice:
                return item
        return None

    def run(self):
        """Run the menu loop. Returns EXIT if a handler requested program exit, else None."""
        while True:
            print_header(self.title)
            for index, (shortcut, label, _) in enumerate(self.items, start=1):
                print(f"  {index}. {label:<34} [{shortcut}]")
            print("  0. Back / return                      [0]")
            choice = input("Select an option: ").strip().lower()
            if choice in ("0", "back"):
                return None
            if choice == "?":
                print_shortcut_help()
                continue
            entry = self._match(choice)
            if entry is None:
                print("  [!] Invalid option. Enter a listed number or shortcut letter (? for help).")
                continue
            try:
                result = entry[2]()
            except BackToPrevious:
                continue
            except DatabaseError as exc:
                print(f"  [!] {exc}")
                continue
            except (KeyboardInterrupt, EOFError):
                raise
            except Exception as exc:  # noqa: BLE001 - keep the program running
                log_error("menu", f"{self.title}: {exc}")
                print("  [!] An unexpected error occurred. It has been recorded in the system log.")
                continue
            if result == EXIT:
                return EXIT
