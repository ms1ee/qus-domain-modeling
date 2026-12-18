"""Console helpers: menus, validated prompts, password entry, confirmations and tables."""
import getpass

from utils.logger import log_error
from utils.validators import validator

WIDTH = 64


def print_banner(title):
    print("\n" + "=" * WIDTH)
    print(title.center(WIDTH))
    print("=" * WIDTH)


def choose(title, options):
    """Show a menu. options: list of (number_key, shortcut_key, label). Returns the number key."""
    print_banner(title)
    lookup = {}
    for key, shortcut, label in options:
        print(f"  {key}. {label:<36}[{shortcut}]")
        lookup[key] = key
        lookup[shortcut.lower()] = key
    while True:
        raw = input("Select (number or shortcut key): ").strip().lower()
        if raw in lookup:
            return lookup[raw]
        print("  Invalid option. Enter one of the numbers or shortcut keys shown above.")


def ask(label, validate=None, optional=False, default=None):
    """Prompt until valid. Returns the text, '' for a skipped optional field, or None if cancelled."""
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{label}{suffix} (type 'cancel' to abort): ").strip()
        if raw.lower() == "cancel":
            return None
        if not raw and default:
            raw = default
        if not raw:
            if optional:
                return ""
            print("  This field cannot be empty.")
            continue
        if validate is not None:
            ok, msg = validate(raw)
            if not ok:
                print(f"  Invalid input: {msg}")
                continue
        return raw


def read_password(label="Password"):
    try:
        return getpass.getpass(f"{label}: ")
    except (OSError, ValueError):
        return input(f"{label} (input visible): ")


def ask_password(label="Password"):
    """Prompt for a new password with strength validation and confirmation."""
    while True:
        first = read_password(label)
        ok, msg = validator.validate_password(first)
        if not ok:
            print(f"  Invalid input: {msg}")
            continue
        second = read_password("Confirm password")
        if first != second:
            print("  Passwords do not match. Try again.")
            continue
        return first


def confirm(message):
    raw = input(f"{message} Type 'yes' to confirm, anything else cancels: ").strip().lower()
    return raw in ("yes", "y")


def press_enter():
    input("Press Enter to continue...")


def _text(value):
    if value is None or value == "":
        return "-"
    return str(value)


def print_table(rows, columns):
    """Print rows (list of dicts) using columns (list of (key, label))."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, label in columns:
        longest = max([len(label)] + [len(_text(row.get(key))) for row in rows])
        widths.append(min(longest, 40))
    header = "  ".join(label[:w].ljust(w) for (_, label), w in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for (key, _), w in zip(columns, widths):
            text = _text(row.get(key))
            if len(text) > w:
                text = text[: w - 2] + ".."
            cells.append(text.ljust(w))
        print("  " + "  ".join(cells))


def run_action(func, *args, **kwargs):
    """Run a menu action. Unexpected errors are logged and reported without stopping the program."""
    try:
        return func(*args, **kwargs)
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:  # the system must keep running
        log_error(getattr(func, "__name__", "action"), repr(exc))
        print("  An unexpected error occurred. The action was cancelled; the system is still running.")
        return None
