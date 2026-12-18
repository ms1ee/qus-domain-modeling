"""Console helpers: validated prompts, confirmations, tables and menu loops."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "/back"
MENU_WIDTH = 64


class CancelInput(Exception):
    """The user typed the cancel token at a prompt."""


class ReturnToMain(Exception):
    """Navigate back to the main menu."""


class ExitProgram(Exception):
    """Terminate the application."""


class MenuItem:
    def __init__(self, key, label, action):
        self.key = key.lower()
        self.label = label
        self.action = action


def print_title(title):
    line = "=" * MENU_WIDTH
    print(f"\n{line}\n {title}\n{line}")


def print_info(message):
    print(f"  {message}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_warning(message):
    print(f"[WARNING] {message}")


def print_table(headers, rows):
    if not rows:
        print_info("No records found.")
        return
    cols = len(headers)
    str_rows = []
    for row in rows:
        cells = ["" if cell is None else str(cell) for cell in row][:cols]
        cells += [""] * (cols - len(cells))
        str_rows.append(cells)
    widths = [len(str(h)) for h in headers]
    for cells in str_rows:
        for index, cell in enumerate(cells):
            widths[index] = max(widths[index], len(cell))
    fmt = "  ".join(f"{{:<{width}}}" for width in widths)
    print("  " + fmt.format(*[str(h) for h in headers]))
    print("  " + "  ".join("-" * width for width in widths))
    for cells in str_rows:
        print("  " + fmt.format(*cells))


def ask(text, allow_empty=False):
    while True:
        raw = input(f"{text}: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            raise CancelInput()
        if raw or allow_empty:
            return raw
        print_error(f"Input cannot be empty (type {CANCEL_TOKEN} to cancel).")


def ask_validated(text, check, allow_empty=False):
    while True:
        value = ask(text, allow_empty=allow_empty)
        if not value:
            return ""
        ok, error = check(value)
        if ok:
            return value
        print_error(error)


def ask_optional(text, check):
    """Return None to keep the current value, '' to clear it, or a validated value."""
    while True:
        value = ask(f"{text} (Enter to keep, '-' to clear)", allow_empty=True)
        if not value:
            return None
        if value == "-":
            return ""
        ok, error = check(value)
        if ok:
            return value
        print_error(error)


def ask_password(text):
    raw = getpass.getpass(f"{text}: ")
    if raw.strip().lower() == CANCEL_TOKEN:
        raise CancelInput()
    return raw


def ask_yes_no(text) -> bool:
    while True:
        raw = ask(f"{text} [y/n]").lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print_error("Please answer y or n.")


def confirm(message) -> bool:
    raw = input(f"{message} Type 'yes' to confirm: ").strip().lower()
    return raw == "yes"


def run_menu(title, items, top_level=False):
    """Display a menu and dispatch selections until the user goes back or exits."""
    while True:
        print_title(title)
        for index, item in enumerate(items, start=1):
            print(f"  [{index}] {item.label}  ({item.key})")
        if top_level:
            print("  [0] Exit system  (q)")
        else:
            print("  [0] Back  (q)     [m] Main menu")
        choice = input("Select an option: ").strip().lower()
        if choice == "":
            continue
        if choice in ("0", "q"):
            if top_level:
                raise ExitProgram()
            return
        if choice == "m" and not top_level:
            raise ReturnToMain()
        selected = None
        for index, item in enumerate(items, start=1):
            if choice in (str(index), item.key):
                selected = item
                break
        if selected is None:
            print_error("Invalid option. Use a number or the shortcut key shown in the menu.")
            continue
        try:
            selected.action()
        except CancelInput:
            print_info("Operation cancelled.")
        except (ReturnToMain, ExitProgram, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"menu '{title}'", repr(exc))
            print_error("An unexpected error occurred. The operation was aborted; details were logged.")
