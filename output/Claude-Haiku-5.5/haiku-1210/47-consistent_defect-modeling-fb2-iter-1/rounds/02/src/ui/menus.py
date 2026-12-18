"""Menu definitions and interactive handlers for the command-line interface."""
import datetime

from config.database_mode import db_mode_manager
from config.settings import (
    APP_NAME,
    APP_VERSION,
    BACKUP_INTERVAL_SECONDS,
    CANCEL_TOKEN,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    ask,
    ask_password,
    confirm,
    pause,
    print_error,
    print_info,
    print_success,
    print_title,
)
from ui.menu import Menu, MenuItem
from utils.backup import backup_manager
from utils.data_io import data_io
from utils.database import db_manager
from utils.validators import validator


# ---------------------------------------------------------------- helpers

def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()


def _require_admin():
    if not auth_service.is_admin():
        print_error("Administrator permission is required for this function.")
        pause()
        return False
    return True


def _require_list(result, failure_text):
    if result is None:
        print_error(failure_text)
        pause()
        return None
    return result


def _print_book_table(books):
    if not books:
        print_info("No books found.")
        return
    print(f"{'Book ID':<14}{'Title':<28}{'Author':<16}{'Category':<12}{'Stock':>6}{'Avail':>7}{'Resv':>6}")
    print("-" * 89)
    for book in books:
        print(f"{book.book_id[:13]:<14}{book.book_name[:27]:<28}{book.auth[:15]:<16}"
              f"{(book.category or '-')[:11]:<12}{book.num_storage:>6}{book.num_can_borrow:>7}"
              f"{book.num_bookinged:>6}")


def _print_book_detail(book):
    print(f"  Title        : {book.book_name}")
    print(f"  Book ID      : {book.book_id}")
    print(f"  Author       : {book.auth}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Published    : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reservations : {book.num_bookinged}")


def _due_text(borrow_time):
    try:
        start = datetime.date.fromisoformat(str(borrow_time))
    except ValueError:
        return "-"
    due = start + datetime.timedelta(days=LOAN_PERIOD_DAYS)
    overdue = datetime.date.today() > due
    return f"{due.isoformat()}{' (OVERDUE)' if overdue else ''}"


def _print_loans(rows):
    for row in rows:
        print(f"  - {row['BookName'][:30]} (ID: {row['BookId']}) borrowed {row['BorrowTime']}, "
              f"due {_due_text(row['BorrowTime'])}")


def _show_text(text):
    print(text)
    pause()


def _ask_new_password():
    while True:
        first = ask_password("New password (6-40 characters)", validator=validator.validate_password)
        second = ask_password("Confirm new password")
        if first == second:
            return first
        print_error("The passwords do not match. Please try again.")


def _optional(prompt, validator_func=None):
    return ask(prompt, validator=validator_func, allow_empty=True) or None


def _log_tail(path, lines=30):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.readlines()
        print_title(f"Last {min(lines, len(content))} lines of {path}")
        for line in content[-lines:]:
            print(line.rstrip())
    except FileNotFoundError:
        print_error("Log file not found. No events have been recorded yet.")
    except PermissionError:
        print_error("Permission denied while reading the log file.")
    except OSError:
        print_error("Unable to read the log file.")
    pause()


HELP_INPUT = f"""
Input format instructions
  - Student ID : 1-20 letters or digits. No spaces or special characters.
  - Name       : 1-20 characters (Chinese or English).
  - Password   : 6-40 characters.
  - Contact    : optional phone number (digits, +, -, spaces) or e-mail, up to 30 characters.
  - Book ID    : 1-30 letters, digits, '-', '_' or '.'. ISBN recommended.
  - Title      : 1-30 characters. Author: 1-20 characters.
  - Category   : optional, up to 10 characters. Publisher: optional, up to 30 characters.
  - Dates      : YYYY-MM-DD (e.g. 2024-03-15). Invalid calendar dates are rejected.
  - Stock      : non-negative whole number.
  - Yes/No     : answer y or n. Enter alone means No for confirmations.
  - Cancel     : type {CANCEL_TOKEN} at any prompt to abandon the current operation.
"""

HELP_FUNCTIONS = f"""
Function descriptions
  - Borrow     : borrow a book (up to {MAX_BORROW_REGULAR} books for regular users, {MAX_BORROW_ADMIN} for
                 administrators; at most {MAX_COPIES_PER_USER_PER_BOOK} copies of the same book).
  - Return     : return a borrowed book; stock is restored and the reservation queue is checked.
  - Reserve    : join the queue for a book that is currently out of stock.
  - Search     : search by title (fuzzy), author, category, book ID or publisher (conditions combine).
  - Status     : show a book's details, current loans and reservation queue.
  - Users      : (admin) list, register, update, change role and delete users.
  - Books      : (admin) add, update, delete (only without circulation records) and search books.
  - Circulation: (admin) view loans, reservations and overdue items; borrow/return on behalf of users.
  - Statistics : (admin) totals, low-stock books (stock < {LOW_STOCK_THRESHOLD}), circulation ranking, PNG charts.
  - Data       : (admin) export users (CSV/JSON) and books (JSON/CSV); import JSON or CSV files.
  - System     : (admin) backup, restore from data/backup, view logs.
"""

HELP_SHORTCUTS = """
Shortcut keys
  - Every menu item can be chosen by its number or by its shortcut letter shown in brackets.
  - 0 or q : go back to the previous menu (logout from the top user/admin menu).
  - h      : help (where available).
  - Main menu: l login, r register, s search, i system info, h help, x exit.
  - Periodic automatic backups run in the background every 24 hours.
"""


# ---------------------------------------------------------------- guest actions

def login_action():
    print_title("User Login")
    student_id = ask("Student ID")
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        pause()
        return
    print_success(message)
    if auth_service.is_admin():
        open_admin_menu()
    else:
        open_user_menu(logout_label="Logout")
    auth_service.logout()
    print_info("You have been logged out.")


def register_action():
    print_title("New User Registration")
    student_id = ask("Student ID (1-20 letters/digits)", validator=validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator=validator.validate_name)
    password = _ask_new_password()
    tel = _optional("Contact (phone or e-mail, optional)", validator.validate_tel)
    ok, message = user_service.register_user(student_id, name, password, tel)
    _report(ok, message)


def search_books_action():
    print_title("Book Search (leave a condition empty to skip it)")
    title = ask("Title keyword (fuzzy)", allow_empty=True)
    author = ask("Author (exact)", allow_empty=True)
    category = ask("Category (exact)", validator=validator.validate_category, allow_empty=True)
    book_id = ask("Book ID (exact)", validator=validator.validate_book_id, allow_empty=True)
    publisher = ask("Publisher (exact)", validator=validator.validate_publisher, allow_empty=True)
    if not any([title, author, category, book_id, publisher]):
        print_error("Enter at least one search condition.")
        pause()
        return
    books = _require_list(
        book_service.search_books(title=title or None, author=author or None, category=category or None,
                                  book_id=book_id or None, publisher=publisher or None),
        "Search failed. Please try again.")
    if books is not None:
        _print_book_table(books)
        pause()


def show_system_info():
    print_title("System Information")
    print(f"Application   : {APP_NAME} v{APP_VERSION}")
    print(f"Database mode : {db_mode_manager.current_mode or 'not selected'}")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    overview = stats_service.get_overview()
    if overview:
        for key, value in overview.items():
            print(f"{key.replace('_', ' ').capitalize():<14}: {value}")
    print(f"Borrow limits : regular {MAX_BORROW_REGULAR}, administrator {MAX_BORROW_ADMIN}, "
          f"{MAX_COPIES_PER_USER_PER_BOOK} copies per book")
    print(f"Loan period   : {LOAN_PERIOD_DAYS} days")
    print(f"Backup dir    : {FILE_PATHS['backup_dir']} (every {BACKUP_INTERVAL_SECONDS // 3600} hours)")
    print(f"Logs          : {FILE_PATHS['operation_log']}")
    print(f"                {FILE_PATHS['system_log']}")
    pause()


def open_help_menu():
    items = [
        MenuItem("1", "i", "Input format instructions", lambda: _show_text(HELP_INPUT)),
        MenuItem("2", "f", "Function descriptions", lambda: _show_text(HELP_FUNCTIONS)),
        MenuItem("3", "k", "Shortcut key prompts", lambda: _show_text(HELP_SHORTCUTS)),
    ]
    Menu("Help", items, back_label="Back").run()


# ---------------------------------------------------------------- regular user menu

def borrow_action():
    print_title("Borrow a Book")
    book_id = ask("Book ID", validator=validator.validate_book_id)
    ok, message = borrow_service.borrow_book(auth_service.current_user.student_id, book_id)
    _report(ok, message)


def return_action():
    print_title("Return a Book")
    book_id = ask("Book ID", validator=validator.validate_book_id)
    ok, message = borrow_service.return_book(auth_service.current_user.student_id, book_id)
    _report(ok, message)


def reserve_action():
    print_title("Reserve a Book (out-of-stock books only)")
    book_id = ask("Book ID", validator=validator.validate_book_id)
    ok, message = borrow_service.reserve_book(auth_service.current_user.student_id, book_id)
    _report(ok, message)


def cancel_reservation_action():
    print_title("Cancel a Reservation")
    book_id = ask("Book ID", validator=validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(auth_service.current_user.student_id, book_id)
    _report(ok, message)


def history_action():
    print_title("My Circulation History")
    history = _require_list(borrow_service.get_user_history(auth_service.current_user.student_id),
                            "Unable to load your history. Please try again.")
    if history is None:
        return
    print("\n[Currently borrowed]")
    if history["borrowing"]:
        _print_loans(history["borrowing"])
    else:
        print("  (none)")
    print("\n[Returned history]")
    if history["returned"]:
        for row in history["returned"]:
            print(f"  - {row['BookName'][:30]} (ID: {row['BookId']}) borrowed {row['BorrowTime']}, "
                  f"returned {row['ReturnTime']}")
    else:
        print("  (none)")
    print("\n[Reservations]")
    if history["reservations"]:
        for row in history["reservations"]:
            print(f"  - {row['BookName'][:30]} (ID: {row['BookId']}) queue number {row['BookingState']}")
    else:
        print("  (none)")
    pause()


def book_status_action():
    print_title("Book Status")
    book_id = ask("Book ID", validator=validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found or the query failed.")
        pause()
        return
    _print_book_detail(status["book"])
    print(f"  Total borrows: {status['total_borrows']}")
    print("  Current loans:")
    for row in status["active_loans"] or []:
        print(f"    - {row['Name']} ({row['StudentId']}) borrowed {row['BorrowTime']}, due {_due_text(row['BorrowTime'])}")
    print("  Reservation queue:")
    for row in status["reservations"] or []:
        print(f"    {row['BookingState']}. {row['Name']} ({row['StudentId']})")
    pause()


def change_password_action():
    print_title("Change My Password")
    new_password = _ask_new_password()
    ok, message = user_service.update_user(auth_service.current_user.student_id, password=new_password)
    _report(ok, message)


def open_user_menu(logout_label="Back"):
    items = [
        MenuItem("1", "b", "Borrow a book", borrow_action),
        MenuItem("2", "r", "Return a book", return_action),
        MenuItem("3", "v", "Reserve an out-of-stock book", reserve_action),
        MenuItem("4", "c", "Cancel a reservation", cancel_reservation_action),
        MenuItem("5", "p", "My circulation history", history_action),
        MenuItem("6", "s", "Search books", search_books_action),
        MenuItem("7", "t", "Book status query", book_status_action),
        MenuItem("8", "w", "Change my password", change_password_action),
    ]
    Menu("User Menu", items, back_label=logout_label, help_text=HELP_SHORTCUTS).run()


# ---------------------------------------------------------------- admin: user management

def list_users_action():
    print_title("All Users")
    users = _require_list(user_service.get_all_users(), "Unable to load users.")
    if users is None:
        return
    print(f"{'Student ID':<22}{'Name':<22}{'Role':<16}{'Contact':<26}")
    print("-" * 86)
    for user in users:
        print(f"{user.student_id[:21]:<22}{user.name[:21]:<22}{user.role_name:<16}{(user.tel or '-')[:25]:<26}")
    pause()


def view_user_action():
    print_title("User Details")
    student_id = ask("Student ID", validator=validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
    else:
        print(f"  Student ID : {user.student_id}\n  Name       : {user.name}\n"
              f"  Role       : {user.role_name}\n  Contact    : {user.tel or '-'}\n"
              f"  Created    : {user.create_time}\n  Updated    : {user.update_time}")
    pause()


def admin_register_user_action():
    register_action()


def update_user_action():
    print_title("Update User")
    student_id = ask("Student ID", validator=validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print_info("Press Enter to keep the current value.")
    name = ask(f"New name [{user.name}]", validator=validator.validate_name, allow_empty=True)
    password = ""
    if confirm("Change this user's password?"):
        password = _ask_new_password()
    tel = ask(f"New contact [{user.tel or '-'}]", validator=validator.validate_tel, allow_empty=True)
    ok, message = user_service.update_user(student_id, name=name or None,
                                           password=password or None, tel=tel or None)
    _report(ok, message)


def delete_user_action():
    print_title("Delete User")
    student_id = ask("Student ID", validator=validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print(f"  {user.student_id} - {user.name} ({user.role_name})")
    if not confirm("Are you sure you want to delete this user?"):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id)
    _report(ok, message)


def set_role_action():
    print_title("Set User Role")
    student_id = ask("Student ID", validator=validator.validate_student_id)
    answer = ask("New role: 1 = administrator, 0 = regular user",
                 validator=lambda v: (v in ("0", "1"), "Enter 1 or 0."))
    ok, message = user_service.set_user_role(student_id, answer == "1")
    _report(ok, message)


def open_user_management():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "l", "List all users", list_users_action),
        MenuItem("2", "n", "Register new user", admin_register_user_action),
        MenuItem("3", "e", "Update user information", update_user_action),
        MenuItem("4", "x", "Delete user", delete_user_action),
        MenuItem("5", "a", "Set user role (admin / regular)", set_role_action),
        MenuItem("6", "v", "View user details", view_user_action),
    ]
    Menu("User Management", items, back_label="Back").run()


# ---------------------------------------------------------------- admin: book management

def add_book_action():
    print_title("Add New Book")
    name = ask("Book title (1-30 characters)", validator=validator.validate_book_title)
    book_id = ask("Book ID (ISBN recommended)", validator=validator.validate_book_id)
    author = ask("Author (1-20 characters)", validator=validator.validate_author)
    category = _optional("Category (optional, up to 10 characters)", validator.validate_category)
    publisher = _optional("Publisher (optional, up to 30 characters)", validator.validate_publisher)
    publish_time = _optional("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date)
    stock = ask("Stock quantity", validator=validator.validate_stock, default="0")
    ok, message = book_service.add_book(name, book_id, author, category, publisher,
                                        publish_time, int(stock))
    _report(ok, message)


def update_book_action():
    print_title("Update Book")
    book_id = ask("Book ID to update", validator=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    _print_book_detail(book)
    print_info("Press Enter to keep the current value.")
    changes = {}
    name = ask(f"Title [{book.book_name}]", validator=validator.validate_book_title, allow_empty=True)
    if name:
        changes["book_name"] = name
    author = ask(f"Author [{book.auth}]", validator=validator.validate_author, allow_empty=True)
    if author:
        changes["auth"] = author
    category = ask(f"Category [{book.category or '-'}] (type - to clear)",
                   validator=validator.validate_category, allow_empty=True)
    if category:
        changes["category"] = "" if category == "-" else category
    publisher = ask(f"Publisher [{book.publisher or '-'}] (type - to clear)",
                    validator=validator.validate_publisher, allow_empty=True)
    if publisher:
        changes["publisher"] = "" if publisher == "-" else publisher
    publish_time = ask(f"Publication date [{book.publish_time or '-'}] (YYYY-MM-DD)",
                       validator=validator.validate_optional_date, allow_empty=True)
    if publish_time:
        changes["publish_time"] = publish_time
    stock = ask(f"Stock quantity [{book.num_storage}]", validator=validator.validate_stock, allow_empty=True)
    if stock:
        changes["num_storage"] = int(stock)
    if not changes:
        print_info("No changes were made.")
        pause()
        return
    ok, message = book_service.update_book(book_id, **changes)
    _report(ok, message)
    if ok:
        updated = book_service.get_book_by_id(book_id)
        if updated is not None:
            print_info("Current record:")
            _print_book_detail(updated)
            pause()


def delete_book_action():
    print_title("Delete Book")
    book_id = ask("Book ID to delete", validator=validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    _print_book_detail(book)
    if not confirm("Are you sure you want to delete this book?"):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    _report(ok, message)


def list_books_action():
    print_title("All Books")
    books = _require_list(book_service.get_all_books(), "Unable to load books.")
    if books is not None:
        _print_book_table(books)
        pause()


def open_book_management():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "a", "Add a book", add_book_action),
        MenuItem("2", "e", "Update a book", update_book_action),
        MenuItem("3", "x", "Delete a book", delete_book_action),
        MenuItem("4", "s", "Search books", search_books_action),
        MenuItem("5", "t", "Book status query", book_status_action),
        MenuItem("6", "l", "List all books", list_books_action),
    ]
    Menu("Book Management", items, back_label="Back").run()


# ---------------------------------------------------------------- admin: circulation

def active_loans_action():
    print_title("Active Loans")
    rows = _require_list(borrow_service_loans(), "Unable to load loans.")
    if rows is None:
        return
    if not rows:
        print_info("There are no active loans.")
    for row in rows:
        print(f"  - {row['Name']} ({row['StudentId']}): {row['BookName'][:30]} (ID: {row['BookId']}), "
              f"borrowed {row['BorrowTime']}, due {_due_text(row['BorrowTime'])}")
    pause()


def borrow_service_loans():
    from services.borrow_service import borrow_service as bs
    return bs.get_active_loans()


def reservations_action():
    from services.borrow_service import borrow_service as bs
    print_title("Reservation Queue")
    rows = _require_list(bs.get_reservations(), "Unable to load reservations.")
    if rows is None:
        return
    if not rows:
        print_info("There are no reservations.")
    for row in rows:
        print(f"  - {row['BookName'][:30]} (ID: {row['BookId']}): queue {row['BookingState']} -> "
              f"{row['Name']} ({row['StudentId']})")
    pause()


def overdue_action():
    from services.borrow_service import borrow_service as bs
    print_title(f"Overdue Loans (more than {LOAN_PERIOD_DAYS} days)")
    rows = _require_list(bs.get_overdue_loans(), "Unable to load overdue loans.")
    if rows is None:
        return
    if not rows:
        print_info("No overdue loans.")
    for row in rows:
        print(f"  - {row['Name']} ({row['StudentId']}): {row['BookName'][:30]} (ID: {row['BookId']}), "
              f"borrowed {row['BorrowTime']}")
    pause()


def admin_borrow_action():
    from services.borrow_service import borrow_service as bs
    print_title("Borrow on Behalf of a User")
    student_id = ask("Borrower student ID", validator=validator.validate_student_id)
    book_id = ask("Book ID", validator=validator.validate_book_id)
    ok, message = bs.borrow_book(student_id, book_id)
    _report(ok, message)


def admin_return_action():
    from services.borrow_service import borrow_service as bs
    print_title("Return on Behalf of a User")
    student_id = ask("Borrower student ID", validator=validator.validate_student_id)
    book_id = ask("Book ID", validator=validator.validate_book_id)
    ok, message = bs.return_book(student_id, book_id)
    _report(ok, message)


def open_circulation_management():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "l", "List active loans", active_loans_action),
        MenuItem("2", "v", "List reservation queue", reservations_action),
        MenuItem("3", "o", "List overdue loans", overdue_action),
        MenuItem("4", "b", "Borrow on behalf of a user", admin_borrow_action),
        MenuItem("5", "r", "Return on behalf of a user", admin_return_action),
    ]
    Menu("Circulation Management", items, back_label="Back").run()


# ---------------------------------------------------------------- admin: statistics

def overview_action():
    print_title("System Overview")
    overview = _require_list(stats_service.get_overview(), "Unable to load statistics.")
    if overview is None:
        return
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total copies (stock) : {overview['total_copies']}")
    print(f"  Available copies     : {overview['available_copies']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Current reservations : {overview['reservations']}")
    pause()


def low_stock_action():
    print_title(f"Books with Insufficient Stock (stock < {LOW_STOCK_THRESHOLD})")
    rows = _require_list(stats_service.get_low_stock_books(), "Unable to load statistics.")
    if rows is None:
        return
    if not rows:
        print_info("All books have sufficient stock.")
    for row in rows:
        print(f"  - {row['BookName']} (ID: {row['BookId']}): stock {row['NumStorage']}")
    pause()


def frequency_action():
    print_title("Circulation Frequency")
    rows = _require_list(stats_service.get_circulation_frequency(), "Unable to load statistics.")
    if rows is None:
        return
    for index, row in enumerate(rows, start=1):
        print(f"  {index:>3}. {row['BookName'][:30]:<32} (ID: {row['BookId']}) borrowed {row['times']} time(s)")
    pause()


def charts_action():
    print_title("Generate Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        print_error("No charts were generated (there may be no data yet).")
    for path in paths or []:
        print_success(f"Chart saved: {path}")
    pause()


def open_statistics():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "o", "System overview", overview_action),
        MenuItem("2", "l", "Insufficient stock books", low_stock_action),
        MenuItem("3", "f", "Circulation frequency ranking", frequency_action),
        MenuItem("4", "c", "Generate PNG charts", charts_action),
    ]
    Menu("System Statistics", items, back_label="Back").run()


# ---------------------------------------------------------------- admin: data import/export

def _export_action(function, label):
    def action():
        print_title(label)
        path = function()
        if path:
            print_success(f"Export completed: {path}")
        else:
            print_error(data_io.last_error or "Export failed.")
        pause()
    return action


def _import_action(function, label):
    def action():
        print_title(label)
        path = ask("Path to the JSON or CSV file")
        count = function(path)
        if count is None:
            print_error(data_io.last_error or "Import failed.")
        else:
            print_success(f"Imported {count} record(s).")
            if data_io.last_error:
                print_info(data_io.last_error)
        pause()
    return action


def open_data_management():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "c", "Export users to CSV", _export_action(data_io.export_users_csv, "Export Users (CSV)")),
        MenuItem("2", "j", "Export users to JSON", _export_action(data_io.export_users_json, "Export Users (JSON)")),
        MenuItem("3", "k", "Export books to JSON", _export_action(data_io.export_books_json, "Export Books (JSON)")),
        MenuItem("4", "v", "Export books to CSV", _export_action(data_io.export_books_csv, "Export Books (CSV)")),
        MenuItem("5", "i", "Import books (JSON/CSV)", _import_action(data_io.import_books, "Import Books")),
        MenuItem("6", "m", "Import users (JSON/CSV)", _import_action(data_io.import_users, "Import Users")),
    ]
    Menu("Data Import / Export", items, back_label="Back").run()


# ---------------------------------------------------------------- admin: system management

def backup_action():
    print_title("Create Backup")
    path = backup_manager.create_backup()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. Check the logs for details.")
    pause()


def restore_action():
    print_title("Restore From Backup")
    backups = backup_manager.list_backups()
    if not backups:
        print_info("No backup files found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index:>2}. {path}")
    choice = ask("Backup number to restore", validator=lambda v: (
        v.isdigit() and 1 <= int(v) <= len(backups), f"Enter a number between 1 and {len(backups)}."))
    path = backups[int(choice) - 1]
    print_info("Restoring replaces all current data (a safety backup is made first).")
    if not confirm("Are you sure you want to restore this backup?"):
        print_info("Restore cancelled.")
        pause()
        return
    if backup_manager.restore_backup(path):
        print_success("Database restored successfully. Please log in again.")
        auth_service.logout()
    else:
        print_error("Restore failed. The current data was not changed.")
    pause()


def open_system_management():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "b", "Create backup now", backup_action),
        MenuItem("2", "r", "Restore from backup", restore_action),
        MenuItem("3", "o", "View operation log", lambda: _log_tail(FILE_PATHS["operation_log"])),
        MenuItem("4", "y", "View system log", lambda: _log_tail(FILE_PATHS["system_log"])),
    ]
    Menu("System Management", items, back_label="Back").run()


# ---------------------------------------------------------------- administrator main menu

def open_admin_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "u", "User management", open_user_management),
        MenuItem("2", "k", "Book management", open_book_management),
        MenuItem("3", "o", "Circulation management", open_circulation_management),
        MenuItem("4", "t", "System statistics and charts", open_statistics),
        MenuItem("5", "d", "Data import / export", open_data_management),
        MenuItem("6", "y", "System management (backup, logs)", open_system_management),
        MenuItem("7", "f", "Regular user functions", lambda: open_user_menu(logout_label="Back")),
    ]
    Menu("Administrator Menu", items, back_label="Logout", help_text=HELP_SHORTCUTS).run()


# ---------------------------------------------------------------- main menu

def build_main_menu():
    items = [
        MenuItem("1", "l", "User login", login_action),
        MenuItem("2", "r", "Register new account", register_action),
        MenuItem("3", "s", "Search books", search_books_action),
        MenuItem("4", "i", "System information", show_system_info),
        MenuItem("5", "h", "Help", open_help_menu),
        MenuItem("0", "x", "Exit system", None),
    ]
    return Menu(f"{APP_NAME} - Main Menu", items)
