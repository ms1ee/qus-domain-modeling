"""Console helpers: validated prompts, confirmations, tables and multi-level menus."""
import getpass

from utils.logger import log_error

BACK = "back"


class CancelInput(Exception):
    """Raised when the user types 'back' to abandon the current input."""


class ExitProgram(Exception):
    """Raised to terminate the application."""


class MenuItem:
    def __init__(self, key, shortcut, label, action):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


def read_line(label):
    try:
        return input(label)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask_raw(label):
    raw = read_line(f"{label}: ").strip()
    if raw.lower() == BACK:
        raise CancelInput()
    return raw


def ask(label, validate=None, allow_empty=False):
    """Prompt until the input passes validation. Returns None for an allowed empty answer."""
    while True:
        raw = ask_raw(label)
        if raw == "":
            if allow_empty:
                return None
            print("  This field cannot be empty. Type 'back' to cancel.")
            continue
        if validate is None:
            return raw
        ok, error = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error}")


def ask_update(label, current, validate=None):
    """Prompt for an updated value. Returns None to keep, '' to clear, or the new value."""
    shown = current if current not in (None, "") else "none"
    while True:
        raw = ask_raw(f"{label} [current: {shown}] (Enter = keep, '-' = clear)")
        if raw == "":
            return None
        if raw == "-":
            return ""
        if validate is None:
            return raw
        ok, error = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error}")


def ask_password(label, validate=None):
    while True:
        try:
            raw = getpass.getpass(f"{label}: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitProgram()
        if validate is None:
            return raw
        ok, error = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error}")


def ask_optional_password(label, validate=None):
    """Hidden prompt where Enter keeps the current password (returns None)."""
    try:
        raw = getpass.getpass(f"{label} (Enter = keep): ")
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    if raw == "":
        return None
    if validate is not None:
        ok, error = validate(raw)
        if not ok:
            raise CancelInput()
    return raw


def confirm(message):
    raw = read_line(f"{message} Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return raw in ("yes", "y")


def print_title(text):
    print()
    print("=" * 64)
    print(f" {text}")
    print("=" * 64)


def print_section(text):
    print()
    print(f"--- {text} ---")


def print_result(ok, message):
    prefix = "[SUCCESS]" if ok else "[FAILED]"
    print(f"\n  {prefix} {message}")


def _cell(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows (list of dicts) as a table. columns: list of (key, header)."""
    if not rows:
        print("  (no records found)")
        return
    widths = []
    for key, header in columns:
        width = len(header)
        for row in rows:
            width = max(width, min(len(_cell(row.get(key))), 40))
        widths.append(width)
    header_line = "  ".join(header.ljust(width) for (_, header), width in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-" * len(header_line))
    for row in rows:
        line = "  ".join(
            _cell(row.get(key))[:40].ljust(width) for (key, _), width in zip(columns, widths)
        )
        print("  " + line)


def run_menu(title, items):
    """Show a menu until an item's action returns BACK. Returns None when leaving the menu."""
    while True:
        print_title(title)
        for item in items:
            print(f"  {item.key:>2}. {item.label:<36} [{item.shortcut}]")
        print("  Enter the number or the shortcut letter. Type 'back' inside any prompt to cancel.")
        raw = read_line("Your choice: ").strip().lower()
        selected = next((item for item in items if raw in (item.key, item.shortcut)), None)
        if selected is None:
            print("  Invalid choice. Please select one of the listed options.")
            continue
        try:
            result = selected.action()
        except CancelInput:
            print("\n  Operation cancelled.")
            continue
        except ExitProgram:
            raise
        except Exception as exc:  # the menu loop must never crash
            log_error("menu", f"{selected.label}: {exc}")
            print("\n  [ERROR] An unexpected error occurred. The operation was not completed.")
            continue
        if result == BACK:
            return
