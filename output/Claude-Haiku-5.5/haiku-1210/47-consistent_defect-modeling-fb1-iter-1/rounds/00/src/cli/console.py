"""Console helpers: prompts, validated input, confirmations, tables and the generic menu runner."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "!"
WIDTH = 72
BACK_KEYS = ("0", "b")
HELP_KEY = "?"


def print_title(title):
    print("=" * WIDTH)
    print(title.center(WIDTH))
    print("=" * WIDTH)


def print_section(title):
    print(f"\n--- {title} ---")


def ask(prompt):
    """Read one line. Returns None when the user types '!' to cancel."""
    value = input(f"{prompt}: ").strip()
    if value == CANCEL_TOKEN:
        return None
    return value


def ask_validated(prompt, validate, optional=False):
    """Prompt until the value passes validate(). Returns None on cancel, '' for a skipped optional field."""
    hint = " (Enter to skip)" if optional else ""
    while True:
        value = ask(f"{prompt}{hint} [! = cancel]")
        if value is None:
            return None
        if value == "" and optional:
            return ""
        ok, error = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {error}")


def ask_password(prompt="Password"):
    return getpass.getpass(f"{prompt}: ")


def confirm(message):
    answer = ask(f"{message} [y/N]")
    return answer is not None and answer.lower() in ("y", "yes")


def _fmt(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header) pairs."""
    if not rows:
        print("  (no records)")
        return
    headers = [header for _, header in columns]
    data = [[_fmt(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        widths.append(max([len(header)] + [len(line[index]) for line in data]))
    print("  " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  " + "-+-".join("-" * w for w in widths))
    for line in data:
        print("  " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)))
    print(f"  Total: {len(rows)}")


def run_menu(title, items, help_text="", back_label="Back"):
    """Run a menu loop.

    items: list of (number, shortcut, label, action). action() returns True to close this menu.
    Keys: number or shortcut to select, 0/b to go back, ? for help.
    """
    while True:
        print()
        print_title(title)
        for number, shortcut, label, _ in items:
            key = f"[{shortcut}]" if shortcut else ""
            print(f"  {number}. {label} {key}".rstrip())
        print(f"  0. {back_label} [b]")
        print("  ?. Help for this menu")
        choice = input("Select an option: ").strip().lower()
        if choice in BACK_KEYS:
            return
        if choice == HELP_KEY:
            print(help_text or "No help is available for this menu.")
            continue
        action = None
        for number, shortcut, _, func in items:
            if choice == number or (shortcut and choice == shortcut):
                action = func
                break
        if action is None:
            print("  Invalid option. Enter a number, a shortcut key, or ? for help.")
            continue
        try:
            if action():
                return
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"menu:{title}", repr(exc))
            print("  An unexpected error occurred. The operation was cancelled.")
