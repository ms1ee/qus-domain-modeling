"""Console helpers: output formatting, validated input, confirmations and menus."""
import getpass

from ui.help import show_help_menu
from utils.logger import log_error

CANCEL_TOKEN = "!"


class CancelInput(Exception):
    """Raised when the user types the cancel token while entering data."""


class MenuItem:
    """One selectable entry in a menu."""

    def __init__(self, shortcut: str, label: str, action):
        self.shortcut = shortcut.lower()
        self.label = label
        self.action = action


def print_title(title: str) -> None:
    print("\n" + "=" * 64)
    print(title.center(64))
    print("=" * 64)


def print_subtitle(text: str) -> None:
    print(f"\n--- {text} ---")


def print_success(message: str) -> None:
    print(f"[SUCCESS] {message}")


def print_error(message: str) -> None:
    print(f"[ERROR] {message}")


def print_info(message: str) -> None:
    print(f"[INFO] {message}")


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_valid(prompt: str, validate, allow_empty: bool = False) -> str:
    """Prompt until the input passes validate(). Returns "" only if allow_empty.

    Raises CancelInput if the user types '!'.
    """
    while True:
        raw = ask(f"{prompt} ['!' to cancel]: ")
        if raw == CANCEL_TOKEN:
            raise CancelInput()
        if raw == "" and allow_empty:
            return ""
        ok, err = validate(raw)
        if ok:
            return raw
        print_error(err)


def ask_optional(prompt: str, validate):
    """Prompt for a change to an existing value.

    Returns None to keep the current value, "" to clear it, or the new validated value.
    """
    while True:
        raw = ask(f"{prompt} [Enter=keep, '-'=clear, '!'=cancel]: ")
        if raw == CANCEL_TOKEN:
            raise CancelInput()
        if raw == "":
            return None
        if raw == "-":
            return ""
        ok, err = validate(raw)
        if ok:
            return raw
        print_error(err)


def ask_password(prompt: str) -> str:
    """Read a password without echo. Raises CancelInput if the user types '!'."""
    raw = getpass.getpass(prompt)
    if raw.strip() == CANCEL_TOKEN:
        raise CancelInput()
    return raw


def confirm(message: str) -> bool:
    """Ask for explicit confirmation of a critical action."""
    answer = ask(f"{message} Type 'yes' to confirm, anything else to cancel: ").lower()
    return answer == "yes"


def _truncate(text: str, width: int = 40) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


def print_table(headers, rows) -> None:
    """Print rows as an aligned text table."""
    if not rows:
        print_info("No records found.")
        return
    cells = [[_truncate("" if v is None else str(v)) for v in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in cells:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print("  ".join("-" * w for w in widths))
    for row in cells:
        print(fmt.format(*row))
    print(f"({len(rows)} record(s))")


class Menu:
    """A numbered, shortcut-enabled menu. Returns when the user selects 0."""

    def __init__(self, title: str, items: list, back_label: str = "Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def show(self) -> None:
        print_title(self.title)
        for number, item in enumerate(self.items, start=1):
            print(f"  {number:>2}. {item.label:<36}[{item.shortcut}]")
        print(f"  {0:>2}. {self.back_label:<36}[0]")
        print("   ? Help")

    def _find(self, choice: str):
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item.shortcut == choice:
                return item
        return None

    def run(self) -> None:
        while True:
            self.show()
            choice = ask("Select an option (number or shortcut): ").lower()
            if choice == "0":
                return
            if choice == "?":
                show_help_menu()
                continue
            item = self._find(choice)
            if item is None:
                print_error("Invalid option. Please try again.")
                continue
            self._execute(item)

    @staticmethod
    def _execute(item: MenuItem) -> None:
        try:
            item.action()
        except CancelInput:
            print_info("Operation cancelled.")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu_action", f"{item.label}: {exc!r}")
            print_error("An unexpected error occurred. The operation was cancelled; the system is still running.")
