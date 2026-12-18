"""Console helpers: input handling, validated prompts, tables and menus."""
import getpass

from utils.database import DatabaseError
from utils.logger import log_error

CANCEL_TOKEN = "/cancel"


class ExitApplication(Exception):
    """Raised to terminate the program."""


class OperationCancelled(Exception):
    """Raised when the user aborts an input prompt."""


def read_input(prompt=""):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def read_secret(prompt=""):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def ask_text(prompt, validate_fn=None, allow_empty=False, secret=False):
    """Prompt until a valid value is entered. Returns None only when allow_empty and blank."""
    while True:
        full_prompt = f"{prompt} (or {CANCEL_TOKEN} to abort): "
        raw = read_secret(full_prompt) if secret else read_input(full_prompt)
        if raw.strip() == CANCEL_TOKEN:
            raise OperationCancelled()
        text = raw if secret else raw.strip()
        if not text:
            if allow_empty:
                return None
            print("  Error: input cannot be empty.")
            continue
        if validate_fn is not None:
            ok, msg = validate_fn(text)
            if not ok:
                print(f"  Error: {msg}")
                continue
        return text


def confirm(message):
    """Ask a yes/no question. Default is no."""
    while True:
        answer = read_input(f"{message} [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("  Please answer 'y' or 'n'.")


def _clip(text, limit=40):
    return text if len(text) <= limit else text[: limit - 3] + "..."


def print_table(headers, rows):
    """Print rows as an aligned text table."""
    if not rows:
        print("  (no records)")
        return
    count = len(headers)
    table = []
    for row in rows:
        cells = (list(row) + [""] * count)[:count]
        table.append([_clip("" if c is None else str(c)) for c in cells])
    widths = [len(h) for h in headers]
    for cells in table:
        for i, cell in enumerate(cells):
            widths[i] = max(widths[i], len(cell))
    fmt = "  " + "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print("  " + "  ".join("-" * w for w in widths))
    for cells in table:
        print(fmt.format(*cells))


class MenuItem:
    """One selectable entry in a menu."""

    def __init__(self, key, label, action, shortcut=None, pause=True):
        self.key = key
        self.label = label
        self.action = action
        self.shortcut = shortcut
        self.pause = pause


class Menu:
    """A command menu. Supports numeric keys, letter shortcuts, help and back navigation."""

    def __init__(self, title, items, help_text="", is_root=False, stop_when=None):
        self.title = title
        self.items = items
        self.help_text = help_text
        self.is_root = is_root
        self.stop_when = stop_when

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or (item.shortcut and choice == item.shortcut):
                return item
        return None

    def _render(self):
        print()
        print("=" * 64)
        print(f" {self.title}")
        print("=" * 64)
        for item in self.items:
            shortcut = f"  (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{shortcut}")
        print("  [h] Help")
        print("  [0] " + ("Exit system" if self.is_root else "Back to previous menu"))

    def run(self):
        while True:
            if self.stop_when is not None and self.stop_when():
                return
            self._render()
            choice = read_input("Select an option: ").strip().lower()
            if not choice:
                continue
            if choice == "0":
                return
            if choice == "h":
                print(self.help_text or "No help is available for this menu.")
                continue
            item = self._find(choice)
            if item is None:
                print("  Invalid option. Enter a number, a shortcut key, 'h' for help or '0' to go back.")
                continue
            try:
                result = item.action()
            except OperationCancelled:
                print("  Operation cancelled.")
            except ExitApplication:
                raise
            except DatabaseError as exc:
                print(f"  {exc}")
            except Exception as exc:  # keep the program running on unexpected errors
                log_error("MENU", f"{type(exc).__name__}: {exc}")
                print("  An unexpected error occurred. The operation was cancelled; details were logged.")
            else:
                if result is True:
                    return
                if self.stop_when is not None and self.stop_when():
                    return
            if item.pause:
                read_input("\n  Press Enter to continue...")
