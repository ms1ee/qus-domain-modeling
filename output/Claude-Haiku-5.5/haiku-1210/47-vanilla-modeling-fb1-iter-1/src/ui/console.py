"""Console helpers: input, menus, tables and confirmations."""
from ui import help_text
from utils.logger import log_error

CANCEL_WORD = "cancel"
MENU_BACK_KEYS = ("0", "q")
HELP_KEY = "h"
TABLE_CELL_MAX = 30


class ExitRequested(Exception):
    """Raised to leave the program cleanly."""


def ask(prompt=""):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def pause():
    ask("Press Enter to continue...")


def cancelled():
    print("Operation cancelled.")
    pause()


def ask_confirm(message) -> bool:
    return ask(f"{message} [y/N]: ").lower() in ("y", "yes")


def ask_valid(prompt, validate):
    """Prompt until validate(text) succeeds. Returns None if the user types 'cancel'."""
    while True:
        text = ask(prompt)
        if text.lower() == CANCEL_WORD:
            return None
        ok, error = validate(text)
        if ok:
            return text
        print(f"Error: {error}")


def print_title(text):
    print()
    print("=" * 60)
    print(text.center(60))
    print("=" * 60)


def _cell(value):
    text = "" if value is None else str(value)
    if len(text) > TABLE_CELL_MAX:
        return text[: TABLE_CELL_MAX - 3] + "..."
    return text


def print_table(rows, columns):
    """Print dict rows. columns is a list of (key, header)."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, heading in columns:
        width = len(heading)
        for row in rows:
            width = max(width, len(_cell(row.get(key))))
        widths.append(width)
    header_line = " | ".join(heading.ljust(w) for (_key, heading), w in zip(columns, widths))
    print("  " + header_line)
    print("  " + "-+-".join("-" * w for w in widths))
    for row in rows:
        line = " | ".join(_cell(row.get(key)).ljust(w) for (key, _heading), w in zip(columns, widths))
        print("  " + line)


def run_action(func):
    """Run a menu action; unexpected errors are logged and the program keeps running."""
    try:
        func()
    except ExitRequested:
        raise
    except Exception as exc:
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print("An unexpected error occurred. The operation was cancelled; please try again.")


def run_menu(title, options, back_label="Back to previous menu", help_func=None):
    """Show a menu until the user goes back.

    options: list of (shortcut_letter, label, handler).
    """
    while True:
        print_title(title)
        for index, (shortcut, label, _handler) in enumerate(options, start=1):
            print(f"  {index}. {label} [{shortcut}]")
        print(f"  0. {back_label} [q]")
        print(f"  {HELP_KEY}. Help [h]")
        choice = ask("Select an option: ").lower()
        if choice in MENU_BACK_KEYS:
            return
        if choice == HELP_KEY:
            (help_func or help_text.show_all_help)()
            pause()
            continue
        handler = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(options):
                handler = options[index - 1][2]
        else:
            for shortcut, _label, func in options:
                if shortcut == choice:
                    handler = func
                    break
        if handler is None:
            print("Invalid option. Please try again.")
            continue
        run_action(handler)
