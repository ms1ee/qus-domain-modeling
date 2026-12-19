"""Console utilities: validated prompts, confirmations, tables and menus."""
import getpass
from collections import namedtuple

from utils.logger import log_error

EXIT = "exit"
CANCEL_TOKEN = "/b"

MenuItem = namedtuple("MenuItem", ["key", "shortcut", "label", "handler"])


def read(prompt=""):
    """Read a stripped line; exit cleanly on end-of-input or Ctrl+C."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def ask(label, validate=None, optional=False):
    """Prompt until valid input. Returns text, "" for a skipped optional field, or None if cancelled."""
    while True:
        value = read(f"{label} [{CANCEL_TOKEN} to cancel]: ")
        if value.lower() == CANCEL_TOKEN:
            return None
        if value == "":
            if optional:
                return ""
            print("  ! This field cannot be empty.")
            continue
        if validate is not None:
            ok, error = validate(value)
            if not ok:
                print(f"  ! {error}")
                continue
        return value


def ask_password(label="Password", validate=None, optional=False):
    """Prompt for a hidden password. Returns the password, "" (optional skip) or None (cancel)."""
    while True:
        try:
            value = getpass.getpass(f"{label} [{CANCEL_TOKEN} to cancel]: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise SystemExit(0)
        if value.strip().lower() == CANCEL_TOKEN:
            return None
        if value == "":
            if optional:
                return ""
            print("  ! Password cannot be empty.")
            continue
        if validate is not None:
            ok, error = validate(value)
            if not ok:
                print(f"  ! {error}")
                continue
        return value


def collect(specs):
    """Collect several fields. specs: (key, label, validator_or_None, optional).
    Returns a dict, or None if the user cancelled."""
    values = {}
    for key, label, validate, optional in specs:
        value = ask(label, validate, optional)
        if value is None:
            print("  Operation cancelled.")
            return None
        values[key] = value
    return values


def confirm(question):
    """Ask a yes/no question; only 'y' or 'yes' confirms."""
    return read(f"{question} [y/N]: ").lower() in ("y", "yes")


def pause():
    read("Press Enter to continue...")


def report(result):
    """Print a (success, message) result."""
    ok, message = result
    print(("  [OK] " if ok else "  [ERROR] ") + str(message))


def _text(value):
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def print_table(rows, columns):
    """Print dict rows as a table. columns is a list of (key, title)."""
    if not rows:
        print("  (no records)")
        return
    cells = [[_text(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, (_, title) in enumerate(columns):
        widths.append(max([len(title)] + [len(line[index]) for line in cells]))
    header = " | ".join(title.ljust(widths[i]) for i, (_, title) in enumerate(columns))
    print("  " + header)
    print("  " + "-" * len(header))
    for line in cells:
        print("  " + " | ".join(line[i].ljust(widths[i]) for i in range(len(columns))))


class Menu:
    """A command menu supporting numeric keys, shortcut letters, '?' for help and '0' to go back."""

    def __init__(self, title, items, back_label="Back", help_text=None):
        self.title = title
        self.items = items
        self.back_label = back_label
        self.help_text = help_text

    def _render(self):
        print()
        print("=" * 64)
        print(f" {self.title}")
        print("=" * 64)
        for item in self.items:
            print(f"  [{item.key}] {item.label:<42} (shortcut: {item.shortcut})")
        if self.back_label:
            print(f"  [0] {self.back_label}")
        print("  [?] Help")

    def run(self):
        """Run the menu loop. Returns EXIT to terminate the whole program, else None."""
        while True:
            self._render()
            choice = read("Select an option: ").lower()
            if choice == "":
                continue
            if choice == "?":
                print(self.help_text or "No help is available for this menu.")
                continue
            item = next((i for i in self.items if choice in (i.key, i.shortcut)), None)
            if item is None:
                if choice == "0" and self.back_label:
                    return None
                print("  ! Invalid option. Please try again.")
                continue
            try:
                result = item.handler()
            except Exception as exc:  # keep the program running on unexpected errors
                log_error(f"menu:{self.title}", repr(exc))
                print("  ! An unexpected error occurred. The operation was cancelled.")
                continue
            if result == EXIT:
                return EXIT
