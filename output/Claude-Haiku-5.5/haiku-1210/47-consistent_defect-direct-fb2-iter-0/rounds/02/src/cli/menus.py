"""Command-line screens: main menu, role menus, and all interactive workflows."""

from cli.console import (
    GENERAL_HELP,
    CancelAction,
    ReturnToMain,
    confirm,
    print_table,
    print_title,
    prompt_validated,
    read_input,
    read_secret,
    run_menu,
    show_text,
)
from config.settings import BORROW_LIMITS, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DB_ERRORS, TABLES, db_manager
from utils.validators import validator

INPUT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 characters, letters and digits only (e.g. S2024001).
  Name       : 1-20 characters, Chinese or English letters, spaces allowed.
  Password   : 6-40 characters. Stored as an MD5 hash, never in plain text.
  Contact    : optional, up to 30 characters, phone number or e-mail address.
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, up to 30 characters.
  Pub. date  : optional, YYYY-MM-DD, must be a real calendar date.
  Stock      : non-negative whole number.
  Privilege  : 1 = administrator, 0 = regular user.
  Files      : full or relative path to a .json or .csv file.
  Type /cancel at any prompt to abort the current form.
"""

FUNCTION_HELP = f"""
FUNCTION DESCRIPTIONS
  Login / Register : sign in with student ID and password, or create a regular account.
  Borrow           : take one copy of a book. Limits: {BORROW_LIMITS['user']} books for users,
                     {BORROW_LIMITS['admin']} for administrators; at most 2 copies of the same book.
  Return           : give back a borrowed copy; the reservation queue is notified.
  Reserve          : join the queue for a book that is out of stock (queue size <= stock).
  Query            : your circulation history (borrowed, reserved, returned) and book search.
  User management  : list, view, register, update, delete users, change privilege levels.
  Book management  : add, update, delete (only without circulation records), search books.
  Statistics       : totals, low-stock books (< {LOW_STOCK_THRESHOLD} copies), circulation frequency, PNG charts.
  Data             : export users (CSV) and books (JSON); import JSON/CSV; backup and restore.
  Loans are due {LOAN_PERIOD_DAYS} days after the borrow date; late loans are marked OVERDUE.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS
  Every menu option can be selected by its number or its one-letter shortcut.
  Global keys (work in every menu):
    0  Back to the previous menu (Logout / Exit at the top level)
    h  Help for the whole system
    m  Jump straight back to the main menu
  Prompts:
    /cancel  Abort the current form and return to the menu
  Example: in the user menu press 'b' to start borrowing, 'r' to return a book.
"""


# ---------------------------------------------------------------- helpers

def _ask_borrower(allow_other: bool) -> str:
    """Ask for the student ID that a circulation action applies to."""
    current = auth_service.current_user
    own = current["StudentId"] if current else None
    suffix = f" (Enter for {own})" if own else ""
    while True:
        raw = read_input(f"Student ID{suffix}: ").strip()
        if raw.lower() == "/cancel":
            raise CancelAction()
        if raw == "" and own:
            raw = own
        ok, error = validator.validate_student_id(raw)
        if not ok:
            print(f"  ! {error}")
            continue
        if own and not allow_other and raw != own:
            print("  ! Regular users can only operate on their own account.")
            raise CancelAction()
        return raw


def _circulation_flow(title, allow_other, action):
    print_title(title)
    sid = _ask_borrower(allow_other)
    bid = prompt_validated("Book ID", validator.validate_book_id)
    ok, message = action(sid, bid)
    print(("  OK: " if ok else "  FAILED: ") + message)


def _check_path(value):
    if not value or not value.strip():
        return False, "File path cannot be empty."
    return True, ""


def print_books(books) -> None:
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Pub. date", "Stock", "Avail", "Reserved"],
        [[b["BookId"], b["BookName"], b["Auth"], b["Category"], b["Publisher"], b["PublishTime"],
          b["NumStorage"], b["NumCanBorrow"], b["NumBookinged"]] for b in books],
    )


def print_users(users) -> None:
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u["StudentId"], u["Name"], "Administrator" if u["IsAdmin"] else "User", u["tel"],
          u["CreateTime"]] for u in users],
    )


def print_user_detail(user) -> None:
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {'Administrator' if user['IsAdmin'] else 'Regular user'}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")


def print_book_detail(book) -> None:
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Title      : {book['BookName']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book['Category'] or '-'}")
    print(f"  Publisher  : {book['Publisher'] or '-'}")
    print(f"  Pub. date  : {book['PublishTime'] or '-'}")
    print(f"  Stock      : {book['NumStorage']}  (available {book['NumCanBorrow']}, reserved {book['NumBookinged']})")


# ---------------------------------------------------------------- main menu

def main_menu() -> None:
    """Top-level menu. Returns when the user confirms exit."""
    while True:
        try:
            run_menu(
                "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
                [
                    ("1", "l", "User login", login_flow),
                    ("2", "r", "User registration", register_flow),
                    ("3", "i", "System information", system_info_screen),
                    ("4", "", "Help information", help_menu),
                ],
                zero_label="Exit system",
            )
        except ReturnToMain:
            continue
        if confirm("Are you sure you want to exit the system?"):
            return


def login_flow() -> None:
    print_title("USER LOGIN")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    password = read_secret("Password: ")
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def register_flow() -> None:
    print_title("NEW USER REGISTRATION  (type /cancel to abort)")
    sid = prompt_validated("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = prompt_validated("Name (1-20 characters)", validator.validate_name)
    while True:
        password = read_secret("Password (6-40 characters): ")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  ! {error}")
            continue
        if read_secret("Confirm password: ") != password:
            print("  ! Passwords do not match. Please try again.")
            continue
        break
    tel = prompt_validated("Contact phone/e-mail (optional)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel)
    print(f"  {message}")


def system_info_screen() -> None:
    print_title("SYSTEM INFORMATION")
    print("  Database mode : SQLite")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in TABLES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
        except DB_ERRORS:
            count = "unavailable"
        print(f"  Table {table:<10}: {count} rows")
    print(f"  Log directory : {FILE_PATHS['log_dir']}")
    print(f"  Backup dir    : {FILE_PATHS['backup_dir']}")
    print(f"  Chart dir     : {FILE_PATHS['charts_dir']}")
    print(f"  Borrow limits : users {BORROW_LIMITS['user']}, administrators {BORROW_LIMITS['admin']}")
    print(f"  Loan period   : {LOAN_PERIOD_DAYS} days")


def help_menu() -> None:
    run_menu(
        "HELP INFORMATION",
        [
            ("1", "i", "Input format instructions", lambda: show_text(INPUT_HELP)),
            ("2", "f", "Function descriptions", lambda: show_text(FUNCTION_HELP)),
            ("3", "k", "Shortcut keys", lambda: show_text(SHORTCUT_HELP)),
        ],
        help_text=GENERAL_HELP,
    )


# ---------------------------------------------------------------- role menus

def user_menu(zero_label: str = "Logout") -> None:
    """Regular user functions: borrow, return, reserve, cancel reservation, query."""
    name = auth_service.current_user["Name"]
    run_menu(
        f"REGULAR USER MENU - {name}",
        [
            ("1", "b", "Borrow a book", lambda: _circulation_flow("BORROW A BOOK", False, borrow_service.borrow_book)),
            ("2", "r", "Return a book", lambda: _circulation_flow("RETURN A BOOK", False, borrow_service.return_book)),
            ("3", "v", "Reserve a book (out of stock)", lambda: _circulation_flow("RESERVE A BOOK", False, borrow_service.reserve_book)),
            ("4", "c", "Cancel a reservation", lambda: _circulation_flow("CANCEL RESERVATION", False, borrow_service.cancel_reservation)),
            ("5", "q", "Query (history, search, book status)", query_menu),
        ],
        zero_label=zero_label,
    )


def query_menu(allow_other: bool = False) -> None:
    run_menu(
        "QUERY",
        [
            ("1", "y", "Circulation history", lambda: _history_flow(allow_other)),
            ("2", "f", "Search books", book_search_menu),
            ("3", "t", "Book status (details and circulation)", _book_status_flow),
        ],
    )


def admin_menu() -> None:
    run_menu(
        f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}",
        [
            ("1", "u", "User management", user_management_menu),
            ("2", "k", "Book management", book_management_menu),
            ("3", "c", "Circulation management", circulation_menu),
            ("4", "s", "System statistics", stats_menu),
            ("5", "d", "Data import/export and backup", data_menu),
            ("6", "g", "Regular user functions", lambda: user_menu(zero_label="Back")),
        ],
        zero_label="Logout",
    )


def user_management_menu() -> None:
    run_menu(
        "USER MANAGEMENT",
        [
            ("1", "l", "List all users", _list_users_screen),
            ("2", "v", "View user details", _view_user_flow),
            ("3", "n", "Register a new user", register_flow),
            ("4", "p", "Update user information", _update_user_flow),
            ("5", "d", "Delete a user", _delete_user_flow),
            ("6", "a", "Change privilege level", _privilege_flow),
        ],
    )


def _list_users_screen() -> None:
    print_title("ALL USERS")
    print_users(user_service.get_all_users())


def _view_user_flow() -> None:
    print_title("VIEW USER")
    sid = prompt_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print_user_detail(user)


def _update_user_flow() -> None:
    print_title("UPDATE USER")
    sid = prompt_validated("Student ID of user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print_user_detail(user)
    print("  Leave a field blank to keep its current value.")
    name = prompt_validated("New name", validator.validate_name, optional=True)
    tel = prompt_validated("New contact", validator.validate_tel, optional=True)
    password = read_secret("New password (blank to keep): ")
    if password == "":
        password = None
    else:
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  ! {error}")
            return
    ok, message = user_service.update_user(sid, name=name, tel=tel, password=password)
    print(f"  {message}")


def _delete_user_flow() -> None:
    print_title("DELETE USER")
    sid = prompt_validated("Student ID of user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print_user_detail(user)
    if not confirm(f"Permanently delete user {sid} and their circulation history?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    print(f"  {message}")


def _privilege_flow() -> None:
    print_title("CHANGE PRIVILEGE LEVEL")
    sid = prompt_validated("Student ID of user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print(f"  Current role: {'Administrator' if user['IsAdmin'] else 'Regular user'}")
    value = prompt_validated(
        "New privilege (1 = administrator, 0 = regular user)",
        lambda v: (True, "") if v in ("0", "1") else (False, "Enter 1 or 0."),
    )
    ok, message = user_service.set_privilege(sid, value == "1")
    print(f"  {message}")


def book_management_menu() -> None:
    run_menu(
        "BOOK MANAGEMENT",
        [
            ("1", "a", "Add a book", _add_book_flow),
            ("2", "u", "Update book information", _update_book_flow),
            ("3", "d", "Delete a book", _delete_book_flow),
            ("4", "s", "Search books", book_search_menu),
            ("5", "t", "Book status", _book_status_flow),
            ("6", "l", "List all books", _list_books_screen),
        ],
    )


def _add_book_flow() -> None:
    print_title("ADD A BOOK")
    title = prompt_validated("Title (1-30 characters)", validator.validate_book_name)
    book_id = prompt_validated("Book ID (1-30, ISBN recommended)", validator.validate_book_id)
    author = prompt_validated("Author (1-20 characters)", validator.validate_author)
    category = prompt_validated("Category (optional, 1-10)", validator.validate_category, optional=True)
    publisher = prompt_validated("Publisher (optional)", validator.validate_publisher, optional=True)
    publish_time = prompt_validated("Publication date (YYYY-MM-DD, optional)",
                                    validator.validate_optional_date, optional=True)
    stock = prompt_validated("Stock quantity (non-negative integer)", validator.validate_quantity)
    ok, message = book_service.add_book(title, book_id, author, category, publisher,
                                        publish_time, int(stock))
    print(f"  {message}")


def _update_book_flow() -> None:
    print_title("UPDATE BOOK")
    bid = prompt_validated("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    print_book_detail(book)
    print("  Leave a field blank to keep its current value.")
    changes = {
        "book_name": prompt_validated("New title", validator.validate_book_name, optional=True),
        "auth": prompt_validated("New author", validator.validate_author, optional=True),
        "category": prompt_validated("New category", validator.validate_category, optional=True),
        "publisher": prompt_validated("New publisher", validator.validate_publisher, optional=True),
        "publish_time": prompt_validated("New publication date (YYYY-MM-DD)",
                                         validator.validate_optional_date, optional=True),
        "num_storage": prompt_validated("New stock quantity", validator.validate_quantity, optional=True),
    }
    changes = {k: v for k, v in changes.items() if v is not None}
    if "num_storage" in changes:
        changes["num_storage"] = int(changes["num_storage"])
    ok, message = book_service.update_book(bid, **changes)
    print(f"  {message}")
    if ok:
        print("  Updated record:")
        print_book_detail(book_service.get_book_by_id(bid))


def _delete_book_flow() -> None:
    print_title("DELETE BOOK")
    bid = prompt_validated("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    print_book_detail(book)
    if not confirm(f"Permanently delete book {bid}?"):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(bid)
    print(f"  {message}")


def _list_books_screen() -> None:
    print_title("ALL BOOKS")
    print_books(book_service.list_books())


def book_search_menu() -> None:
    run_menu(
        "BOOK SEARCH",
        [
            ("1", "t", "Search by title (fuzzy)", lambda: _search_books("title")),
            ("2", "a", "Search by author (exact)", lambda: _search_books("author")),
            ("3", "c", "Search by category", lambda: _search_books("category")),
            ("4", "i", "Search by book ID (exact)", lambda: _search_books("id")),
            ("5", "p", "Search by publisher", lambda: _search_books("publisher")),
        ],
    )


def _search_books(kind: str) -> None:
    labels = {
        "title": "Title keyword",
        "author": "Author name",
        "category": "Category",
        "id": "Book ID",
        "publisher": "Publisher",
    }
    searches = {
        "title": book_service.search_by_title,
        "author": book_service.search_by_author,
        "category": book_service.search_by_category,
        "id": book_service.search_by_book_id,
        "publisher": book_service.search_by_publisher,
    }
    keyword = prompt_validated(labels[kind], validator.validate_search_keyword)
    print_books(searches[kind](keyword))


def _book_status_flow() -> None:
    print_title("BOOK STATUS")
    bid = prompt_validated("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("  ! Book not found.")
        return
    print_book_detail(status["book"])
    print(f"\n  Current loans ({len(status['loans'])}):")
    print_table(["Student ID", "Name", "Borrowed"],
                [[r["StudentId"], r["Name"], r["BorrowTime"]] for r in status["loans"]])
    print(f"\n  Reservation queue ({len(status['reservations'])}):")
    print_table(["Queue #", "Student ID", "Name", "Requested"],
                [[r["QueueNo"], r["StudentId"], r["Name"], r["Requested"]] for r in status["reservations"]])


def _history_flow(allow_other: bool) -> None:
    print_title("CIRCULATION HISTORY")
    sid = _ask_borrower(allow_other)
    history = borrow_service.get_user_history(sid)
    print(f"\n  Currently borrowed ({len(history['borrowed'])}):")
    print_table(
        ["Book ID", "Title", "Borrowed", "Due", "Status"],
        [[r["BookId"], r["BookName"], r["BorrowTime"], r["DueDate"],
          "OVERDUE" if r["Overdue"] else "On loan"] for r in history["borrowed"]],
    )
    print(f"\n  Reservations ({len(history['reservations'])}):")
    print_table(
        ["Book ID", "Title", "Queue #", "Requested"],
        [[r["BookId"], r["BookName"], r["BookingState"], r["BorrowTime"]] for r in history["reservations"]],
    )
    print(f"\n  Returned history ({len(history['returned'])}):")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]] for r in history["returned"]],
    )


def circulation_menu() -> None:
    run_menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "b", "Borrow for a student", lambda: _circulation_flow("BORROW (ADMIN)", True, borrow_service.borrow_book)),
            ("2", "r", "Return for a student", lambda: _circulation_flow("RETURN (ADMIN)", True, borrow_service.return_book)),
            ("3", "v", "Reserve for a student", lambda: _circulation_flow("RESERVE (ADMIN)", True, borrow_service.reserve_book)),
            ("4", "c", "Cancel a reservation", lambda: _circulation_flow("CANCEL RESERVATION (ADMIN)", True, borrow_service.cancel_reservation)),
            ("5", "y", "View a user's circulation history", lambda: _history_flow(True)),
            ("6", "o", "List overdue loans", _overdue_screen),
        ],
    )


def _overdue_screen() -> None:
    print_title("OVERDUE LOANS")
    loans = borrow_service.get_overdue_loans()
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due"],
        [[r["StudentId"], r["Name"], r["BookId"], r["BookName"], r["BorrowTime"], r["DueDate"]]
         for r in loans],
    )


def stats_menu() -> None:
    run_menu(
        "SYSTEM STATISTICS",
        [
            ("1", "s", "System summary", _summary_screen),
            ("2", "l", "Books with insufficient stock", _low_stock_screen),
            ("3", "f", "Circulation frequency ranking", _frequency_screen),
            ("4", "c", "Generate statistical charts (PNG)", _charts_screen),
        ],
    )


def _summary_screen() -> None:
    summary = stats_service.get_summary()
    print_title("SYSTEM SUMMARY")
    print_table(
        ["Metric", "Value"],
        [
            ["Book titles", summary["total_titles"]],
            ["Total copies", summary["total_copies"]],
            ["Available copies", summary["available_copies"]],
            ["Registered users", summary["total_users"]],
            ["Current loans", summary["active_loans"]],
            ["Reservations", summary["reservations"]],
            ["Overdue loans", summary["overdue_loans"]],
            [f"Titles with stock below {LOW_STOCK_THRESHOLD}", summary["low_stock_titles"]],
        ],
    )


def _low_stock_screen() -> None:
    print_title(f"BOOKS WITH INSUFFICIENT STOCK (fewer than {LOW_STOCK_THRESHOLD} copies)")
    print_table(
        ["Title", "Book ID", "Stock", "Available"],
        [[r["BookName"], r["BookId"], r["NumStorage"], r["NumCanBorrow"]]
         for r in stats_service.get_low_stock_books()],
    )


def _frequency_screen() -> None:
    print_title("CIRCULATION FREQUENCY (most circulated first)")
    rows = stats_service.get_circulation_frequency()
    print_table(
        ["Rank", "Book ID", "Title", "Times circulated"],
        [[i, r["BookId"], r["BookName"], r["times"]] for i, r in enumerate(rows, start=1)],
    )


def _charts_screen() -> None:
    print_title("GENERATE CHARTS")
    try:
        from utils.chart_generator import chart_generator
    except ImportError:
        print("  ! matplotlib is not installed; charts cannot be generated.")
        return
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("  ! No chart could be generated (no data, or an error occurred).")
        return
    for path in paths:
        print(f"  Saved: {path}")


def data_menu() -> None:
    run_menu(
        "DATA IMPORT / EXPORT AND BACKUP",
        [
            ("1", "e", "Export users (CSV)", _export_users_flow),
            ("2", "x", "Export books (JSON)", _export_books_flow),
            ("3", "i", "Import users (JSON or CSV)", lambda: _import_flow("users")),
            ("4", "k", "Import books (JSON or CSV)", lambda: _import_flow("books")),
            ("5", "b", "Create a backup now", _backup_flow),
            ("6", "r", "Restore from a backup", _restore_flow),
            ("7", "l", "List backup files", _list_backups_screen),
        ],
    )


def _export_users_flow() -> None:
    path = data_io_service.export_users_csv()
    print(f"  Users exported to {path}" if path else "  ! Export failed. See logs/system.log.")


def _export_books_flow() -> None:
    path = data_io_service.export_books_json()
    print(f"  Books exported to {path}" if path else "  ! Export failed. See logs/system.log.")


def _import_flow(kind: str) -> None:
    print_title(f"IMPORT {kind.upper()}")
    print("  Supported formats: .json (list of records) or .csv (with header row).")
    path = prompt_validated("File path", _check_path)
    if kind == "users":
        ok, message = data_io_service.import_users(path)
    else:
        ok, message = data_io_service.import_books(path)
    print(f"  {message}" if ok else f"  ! {message}")


def _backup_flow() -> None:
    path = backup_service.create_backup()
    print(f"  Backup created: {path}" if path else "  ! Backup failed. See logs/system.log.")


def _list_backups_screen() -> None:
    print_title("BACKUP FILES")
    backups = backup_service.list_backups()
    print_table(["No.", "File"], [[i, p] for i, p in enumerate(backups, start=1)])


def _restore_flow() -> None:
    print_title("RESTORE FROM BACKUP")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found in the backup directory.")
        return
    print_table(["No.", "File"], [[i, p] for i, p in enumerate(backups, start=1)])
    choice = prompt_validated(
        "Enter the backup number",
        lambda v: (True, "") if v.isdigit() and 1 <= int(v) <= len(backups)
        else (False, f"Enter a number between 1 and {len(backups)}."),
    )
    path = backups[int(choice) - 1]
    print("  WARNING: the current database will be overwritten (a safety backup is made first).")
    if not confirm("Restore from the selected backup?"):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_backup(path)
    print("  Restore completed successfully." if ok else "  ! Restore failed. See logs/system.log.")
