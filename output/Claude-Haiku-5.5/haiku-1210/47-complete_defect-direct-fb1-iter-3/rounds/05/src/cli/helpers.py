"""Shared command-line helpers: prompts, validation, menus and table output."""
import getpass

from services.auth_service import auth_service
from utils.errors import BusinessError
from utils.logger import log_error

CANCEL_TOKEN = "/back"
MAX_CELL_WIDTH = 40


class MenuBack(Exception):
    """Raised when the user types the cancel token to abandon the current operation."""


class ExitProgram(Exception):
    """Raised when the user asks to quit the program."""


def print_header(title):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def print_info(message):
    print(f"[INFO] {message}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def report(success, message):
    if success:
        print_success(message)
    else:
        print_error(message)


def read_input(prompt_text=""):
    try:
        value = input(prompt_text)
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise ExitProgram()
    value = value.strip()
    if value.lower() == CANCEL_TOKEN:
        raise MenuBack()
    return value


def read_password(prompt_text="Password: "):
    try:
        return getpass.getpass(prompt_text)
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise ExitProgram()


def read_valid(prompt_text, validate_fn, allow_empty=False):
    """Prompt until the value passes validate_fn. Returns the stripped value."""
    while True:
        value = read_input(prompt_text)
        if value == "" and allow_empty:
            return ""
        ok, error = validate_fn(value)
        if ok:
            return value
        print_error(error)


def read_int(prompt_text, minimum, maximum):
    while True:
        text = read_input(prompt_text)
        if text.isdigit() and minimum <= int(text) <= maximum:
            return int(text)
        print_error(f"Please enter a number between {minimum} and {maximum}.")


def confirm(question):
    """Ask a yes/no question. Returns True only for an explicit yes."""
    while True:
        answer = read_input(f"{question} [y/N]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print_error("Please answer y or n.")


def require_login():
    user = auth_service.current_user
    if user is None:
        raise BusinessError("Please log in first.")
    return user["StudentId"]


def require_admin():
    if not auth_service.is_admin():
        raise BusinessError("Administrator privileges are required for this operation.")


def _format_cell(value):
    if value is None or value == "":
        return "-"
    text = str(value)
    if len(text) > MAX_CELL_WIDTH:
        text = text[:MAX_CELL_WIDTH - 3] + "..."
    return text


def print_table(rows, columns):
    """Print rows as a table. columns: list of (row_key, column_title)."""
    if not rows:
        print_info("No records found.")
        return
    headers = [title for _, title in columns]
    table = [[_format_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [max(len(headers[i]), *(len(line[i]) for line in table)) for i in range(len(columns))]
    header_line = " | ".join(headers[i].ljust(widths[i]) for i in range(len(columns)))
    print(header_line)
    print("-" * len(header_line))
    for line in table:
        print(" | ".join(line[i].ljust(widths[i]) for i in range(len(columns))))


def run_menu(title, options, allow_back=True):
    """Display a menu and dispatch the chosen handler.

    options: list of (shortcut_key, label, handler). Items can be chosen by number or shortcut key.
    Global keys: h = help, q = quit program, b = back (when allowed).
    """
    from cli import help_menu  # lazy import avoids a circular dependency

    while True:
        print_header(title)
        for index, (key, label, _) in enumerate(options, start=1):
            print(f"  {index}. {label}  [{key}]")
        print("-" * 64)
        back_text = "   b. Back" if allow_back else ""
        print(f"  h. Help   q. Quit{back_text}")
        try:
            choice = read_input("Select option: ").lower()
        except MenuBack:
            if allow_back:
                return
            continue
        if not choice:
            continue
        if choice == "b" and allow_back:
            return
        if choice == "q":
            raise ExitProgram()
        if choice == "h":
            help_menu.show_help()
            continue

        handler = None
        for index, (key, _, function) in enumerate(options, start=1):
            if choice == str(index) or choice == key:
                handler = function
                break
        if handler is None:
            print_error("Invalid option. Please try again.")
            continue
        try:
            handler()
        except MenuBack:
            print_info("Operation cancelled.")
        except ExitProgram:
            raise
        except BusinessError as exc:
            print_error(str(exc))
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"MENU:{title}", repr(exc))
            print_error("An unexpected error occurred. The operation was not completed.")
