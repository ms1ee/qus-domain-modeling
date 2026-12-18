"""Console helpers: input handling, validation loops, menus and tables."""
import getpass

from utils.logger import log_error

MAX_CELL_WIDTH = 40
LINE = "=" * 60


class BackToMenu(Exception):
    """Raised when the user asks to return to the previous menu."""


class ExitProgram(Exception):
    """Raised when the input stream closes and the program should exit."""


def raw_input_safe(prompt=""):
    try:
        return input(prompt).strip()
    except EOFError as exc:
        raise ExitProgram() from exc


def ask(label, allow_back=True):
    """Read a line of text. Typing 'b' or 'back' returns to the previous menu."""
    text = raw_input_safe(f"{label}: ")
    if allow_back and text.lower() in ("b", "back"):
        raise BackToMenu()
    return text


def read_secret(label):
    try:
        return getpass.getpass(f"{label}: ")
    except EOFError as exc:
        raise ExitProgram() from exc


def read_valid(label, validator_fn, secret=False, allow_back=True):
    """Prompt until the validator accepts the input. Returns the accepted value."""
    while True:
        value = read_secret(label) if secret else ask(label, allow_back)
        ok, error = validator_fn(value)
        if ok:
            return value if secret else value.strip()
        print(f"  [Input error] {error}")


def read_optional(label, validator_fn, allow_clear=True, hint="Enter to skip"):
    """Prompt for an optional value. Returns None when blank, '' when cleared with '-'."""
    suffix = f" [{hint}{', - to clear' if allow_clear else ''}]"
    while True:
        value = ask(f"{label}{suffix}")
        if value == "":
            return None
        if allow_clear and value == "-":
            return ""
        ok, error = validator_fn(value)
        if ok:
            return value
        print(f"  [Input error] {error}")


def confirm(message):
    answer = raw_input_safe(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    raw_input_safe("Press Enter to continue...")


def print_header(title):
    print()
    print(LINE)
    print(title.center(len(LINE)))
    print(LINE)


def _cell(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print dict rows as a simple aligned table using the given column keys."""
    if not rows:
        print("  (no records)")
        return
    table = [[_cell(row.get(col)) for col in columns] for row in rows]
    widths = []
    for index, col in enumerate(columns):
        longest = max(len(line[index]) for line in table)
        widths.append(min(max(len(col), longest), MAX_CELL_WIDTH))
    print("  " + " | ".join(col[:w].ljust(w) for col, w in zip(columns, widths)))
    print("  " + "-+-".join("-" * w for w in widths))
    for line in table:
        print("  " + " | ".join(cell[:w].ljust(w) for cell, w in zip(line, widths)))


def show_shortcut_help():
    print()
    print("  Shortcut help:")
    print("  - Type the number or the letter shortcut shown in brackets to select an option.")
    print("  - Type 0 to return to the previous menu (or exit from the main menu).")
    print("  - Type b at any text prompt to cancel and go back.")
    print("  - Type ? in a menu to show this help again.")


class MenuOption:
    def __init__(self, key, shortcut, label, handler):
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.handler = handler


def run_menu(title, options, back_label="Back"):
    """Show a menu repeatedly until the user chooses to go back (0)."""
    while True:
        print_header(title)
        for option in options:
            print(f"  [{option.key}] {option.label}  (shortcut: {option.shortcut})")
        print(f"  [0] {back_label}")
        print("  [?] Shortcut help")
        choice = raw_input_safe("Select: ").lower()
        if choice == "0":
            return
        if choice == "?":
            show_shortcut_help()
            continue
        selected = next(
            (opt for opt in options if choice in (opt.key.lower(), opt.shortcut.lower())),
            None,
        )
        if selected is None:
            print("  Invalid option. Use a number or shortcut shown above, or ? for help.")
            continue
        try:
            selected.handler()
        except BackToMenu:
            continue
        except ExitProgram:
            raise
        except Exception as exc:
            log_error("menu", f"{title}: {exc}")
            print("  An unexpected error occurred. The operation was cancelled; the system is still running.")
