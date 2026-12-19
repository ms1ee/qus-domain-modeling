"""Reusable command-line building blocks: prompts, menus, tables and help text."""
from utils.logger import log_error


class ExitRequested(Exception):
    """Raised when the user wants to terminate the program."""


class BackRequested(Exception):
    """Raised when the user types 'back' to cancel the current action."""


BACK_WORD = "back"
MAX_CELL = 28
BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]

HELP_INPUT = """\
Input format instructions:
  Student ID : 1-30 characters, letters and digits only.
  Name       : 1-20 characters (letters, digits, spaces, . ' -).
  Password   : 6-40 characters. Stored as an MD5 hash.
  Contact    : optional, phone number or e-mail address (max 30 characters).
  Book ID    : 1-30 characters (letters, digits, - _ .). ISBN recommended.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, max 10 characters.   Publisher: optional, max 30 characters.
  Date       : YYYY-MM-DD (the calendar date must exist).
  Stock      : non-negative whole number.
"""

HELP_FUNCTIONS = """\
Function descriptions:
  Borrow      : borrow a book by Book ID. Max 2 copies of the same book per user.
                Regular users may hold up to 5 books, administrators up to 10.
  Return      : return a book you borrowed; stock is restored automatically.
  Reservation : when a book is out of stock, join its queue (queue number shown).
  Query       : search books (title is a fuzzy match), view book status and your history.
  Admin       : user management, book management, circulation management,
                statistics with PNG charts, JSON/CSV import/export and backups.
  The default administrator account is created on first start-up (see config/settings.py).
"""

HELP_SHORTCUTS = """\
Shortcut keys:
  Every menu entry can be selected by its number or by the letter shown in [brackets].
  0 : back to the previous menu (or exit from the main menu)
  ? : show help from any menu
  Type 'back' at any prompt to cancel the current action.
  Press Enter on optional fields to skip them.
"""

HELP_NAVIGATION = """\
Navigation:
  Main menu -> Login -> User menu (regular users) or Administrator menu.
  Administrator menu -> User management / Book management / Circulation management /
                        Statistics / Data management / Regular user functions.
  Critical actions (such as deleting a book or user) ask for confirmation.
  Log out by choosing the back option in the user or administrator menu.
"""


def prompt(message: str) -> str:
    """Read a stripped line. Raises BackRequested on 'back' and ExitRequested on end of input."""
    try:
        raw = input(message)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()
    text = raw.strip()
    if text.lower() == BACK_WORD:
        raise BackRequested()
    return text


def prompt_valid(message, validate, optional=False, reader=None):
    """Keep asking until validate(value) succeeds. Returns the value, or None for skipped optional input."""
    read = reader or prompt
    while True:
        value = read(message)
        if optional and value == "":
            return None
        valid, error = validate(value)
        if valid:
            return value
        print(f"  ! {error} Please try again, or type 'back' to cancel.")


def confirm(message) -> bool:
    answer = prompt(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    try:
        prompt("Press Enter to continue...")
    except BackRequested:
        pass


def print_header(title: str):
    line = "=" * 64
    print(f"\n{line}\n{title.center(64)}\n{line}")


def show_result(result):
    ok, message = result
    print(f"[{'SUCCESS' if ok else 'FAILED'}] {message}")


def _cell(value) -> str:
    if value is None:
        return "-"
    text = str(value)
    if len(text) > MAX_CELL:
        text = text[: MAX_CELL - 3] + "..."
    return text


def print_table(rows, columns, headers=None):
    headers = headers or columns
    if not rows:
        print("  (no records)")
        return
    table = []
    widths = [len(header) for header in headers]
    for row in rows:
        cells = [_cell(row.get(column)) for column in columns]
        table.append(cells)
        widths = [max(width, len(cell)) for width, cell in zip(widths, cells)]
    row_format = "  " + " | ".join(f"{{:<{width}}}" for width in widths)
    print(row_format.format(*headers))
    print("  " + "-+-".join("-" * width for width in widths))
    for cells in table:
        print(row_format.format(*cells))


class MenuItem:
    def __init__(self, label, shortcut, action):
        self.label = label
        self.shortcut = shortcut.lower()
        self.action = action


def show_help():
    """Multi-topic help menu."""
    def topic(text):
        return lambda: print("\n" + text)

    run_menu(
        "HELP",
        [
            MenuItem("Input format instructions", "f", topic(HELP_INPUT)),
            MenuItem("Function descriptions", "d", topic(HELP_FUNCTIONS)),
            MenuItem("Shortcut keys", "s", topic(HELP_SHORTCUTS)),
            MenuItem("Navigation", "n", topic(HELP_NAVIGATION)),
        ],
        back_label="Back",
    )


def run_menu(title, items, back_label="Back"):
    """Show a menu and dispatch the chosen action until the user goes back."""
    while True:
        print_header(title)
        for number, item in enumerate(items, 1):
            print(f"  {number}. {item.label} [{item.shortcut}]")
        print(f"  0. {back_label}")
        print("  ?. Help    (type 'back' at any prompt to cancel)")
        try:
            choice = prompt("Select an option: ").lower()
        except BackRequested:
            return
        if choice == "0":
            return
        if choice == "?":
            show_help()
            continue
        selected = None
        for number, item in enumerate(items, 1):
            if choice == str(number) or choice == item.shortcut:
                selected = item
                break
        if selected is None:
            print("  ! Invalid option. Please choose a number or a shortcut key.")
            continue
        try:
            selected.action()
        except BackRequested:
            print("  Action cancelled.")
        except ExitRequested:
            raise
        except Exception as exc:  # never let a single failure crash the program
            log_error("menu_action", repr(exc))
            print("  ! An unexpected error occurred. The operation was not completed.")
