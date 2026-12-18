"""Console helpers: prompts with validation, menus, help text and table printing."""
import getpass

from config.settings import APP_NAME

CANCEL_TOKEN = "/back"
BACK_KEYS = ("b", "back")
HELP_KEYS = ("h", "help")


class ExitRequested(Exception):
    """Raised when input is closed so the program can exit cleanly."""


GENERAL_HELP = """\
Navigation
  - Enter the number or shortcut key shown in brackets to choose an option.
  - Type b (or back) to return to the previous menu.
  - Type h at any menu to show help for that menu.
  - At input prompts, type /back to cancel the current operation.
Input rules
  - Student ID: 1-20 letters or digits.
  - Password: 6-32 characters.
  - Dates: YYYY-MM-DD (for example 2024-03-15).
  - Book ID: 1-30 letters, digits or hyphens (ISBN recommended).
Confirmation
  - Deleting books or users asks for a y/n confirmation before any change."""

MAIN_HELP = """\
Main menu
  1 / login  : Log in as a regular user or administrator.
  2 / register : Create a new reader account (student ID, name, password, contact).
  3 / info   : Show system and database information.
  4 / help   : Show this help.
  0 / exit   : Quit the system.
Regular users can borrow (max 5 books), return, reserve out-of-stock books,
search the catalogue and review their circulation history.
Administrators manage users, books, circulation, statistics and data files."""

USER_HELP = """\
Reader menu
  borrow  : Borrow an available book (duplicate borrowing and stock are checked).
  return  : Return a book you have borrowed.
  reserve : Join the waiting queue for an out-of-stock book.
  cancel  : Cancel one of your reservations.
  search  : Search by title (fuzzy), author, category, book ID or publisher.
  history : View currently borrowed books, reservations and past returns.
  status  : Show a book's details and who is borrowing or waiting for it."""

ADMIN_HELP = """\
Administrator menu
  users       : Add, view, update, change role of, or delete user accounts.
  books       : Add, update, delete (with confirmation) and search books.
  circulation : View all loans, overdue items and reservation queues; process returns.
  stats       : Totals, low-stock list (stock < 3), circulation ranking, PNG charts.
  data        : Export users (CSV) and books (JSON/CSV), import files, backup, restore, logs.
  reader      : Use the regular reader functions for your own account."""


def print_title(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_error(message):
    print(f"[Error] {message}")


def print_success(message):
    print(f"[Success] {message}")


def print_info(message):
    print(f"[Info] {message}")


def read_input(prompt_text):
    try:
        return input(prompt_text)
    except EOFError as exc:
        raise ExitRequested() from exc


def _read_secret(prompt_text):
    try:
        return getpass.getpass(prompt_text)
    except EOFError as exc:
        raise ExitRequested() from exc


def pause():
    read_input("Press Enter to continue...")


def show_help(text):
    print_title(f"{APP_NAME} - Help")
    print(text)


def ask(label, validator=None, optional=False, allow_cancel=True):
    """Prompt until a valid value is entered. Returns None if cancelled, '' if optional and empty."""
    while True:
        text = read_input(f"{label}: ").strip()
        if allow_cancel and text.lower() == CANCEL_TOKEN:
            return None
        if not text:
            if optional:
                return ""
            print_error("Input cannot be empty. Please try again (or type /back to cancel).")
            continue
        if validator is not None:
            ok, message = validator(text)
            if not ok:
                print_error(message)
                continue
        return text


def ask_secret(label, validator=None, optional=False, allow_cancel=True):
    """Like ask() but hides the typed characters and does not strip them."""
    while True:
        text = _read_secret(f"{label}: ")
        if allow_cancel and text.strip().lower() == CANCEL_TOKEN:
            return None
        if text == "":
            if optional:
                return ""
            print_error("Input cannot be empty. Please try again (or type /back to cancel).")
            continue
        if validator is not None:
            ok, message = validator(text)
            if not ok:
                print_error(message)
                continue
        return text


def confirm(message):
    answer = read_input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def run_menu(title, options, back_label="Back to previous menu", help_text=None):
    """Display a menu and dispatch choices.

    options: list of (keys_tuple, label, action). Each action returns None, or "exit"
    to close every menu level and quit. Returns None when the user goes back, or "exit".
    """
    while True:
        print_title(title)
        for keys, label, _ in options:
            print(f"  [{'/'.join(keys)}] {label}")
        if back_label:
            print(f"  [b] {back_label}")
        print("  [h] Help")
        choice = read_input("Select an option: ").strip().lower()
        if not choice:
            continue
        if choice in HELP_KEYS:
            show_help(help_text or GENERAL_HELP)
            continue
        if back_label and choice in BACK_KEYS:
            return None
        for keys, _, action in options:
            if choice in keys:
                result = action()
                if result == "exit":
                    return "exit"
                pause()
                break
        else:
            print_error(f"Invalid option '{choice}'. Enter a number, shortcut key, b or h.")


def _cut(value, width=40):
    text = "" if value is None else str(value)
    return text if len(text) <= width else text[:width - 3] + "..."


def print_table(headers, rows):
    if not rows:
        print_info("No records found.")
        return
    cells = [["" if v is None else _cut(v) for v in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in cells:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    fmt = "  ".join("{:<%d}" % width for width in widths)
    print(fmt.format(*[str(h) for h in headers]))
    print("-" * (sum(widths) + 2 * (len(widths) - 1)))
    for row in cells:
        print(fmt.format(*row))


def print_book_table(books):
    print_table(
        ["Book ID", "Title", "Author", "Category", "Stock", "Available", "Reserved"],
        [[b.bookId, b.bookName, b.author, b.category or "-", b.numStorage,
          b.numCanBorrow, b.numBooked] for b in books],
    )


def print_book_detail(book):
    print(f"  Book ID   : {book.bookId}")
    print(f"  Title     : {book.bookName}")
    print(f"  Author    : {book.author}")
    print(f"  Category  : {book.category or '-'}")
    print(f"  Publisher : {book.publisher or '-'}")
    print(f"  Published : {book.publishTime.isoformat() if book.publishTime else '-'}")
    print(f"  Stock     : {book.numStorage}")
    print(f"  Available : {book.numCanBorrow}")
    print(f"  Reserved  : {book.numBooked}")
