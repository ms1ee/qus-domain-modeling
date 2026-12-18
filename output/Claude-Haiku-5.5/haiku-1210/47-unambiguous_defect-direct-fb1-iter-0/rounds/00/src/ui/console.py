"""Console input/output helpers and the generic menu runner."""

import getpass

from utils.database import DatabaseError
from utils.logger import log_error

CANCEL_TOKEN = "!"
LINE = "=" * 64
MAX_CELL_WIDTH = 32


class ExitProgram(Exception):
    """Raised when the user asks to quit the whole program."""


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask_secret(prompt):
    try:
        return getpass.getpass(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    except Exception:  # no usable terminal for getpass
        return ask(prompt)


def ask_valid(prompt, validate, allow_empty=False, secret=False):
    """Prompt until the value passes `validate`. Returns the value, or None if cancelled."""
    reader = ask_secret if secret else ask
    while True:
        value = reader(f"{prompt} (or '{CANCEL_TOKEN}' to cancel): ")
        if value == CANCEL_TOKEN:
            return None
        if value == "" and allow_empty:
            return ""
        ok, message = validate(value)
        if ok:
            return value
        print(f"  ! {message}")


def ask_int(prompt, minimum, maximum):
    """Prompt for an integer in [minimum, maximum]. Returns int, or None if cancelled."""
    while True:
        value = ask(f"{prompt} (or '{CANCEL_TOKEN}' to cancel): ")
        if value == CANCEL_TOKEN:
            return None
        try:
            number = int(value)
        except ValueError:
            print("  ! Please enter a whole number.")
            continue
        if minimum <= number <= maximum:
            return number
        print(f"  ! Enter a number between {minimum} and {maximum}.")


def confirm(message):
    answer = ask(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print(LINE)
    print(f" {title}")
    print(LINE)


def _cell(value):
    text = "" if value is None else str(value)
    if len(text) > MAX_CELL_WIDTH:
        text = text[:MAX_CELL_WIDTH - 3] + "..."
    return text


def print_table(rows, columns=None):
    if not rows:
        print("  (no records found)")
        return
    cols = list(columns or rows[0].keys())
    cells = [[_cell(row.get(col)) for col in cols] for row in rows]
    widths = []
    for index, col in enumerate(cols):
        widths.append(max([len(str(col))] + [len(line[index]) for line in cells]))
    header = "  ".join(str(col).ljust(widths[i]) for i, col in enumerate(cols))
    print("  " + header)
    print("  " + "  ".join("-" * w for w in widths))
    for line in cells:
        print("  " + "  ".join(line[i].ljust(widths[i]) for i in range(len(cols))))
    print(f"  ({len(rows)} record(s))")


def print_details(data):
    if not data:
        print("  (no details)")
        return
    width = max(len(str(key)) for key in data)
    for key, value in data.items():
        print(f"  {str(key):<{width}} : {'' if value is None else value}")


def run_menu(title, items, back_label="Back", help_callback=None):
    """Display a menu until the user goes back.

    items: list of (shortcut_letter, label, handler).
    Global keys: 0 = back, h = help, q = quit program.
    """
    while True:
        print()
        print_header(title)
        for number, (shortcut, label, _handler) in enumerate(items, start=1):
            print(f"  {number}. {label:<34} [{shortcut}]")
        print(f"  0. {back_label}")
        print("  h. Help          q. Quit program")
        choice = ask("Select an option: ").lower()
        if choice == "0":
            return
        if choice == "q":
            raise ExitProgram()
        if choice == "h":
            if help_callback:
                help_callback()
            else:
                print("  No help is available here.")
            continue
        selected = None
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(items):
                selected = items[index]
        else:
            for item in items:
                if item[0] == choice:
                    selected = item
                    break
        if selected is None:
            print("  ! Invalid option. Try again, or press h for help.")
            continue
        handler = selected[2]
        try:
            handler()
        except ExitProgram:
            raise
        except DatabaseError as exc:
            print(f"  ! {exc}")
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{title}: {type(exc).__name__}: {exc}")
            print("  ! An unexpected error occurred. The operation was cancelled; see the log.")
