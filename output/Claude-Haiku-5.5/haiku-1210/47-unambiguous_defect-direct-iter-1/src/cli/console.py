"""Shared command-line helpers: prompts, tables, confirmations and menus."""
import getpass

from services.auth_service import auth_service
from utils.logger import log_error
from utils.validators import validator

CANCEL_WORD = "/cancel"
WIDTH = 64


class SessionExit(Exception):
    """Raised when the user asks to exit the whole program."""


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt."""


def read(prompt=""):
    """Read a line of input. Raises SessionExit on EOF/Ctrl-C and CancelInput for /cancel."""
    try:
        value = input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionExit()
    value = value.strip()
    if value.lower() == CANCEL_WORD:
        raise CancelInput()
    return value


def read_password(prompt="Password: "):
    """Read a password without echoing it."""
    try:
        value = getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionExit()
    if value.strip().lower() == CANCEL_WORD:
        raise CancelInput()
    return value


def pause():
    try:
        input("\nPress Enter to continue...")
    except (EOFError, KeyboardInterrupt):
        print()
        raise SessionExit()


def confirm(message):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    answer = read(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print()
    print("=" * WIDTH)
    print(f" {title}")
    print("=" * WIDTH)


def print_table(rows, columns, max_width=28):
    """Print rows as a text table. columns is a list of (key, label) pairs."""
    if not rows:
        print("  No records found.")
        return

    def cell(row, key):
        value = row.get(key)
        text = "-" if value is None or value == "" else str(value)
        text = text.replace("\n", " ")
        return text if len(text) <= max_width else text[:max_width - 3] + "..."

    widths = []
    for key, label in columns:
        width = len(label)
        for row in rows:
            width = max(width, len(cell(row, key)))
        widths.append(width)
    print("  " + " | ".join(label.ljust(width) for (_, label), width in zip(columns, widths)))
    print("  " + "-+-".join("-" * width for width in widths))
    for row in rows:
        print("  " + " | ".join(cell(row, key).ljust(width) for (key, _), width in zip(columns, widths)))
    print(f"  Total: {len(rows)} record(s)")


def prompt_valid(prompt, validate_fn, optional=False):
    """Prompt until the input passes validate_fn. Optional empty input returns None."""
    while True:
        value = read(prompt)
        if value == "" and optional:
            return None
        ok, message = validate_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {message} (type {CANCEL_WORD} to abort)")


def prompt_new_password():
    """Prompt for a new password twice and validate it."""
    while True:
        password = read_password("New password (6-20 characters, no spaces): ")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {message}")
            continue
        repeated = read_password("Confirm password: ")
        if repeated != password:
            print("  Passwords do not match. Please try again.")
            continue
        return password


def prompt_update(label, current, validate_fn, allow_clear=True):
    """Prompt for an updated value. Enter keeps the current value ('-' clears when allowed)."""
    shown = "-" if current in (None, "") else current
    hint = "Enter=keep" + (", '-'=clear" if allow_clear else "")
    while True:
        value = read(f"{label} [{shown}] ({hint}): ")
        if value == "":
            return None
        if value == "-" and allow_clear:
            return ""
        ok, message = validate_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def require_admin():
    """Return True when the logged-in user is an administrator; otherwise print a denial."""
    user = auth_service.current_user
    if user is None or user.get("IsAdmin") != 1:
        print("  Access denied: administrator privileges are required.")
        return False
    return True


def current_student_id():
    user = auth_service.current_user
    return user["StudentId"] if user else None


class Menu:
    """A numbered menu with shortcut letters, back/exit navigation and help."""

    def __init__(self, title, items, root=False, help_text=""):
        # items: list of (label, handler, shortcut_letter_or_None)
        self.title = title
        self.items = items
        self.root = root
        self.help_text = help_text

    def show(self):
        print_header(self.title)
        for index, (label, _handler, shortcut) in enumerate(self.items, start=1):
            hint = f"  [{shortcut}]" if shortcut else ""
            print(f"  {index}. {label}{hint}")
        print("  0. " + ("Exit system" if self.root else "Back to previous menu"))
        if self.help_text:
            print("  ?. Help for this menu")

    def _find(self, choice):
        if choice.isdigit():
            index = int(choice) - 1
            return self.items[index] if 0 <= index < len(self.items) else None
        for item in self.items:
            if item[2] and item[2].lower() == choice:
                return item
        return None

    def run(self):
        while True:
            self.show()
            try:
                choice = read("Select an option: ").lower()
            except CancelInput:
                continue
            if choice in ("0", "back"):
                if self.root:
                    raise SessionExit()
                return
            if choice == "?":
                if self.help_text:
                    print(self.help_text)
                    pause()
                continue
            item = self._find(choice)
            if item is None:
                print("  Invalid option. Please try again.")
                continue
            try:
                item[1]()
            except SessionExit:
                raise
            except CancelInput:
                print("  Operation cancelled.")
            except Exception as exc:  # the program must keep running
                log_error("menu", f"{self.title}: {exc}")
                print("  An unexpected error occurred. The system is still running; please try again.")
