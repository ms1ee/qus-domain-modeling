"""Console helpers: prompts, tables, confirmation and the generic Menu class."""

import getpass

from cli.help_text import show_help
from services.auth_service import auth_service

BACK = "back"


class ExitProgram(Exception):
    """Raised to terminate the whole application cleanly."""


def ask(prompt):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask_password(prompt="Password: "):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    except Exception:
        return ask(prompt)


def ask_text(prompt, validate=None, allow_empty=False, allow_cancel=True):
    """Prompt until a valid value is entered.

    Returns None if the user types 'cancel' (when allowed), otherwise the stripped text.
    An empty answer is returned as "" when allow_empty is True.
    """
    while True:
        value = ask(prompt).strip()
        if allow_cancel and value.lower() == "cancel":
            return None
        if value == "":
            if allow_empty:
                return ""
            print("Input error: this field cannot be empty.")
            continue
        if validate is not None:
            ok, message = validate(value)
            if not ok:
                print(f"Input error: {message}")
                continue
        return value


def optional(validate):
    """Wrap a validator so that an empty value is accepted."""
    def wrapper(value):
        if value == "":
            return True, ""
        return validate(value)
    return wrapper


def confirm(message):
    answer = ask(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def print_table(rows, columns):
    """columns: list of (key, header, width)."""
    if not rows:
        print("(no records)")
        return
    header = " | ".join(str(h).ljust(w) for _, h, w in columns)
    print(header)
    print("-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = "" if row.get(key) is None else str(row.get(key))
            if len(value) > width:
                value = value[: max(width - 1, 1)] + "~"
            cells.append(value.ljust(width))
        print(" | ".join(cells))
    print(f"Total: {len(rows)} record(s)")


def pause():
    ask("\nPress Enter to continue...")


class MenuOption:
    def __init__(self, key, shortcut, label, handler):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.handler = handler


class Menu:
    """A menu level. Handlers may return BACK to close this menu."""

    def __init__(self, title, options, root=False, access=None):
        self.title = title
        self.options = options
        self.root = root
        self.access = access  # None, "user" (logged in) or "admin"

    def _access_granted(self):
        if self.access is None:
            return True
        if not auth_service.is_logged_in():
            return False
        if self.access == "admin" and not auth_service.is_admin():
            print("Permission denied: this menu requires administrator rights.")
            return False
        return True

    def render(self):
        print_title(self.title)
        for option in self.options:
            shortcut = f" [{option.shortcut}]" if option.shortcut else ""
            print(f"  {option.key}. {option.label}{shortcut}")
        print("  h. Help")
        print("  0. Exit system" if self.root else "  0. Back to previous menu")
        print("  q. Quit program")

    def run(self):
        while True:
            if not self._access_granted():
                return
            self.render()
            choice = ask("Select an option: ").strip().lower()
            if choice == "":
                continue
            if choice in ("0", "b"):
                if self.root:
                    if confirm("Exit the system?"):
                        raise ExitProgram()
                    continue
                return
            if choice == "h":
                show_help()
                pause()
                continue
            if choice == "q":
                if confirm("Quit the program?"):
                    raise ExitProgram()
                continue
            for option in self.options:
                if choice in (option.key, option.shortcut):
                    result = option.handler()
                    if result == BACK:
                        return
                    break
            else:
                print("Invalid option. Enter a number, a shortcut key, h for help or 0 to go back.")
