"""Shared command-line helpers: menus, prompts, validation loops and tables."""
import getpass

from utils.database import DatabaseError
from utils.logger import log_error

BACK = "__back__"
HELP = "__help__"
QUIT = "__quit__"
CANCEL_TOKEN = "/cancel"
MAX_INPUT_LENGTH = 200


class ExitRequested(Exception):
    """Raised when the user asks to quit the whole program."""


class CancelInput(Exception):
    """Raised when the user types /cancel at a prompt."""


def print_title(text):
    print()
    print("=" * 64)
    print(f" {text}")
    print("=" * 64)


def print_section(text):
    print(f"\n-- {text} --")


def read_input(prompt_text=""):
    try:
        value = input(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested() from None
    value = value.strip()
    if len(value) > MAX_INPUT_LENGTH:
        print("  Input was too long and has been truncated.")
        value = value[:MAX_INPUT_LENGTH]
    return value


def read_secret(prompt_text=""):
    try:
        return getpass.getpass(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested() from None


def ask_field(label, validate=None, optional=False, secret=False):
    """Prompt until the input passes validate. Empty optional fields return ''."""
    while True:
        raw = read_secret(f"{label}: ") if secret else read_input(f"{label}: ")
        if not secret and raw.lower() == CANCEL_TOKEN:
            raise CancelInput()
        if optional and not raw.strip():
            return ""
        if validate is None:
            return raw
        ok, message = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {message}")
        print(f"  Please try again, or type {CANCEL_TOKEN} to cancel.")


def confirm(question):
    """Ask a yes/no question. Returns True only for 'y' or 'yes'."""
    answer = read_input(f"{question} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause_screen():
    read_input("Press Enter to continue...")


def _fmt(value, max_width):
    text = "" if value is None else str(value)
    if len(text) > max_width:
        text = text[:max_width - 3] + "..."
    return text


def print_table(rows, columns, max_width=30):
    if not rows:
        print("  (no records found)")
        return
    texts = [[_fmt(row.get(column), max_width) for column in columns] for row in rows]
    widths = [max(len(column), max(len(line[i]) for line in texts))
              for i, column in enumerate(columns)]
    header = " | ".join(column.ljust(widths[i]) for i, column in enumerate(columns))
    print("  " + header)
    print("  " + "-+-".join("-" * width for width in widths))
    for line in texts:
        print("  " + " | ".join(line[i].ljust(widths[i]) for i in range(len(columns))))


def choose(title, options, back_label="Back to previous menu"):
    """Display a menu and return the selected key, BACK, HELP, QUIT or None (invalid)."""
    print_title(title)
    for key, shortcut, label in options:
        hint = f"   (shortcut: {shortcut})" if shortcut else ""
        print(f"  [{key}] {label}{hint}")
    print(f"  [0] {back_label}   (shortcut: b)")
    print("  Global shortcuts: [h] help   [q] quit system")
    raw = read_input("Enter your choice: ").lower()
    if raw in ("0", "b"):
        return BACK
    if raw == "h":
        return HELP
    if raw == "q":
        return QUIT
    for key, shortcut, _label in options:
        if raw == key or (shortcut and raw == shortcut):
            return key
    print("  Invalid choice. Please enter a listed number or shortcut.")
    return None


def run_action(func, *args, **kwargs):
    """Run a menu action and turn unexpected errors into friendly messages."""
    try:
        return func(*args, **kwargs)
    except ExitRequested:
        raise
    except CancelInput:
        print("  Operation cancelled.")
        return None
    except DatabaseError as exc:
        print(f"  {exc}")
        return None
    except Exception as exc:
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print("  An unexpected error occurred. The action was cancelled and the system is still running.")
        return None


def run_menu(title, options, handlers, back_label="Back to previous menu"):
    """Generic menu loop. handlers maps menu keys to zero-argument callables."""
    while True:
        choice = choose(title, options, back_label)
        if choice is None:
            continue
        if choice == BACK:
            return
        if choice == HELP:
            from cli.help_menu import show_help_menu
            show_help_menu()
            continue
        if choice == QUIT:
            raise ExitRequested()
        handler = handlers.get(choice)
        if handler is not None:
            run_action(handler)
