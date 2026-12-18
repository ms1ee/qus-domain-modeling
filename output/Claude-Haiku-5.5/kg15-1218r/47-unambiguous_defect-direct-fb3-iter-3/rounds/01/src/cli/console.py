"""Shared console helpers: prompts, validated input, menus, tables and help."""
from utils.logger import log_error

BACK_KEYS = ("0", "b", "q")
ACTION_WIDTH = 40


class ExitProgram(Exception):
    """Raised to leave the whole application (e.g. end of input or Ctrl+C)."""


def ask(prompt):
    """Read a line from the user. Ctrl+C or end-of-input leaves the program cleanly."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def press_enter():
    ask("Press Enter to continue...")


def print_header(title):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def ask_valid(prompt, validate, optional=False):
    """Ask until the validator accepts the input.

    Returns the value, "" when an optional value is skipped, or None when the user cancels with 'b'.
    """
    hint = " (Enter to skip, 'b' to cancel)" if optional else " ('b' to cancel)"
    while True:
        value = ask(f"{prompt}{hint}: ")
        if value.lower() == "b":
            return None
        if value == "" and optional:
            return ""
        ok, message = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {message}")


def confirm(message):
    """Require the user to type 'yes' to proceed with a critical action."""
    return ask(f"{message} Type 'yes' to confirm, anything else to cancel: ").lower() == "yes"


def show_result(ok, message):
    tag = "[OK]" if ok else "[FAILED]"
    print(f"  {tag} {message}")
    press_enter()


def print_table(rows, columns):
    """Print rows as a table. columns is a list of (key, header, width)."""
    if not rows:
        print("  No records found.")
        return
    header = " | ".join(f"{title:<{width}}" for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "" if value is None else str(value)
            if len(text) > width:
                text = text[: width - 3] + "..." if width > 3 else text[:width]
            cells.append(f"{text:<{width}}")
        print("  " + " | ".join(cells))


def show_help():
    print_header("HELP")
    print("Input formats:")
    print("  Student ID : 4-10 letters or digits, e.g. 2024001")
    print("  Password   : 6-20 characters, no spaces")
    print("  Name       : 1-20 characters (English or Chinese letters, spaces, '.', '-', apostrophe)")
    print("  Contact    : optional phone number or e-mail, up to 30 characters")
    print("  Book ID    : 1-30 letters, digits or '-' (ISBN recommended)")
    print("  Dates      : YYYY-MM-DD, must be a real calendar date")
    print("  Stock      : whole number, 0 or more")
    print()
    print("Function descriptions:")
    print("  Register     : create a regular user account (student ID, name, password, contact)")
    print("  Borrow       : borrow an available book; limits: 5 books (users), 10 (administrators)")
    print("  Return       : return a borrowed book; the reservation queue is notified in order")
    print("  Reserve      : join the queue for a book that is currently out of stock")
    print("  Search       : fill in any of title (fuzzy), author, category, publisher, book ID")
    print("  History      : view current loans, returned books and reservations")
    print("  Administrator: manage users and roles, manage books, circulation, statistics,")
    print("                 charts, data import/export and backup/restore")
    print()
    print("Shortcut keys:")
    print("  Number or letter shown next to an option selects that option")
    print("  b or 0       : go back to the previous menu (or log out / exit)")
    print("  q            : same as back")
    print("  h            : show this help")
    print("  Ctrl+C       : leave the program safely")
    print()
    print("Confirmation: deleting books or users requires typing 'yes'.")
    press_enter()


def run_menu(title, options, exit_label="Back"):
    """Display a menu and dispatch choices.

    options: list of (number, shortcut, label, handler).
    Returns when the user chooses back/exit.
    """
    while True:
        print_header(title)
        for number, shortcut, label, _ in options:
            print(f"  [{number}] {label:<{ACTION_WIDTH}} shortcut: {shortcut}")
        print(f"  [0] {exit_label:<{ACTION_WIDTH}} shortcut: b / q")
        print(f"  [h] {'Help':<{ACTION_WIDTH}} shortcut: h")
        choice = ask("Select an option: ").lower()
        if choice in BACK_KEYS:
            return
        if choice == "h":
            show_help()
            continue
        selected = None
        for option in options:
            if choice in (option[0], option[1]):
                selected = option
                break
        if selected is None:
            print("  Invalid option, please try again.")
            continue
        try:
            selected[3]()
        except ExitProgram:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{title}: {exc}")
            print("  An unexpected error occurred. The operation was cancelled.")
