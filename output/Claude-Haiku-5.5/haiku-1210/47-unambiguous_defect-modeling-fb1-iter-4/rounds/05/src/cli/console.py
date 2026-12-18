"""Console helpers: input handling, validation loops, menus and tables."""
import getpass

from utils.logger import log_error

_TABLE_CELL_LIMIT = 40


class ExitProgram(Exception):
    """Raised when the input stream ends or the user asks to leave the program."""


class CancelInput(Exception):
    """Raised when the user types 'cancel' at an input prompt."""


def read_raw(prompt=""):
    try:
        return input(prompt).strip()
    except EOFError:
        raise ExitProgram()


def read_choice(prompt=""):
    return read_raw(prompt).lower()


def read_input(prompt=""):
    value = read_raw(prompt)
    if value.lower() == "cancel":
        raise CancelInput()
    return value


def read_password(prompt="Password: "):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise ExitProgram()


def ask_valid(prompt, validate, optional=False):
    """Prompt until the value passes validate(value) -> (bool, error). Blank allowed when optional."""
    while True:
        value = read_input(prompt)
        if value == "" and optional:
            return ""
        ok, err = validate(value)
        if ok:
            return value
        print(f"  Error: {err}")


def confirm(message):
    answer = read_choice(f"  {message} [y/N]: ")
    return answer in ("y", "yes")


def pause():
    read_raw("  Press Enter to continue...")


def print_banner(title):
    print("\n" + "=" * 64)
    print(title.center(64))
    print("=" * 64)


def print_result(ok, message):
    status = "SUCCESS" if ok else "FAILED"
    print(f"\n  [{status}] {message}\n")


def _fmt(value):
    if value is None or value == "":
        return "-"
    return str(value)


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (key, title) pairs."""
    if not rows:
        print("  (no records)")
        return
    headers = [title for _, title in columns]
    data = [[_fmt(row.get(key)) for key, _ in columns] for row in rows]
    widths = []
    for index, header in enumerate(headers):
        longest = max([len(header)] + [len(line[index]) for line in data])
        widths.append(min(longest, _TABLE_CELL_LIMIT))
    print("  " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  " + "-+-".join("-" * w for w in widths))
    for line in data:
        cells = [cell[:w].ljust(w) for cell, w in zip(line, widths)]
        print("  " + " | ".join(cells))


def _print_shortcuts(items):
    print("  Shortcut keys:")
    for index, (shortcut, label, _) in enumerate(items, start=1):
        print(f"    {index} or '{shortcut}' -> {label}")
    print("    0 or 'back' -> return to the previous menu")


def safe_call(func, *args):
    """Run a menu action; convert unexpected errors into friendly messages."""
    try:
        return func(*args)
    except CancelInput:
        print("\n  Operation cancelled.")
    except ExitProgram:
        raise
    except Exception as exc:
        log_error("UI", repr(exc))
        print("\n  An unexpected error occurred, but the system is still running.")
        print("  Details were written to logs/system.log.")
    return None


def run_menu(title, items):
    """Show a menu. items: list of (shortcut, label, handler). Returns when the user goes back."""
    while True:
        print_banner(title)
        for index, (shortcut, label, _) in enumerate(items, start=1):
            print(f"  {index}. {label}  [{shortcut}]")
        print("  0. Back  [back]")
        print("  Type 'h' for shortcut help.")
        choice = read_choice("Select an option: ")
        if choice in ("0", "back"):
            return
        if choice == "h":
            _print_shortcuts(items)
            continue
        handler = None
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            handler = items[int(choice) - 1][2]
        else:
            for shortcut, _, candidate in items:
                if choice == shortcut:
                    handler = candidate
                    break
        if handler is None:
            print("  Invalid option. Please try again.")
            continue
        safe_call(handler)
