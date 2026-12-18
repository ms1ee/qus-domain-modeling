"""Shared console helpers: prompts, validated input, menus, tables and confirmations."""
import getpass

from utils.logger import log_error


class CancelAction(Exception):
    """Raised when the user types 'cancel' at a prompt; the current action is abandoned."""


class MenuExit(Exception):
    """Raised when input is closed or interrupted; the program should exit."""


def read_input(prompt_text):
    try:
        value = input(prompt_text)
    except (EOFError, KeyboardInterrupt):
        raise MenuExit()
    return value.strip()


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def report_result(ok, message):
    print(f"\n[SUCCESS] {message}" if ok else f"\n[FAILED] {message}")


def pause():
    read_input("\nPress Enter to continue...")


def confirm(message):
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def ask(label, validator_fn=None, required=True):
    """Prompt until a valid value is entered. Typing 'cancel' aborts the action."""
    while True:
        raw = read_input(f"{label}: ")
        if raw.lower() == "cancel":
            raise CancelAction()
        if not raw:
            if required:
                print("This field is required.")
                continue
            return ""
        if validator_fn is not None:
            ok, error = validator_fn(raw)
            if not ok:
                print(f"Invalid input: {error}")
                continue
        return raw


def ask_password(label, validator_fn=None):
    """Prompt for a password without echo (falls back to plain input when unavailable)."""
    while True:
        try:
            raw = getpass.getpass(f"{label}: ")
        except (EOFError, KeyboardInterrupt):
            raise MenuExit()
        if not raw:
            print("Password cannot be empty.")
            continue
        if validator_fn is not None:
            ok, error = validator_fn(raw)
            if not ok:
                print(f"Invalid input: {error}")
                continue
        return raw


def ask_keep(label, current, validator_fn=None):
    """Prompt for a new value; pressing Enter keeps the current value (returns None)."""
    shown = "-" if current in (None, "") else current
    while True:
        raw = read_input(f"{label} [{shown}] (Enter to keep): ")
        if raw.lower() == "cancel":
            raise CancelAction()
        if raw == "":
            return None
        if validator_fn is None:
            return raw
        ok, error = validator_fn(raw)
        if ok:
            return raw
        print(f"Invalid input: {error}")


def _cell(value, width):
    text = "-" if value is None or value == "" else str(value)
    if len(text) > width:
        text = text[: width - 3] + "..."
    return text


def print_table(rows, columns):
    """Print rows as an aligned text table. columns is a list of (key, title)."""
    if not rows:
        print("  (no records)")
        return
    headers = [title for _, title in columns]
    cells = [[str(_cell(row.get(key), 40)) for key, _ in columns] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        longest = max([len(header)] + [len(line[index]) for line in cells])
        widths.append(min(longest, 40))
    header_line = " | ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for line in cells:
        print(" | ".join(_cell(line[i], widths[i]).ljust(widths[i]) for i in range(len(headers))))


class MenuItem:
    def __init__(self, key, shortcut, label, action):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


class Menu:
    """A numbered menu with single-letter shortcut keys and a back/exit option."""

    def __init__(self, title, items, back_label="Back to previous menu", back_shortcut="b",
                 help_callback=None):
        self.title = title
        self.items = items
        self.back_label = back_label
        self.back_shortcut = back_shortcut
        self.help_callback = help_callback

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut.lower():
                return item
        return None

    def _invoke(self, action):
        try:
            action()
        except CancelAction:
            print("\nAction cancelled. Returning to the menu.")
        except MenuExit:
            raise
        except Exception as exc:  # the program must keep running
            log_error("menu_action", f"{type(exc).__name__}: {exc}")
            print("\nAn unexpected error occurred. The details were logged. Returning to the menu.")

    def run(self):
        while True:
            print_header(self.title)
            for item in self.items:
                print(f"  [{item.key}] {item.label:<40} (shortcut: {item.shortcut})")
            print(f"  [0] {self.back_label:<40} (shortcut: {self.back_shortcut})")
            if self.help_callback is not None:
                print(f"  [?] {'Help':<40} (shortcut: ?)")
            choice = read_input("\nSelect an option: ").lower()
            if choice in ("0", self.back_shortcut.lower()):
                return
            if choice == "?" and self.help_callback is not None:
                self._invoke(self.help_callback)
                continue
            item = self._find(choice)
            if item is None:
                print("Invalid option. Please choose one of the listed options.")
                continue
            self._invoke(item.action)
