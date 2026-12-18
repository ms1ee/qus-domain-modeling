"""Console helpers: menus, prompts, confirmations and formatted output."""

import getpass

from utils.logger import log_error

CANCEL_TOKEN = "/cancel"
BACK_TOKENS = ("0", "back")
LINE = "=" * 64
SUB = "-" * 64


class MenuItem:
    def __init__(self, shortcut, label, action):
        self.shortcut = shortcut
        self.label = label
        self.action = action


def print_ok(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_result(ok, message):
    if ok:
        print_ok(message)
    else:
        print_error(message)


def print_section(title):
    print()
    print(SUB)
    print(f" {title}")
    print(SUB)


def print_table(rows, columns):
    """Print rows (dicts) as a text table. columns: list of (key, header, width)."""
    if not rows:
        print("  (no records)")
        return
    header = " | ".join(f"{title:<{width}}" for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "" if value is None else str(value)
            if len(text) > width:
                text = text[: width - 1] + "~"
            cells.append(f"{text:<{width}}")
        print("  " + " | ".join(cells))


def run_action(action):
    """Run a menu action; keep the program alive on unexpected errors."""
    try:
        return action()
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:
        log_error("ui_action", repr(exc))
        print_error("An unexpected error occurred. The operation was cancelled; the system is still running.")
        return None


class Menu:
    """A numbered/shortcut menu. run() returns when the user goes back or an action returns 'exit'."""

    def __init__(self, title, items, back_label="Back"):
        self.title = title
        self.items = items
        self.back_label = back_label

    def _render(self):
        print()
        print(LINE)
        print(f" {self.title}")
        print(LINE)
        for index, item in enumerate(self.items, start=1):
            print(f"  [{index}] {item.label}  (shortcut: {item.shortcut})")
        print(f"  [0] {self.back_label}  (shortcut: 0 or back)")
        print(SUB)
        print("Enter an option number or shortcut key. Type 'h' for help.")

    def _find(self, choice):
        for index, item in enumerate(self.items, start=1):
            if choice == str(index) or choice == item.shortcut:
                return item
        return None

    def run(self):
        while True:
            self._render()
            choice = input("Select: ").strip().lower()
            if choice in BACK_TOKENS:
                return None
            item = self._find(choice)
            if item is not None:
                result = run_action(item.action)
                if result == "exit":
                    return "exit"
                continue
            if choice == "h":
                from ui.help_menu import show_help_menu

                show_help_menu()
                continue
            if choice:
                print_error(f"'{choice[:20]}' is not a valid option. Please try again.")


def ask(prompt, check=None, required=True, allow_cancel=True, max_length=200):
    """Prompt until valid input. Returns the stripped text, '' for skipped optional input, or None if cancelled."""
    hint = f" [{CANCEL_TOKEN} to cancel]" if allow_cancel else ""
    while True:
        text = input(f"{prompt}{hint}: ").strip()
        if allow_cancel and text.lower() == CANCEL_TOKEN:
            return None
        if not text:
            if not required:
                return ""
            print("  [ERROR] This field cannot be empty.")
            continue
        if len(text) > max_length:
            print(f"  [ERROR] Input is too long (max {max_length} characters).")
            continue
        if check is not None:
            valid, error = check(text)
            if not valid:
                print(f"  [ERROR] {error}")
                continue
        return text


def ask_fields(specs):
    """Ask several fields. specs: list of (key, prompt, check, required). Returns dict or None if cancelled."""
    result = {}
    for key, prompt, check, required in specs:
        value = ask(prompt, check=check, required=required)
        if value is None:
            return None
        result[key] = value
    return result


def ask_password(prompt="Password"):
    """Read a password without echoing it when the terminal supports it."""
    try:
        return getpass.getpass(f"{prompt}: ")
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception:
        return input(f"{prompt}: ")


def confirm(message):
    """Ask for explicit confirmation of a critical action."""
    answer = input(f"{message} Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("\nPress Enter to continue...")
