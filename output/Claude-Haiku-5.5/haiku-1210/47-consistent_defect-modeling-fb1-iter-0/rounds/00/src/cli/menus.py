"""Multi-level command-line menus: main -> role menus -> functional submenus."""
from cli.console import ExitRequested, ask, ask_password, confirm, print_table, read_line, run_action, run_menu
from config.database_mode import db_mode_manager
from config.settings import (
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_SAME_BOOK_BORROW,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import db_manager, report_database_status
from utils.validators import validator


# ----- shared helpers --------------------------------------------------------
def _show(result):
    ok, msg = result
    print(f"  {'[OK]' if ok else '[FAILED]'} {msg}")


def _is_admin():
    if auth_service.is_admin():
        return True
    print("  Permission denied: administrator rights are required.")
    return False


def _print_books(books):
    rows = [[b.book_id, b.book_name, b.author, b.category or "-", b.publisher or "-",
             b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booked] for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                 "Stock", "Available", "Reserved"], rows)
    print(f"  {len(books)} book(s) found.")


def _print_loans(rows):
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
        [[r["StudentId"], r["Name"] or "-", r["BookId"], r["BookName"] or "-", r["BorrowTime"],
          r["due_date"], "OVERDUE" if r["overdue"] else "On loan"] for r in rows],
    )


def _print_circulation(student_id):
    data = borrow_service.get_user_circulation(student_id)
    if data is None:
        print("  Student ID not found.")
        return
    print("  -- Currently borrowed --")
    print_table(["Book ID", "Title", "Borrowed", "Due date", "Status"],
                [[r["BookId"], r["BookName"] or "-", r["BorrowTime"], r["due_date"],
                  "OVERDUE" if r["overdue"] else "On loan"] for r in data["current"]])
    print("  -- Reservations --")
    print_table(["Book ID", "Title", "Queue position"],
                [[r["BookId"], r["BookName"] or "-", r["BookingState"]] for r in data["reservations"]])
    print("  -- Returned history --")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["BookId"], r["BookName"] or "-", r["BorrowTime"], r["ReturnTime"] or "-"]
                 for r in data["history"]])


# ----- public actions (no login required) -----------------------------------
def login_action():
    sid = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, msg = auth_service.login(sid, password)
    print(f"  {msg}")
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


def register_action():
    print("  -- New user registration --")
    sid = ask("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_password("Password (6-40 characters)", validator.validate_password)
    confirm_password = ask_password("Confirm password")
    if password != confirm_password:
        print("  [FAILED] Passwords do not match.")
        return
    tel = ask("Contact (phone or email)", validator.validate_tel, required=False)
    _show(user_service.register_user(sid, name, password, tel))


def public_borrow_action():
    print("  Borrowing does not require login; enter the borrower's student ID.")
    sid = ask("Student ID", validator.validate_student_id)
    bid = ask("Book ID", validator.validate_book_id)
    _show(borrow_service.borrow_book(sid, bid))


SEARCH_TYPES = {
    "1": ("title (fuzzy match)", book_service.search_by_title),
    "2": ("author (exact)", book_service.search_by_author),
    "3": ("category", book_service.search_by_category),
    "4": ("book ID (exact)", book_service.search_by_book_id),
    "5": ("publisher", book_service.search_by_publisher),
}


def search_books_action():
    print("  Search by: 1) title (fuzzy)  2) author  3) category  4) book ID  5) publisher")
    choice = ask("Search type (1-5)", lambda v: (v in SEARCH_TYPES, "Enter a number from 1 to 5."))
    label, search = SEARCH_TYPES[choice]
    keyword = ask(f"Enter {label}", lambda v: (len(v) <= 30, "Keyword cannot exceed 30 characters."))
    _print_books(search(keyword))


def book_status_action():
    bid = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        return
    book = status["book"]
    print(f"  Title: {book.book_name}   Book ID: {book.book_id}   Author: {book.author}")
    print(f"  Category: {book.category or '-'}   Publisher: {book.publisher or '-'}   "
          f"Published: {book.publish_time or '-'}")
    print(f"  Stock: {book.num_storage}   Available: {book.num_can_borrow}   "
          f"Reserved: {book.num_booked}   Total borrows: {status['total_borrows']}")
    print("  -- Current loans --")
    print_table(["Student ID", "Name", "Borrowed"],
                [[r["StudentId"], r["Name"] or "-", r["BorrowTime"]] for r in status["loans"]])
    print("  -- Reservation queue --")
    print_table(["Queue", "Student ID", "Name"],
                [[r["BookingState"], r["StudentId"], r["Name"] or "-"] for r in status["reservations"]])


def history_action():
    user = auth_service.current_user
    if user is None:
        sid = ask("Student ID", validator.validate_student_id)
    else:
        sid = user.student_id
    _print_circulation(sid)


# ----- regular user functions ------------------------------------------------
def borrow_action():
    user = auth_service.current_user
    bid = ask("Book ID", validator.validate_book_id)
    _show(borrow_service.borrow_book(user.student_id, bid))


def return_action():
    user = auth_service.current_user
    bid = ask("Book ID", validator.validate_book_id)
    _show(borrow_service.return_book(user.student_id, bid))


def reserve_action():
    user = auth_service.current_user
    bid = ask("Book ID", validator.validate_book_id)
    _show(borrow_service.reserve_book(user.student_id, bid))


def query_menu():
    run_menu("Query", [
        ("s", "Search books", search_books_action),
        ("d", "Book status (detail and circulation)", book_status_action),
        ("m", "My circulation history", history_action),
    ])


def user_menu():
    run_menu("User Menu", [
        ("b", "Borrow a book", borrow_action),
        ("r", "Return a book", return_action),
        ("v", "Reserve a book (when out of stock)", reserve_action),
        ("i", "Query (search / book status / history)", query_menu),
    ], back_label="Logout")


# ----- administrator: user management ---------------------------------------
def list_users_action():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, "Administrator" if u.is_administrator else "Regular user",
                  u.tel or "-", u.create_time or "-"] for u in users])


def add_user_action():
    sid = ask("Student ID", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_password("Password (6-40 characters)", validator.validate_password)
    tel = ask("Contact (phone or email)", validator.validate_tel, required=False)
    is_admin = confirm("Grant administrator privilege?")
    _show(user_service.add_user(sid, name, password, tel=tel, is_admin=is_admin))


def edit_user_action():
    sid = ask("Student ID of the user to edit", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    print(f"  Editing {user.name} ({user.student_id}). Press Enter to keep a value.")
    name = ask("New name", validator.validate_name, required=False)
    tel = ask("New contact", validator.validate_tel, required=False)
    password = ask_password("New password (Enter to keep)", validator.validate_password, allow_empty=True)
    _show(user_service.update_user(sid, name=name, tel=tel, password=password))


def delete_user_action():
    sid = ask("Student ID of the user to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    if not confirm(f"Delete user {user.name} ({sid}) and all of their records?"):
        print("  Deletion cancelled.")
        return
    _show(user_service.delete_user(sid))


def change_permission_action():
    sid = ask("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    print(f"  Current role: {'Administrator' if user.is_administrator else 'Regular user'}")
    make_admin = confirm(f"Set {sid} as an administrator? (No = regular user)")
    _show(user_service.set_admin_flag(sid, make_admin))


def import_users_action():
    path = ask("Path to a .json or .csv user file")
    _show(import_export_service.import_users(path))


def export_users_action():
    path = ask("Output path (Enter for default in data/export)", required=False)
    _show(import_export_service.export_users(path))


def user_management_menu():
    if not _is_admin():
        return
    run_menu("User Management", [
        ("l", "List all users", list_users_action),
        ("a", "Add user", add_user_action),
        ("e", "Edit user information", edit_user_action),
        ("x", "Delete user", delete_user_action),
        ("p", "Change permission level", change_permission_action),
        ("i", "Import users (JSON/CSV)", import_users_action),
        ("o", "Export users (CSV)", export_users_action),
    ])


# ----- administrator: book management ---------------------------------------
def add_book_action():
    name = ask("Title", validator.validate_book_name)
    bid = ask("Book ID", validator.validate_book_id)
    author = ask("Author", validator.validate_author)
    category = ask("Category", validator.validate_category, required=False)
    publisher = ask("Publisher", validator.validate_publisher, required=False)
    publish_time = ask("Publication date (YYYY-MM-DD)", validator.validate_date, required=False)
    stock = ask("Stock quantity", validator.validate_non_negative_int)
    _show(book_service.add_book(name, bid, author, category, publisher, publish_time, int(stock)))


def update_book_action():
    bid = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        return
    print(f"  Current: '{book.book_name}' by {book.author}, stock {book.num_storage}, "
          f"available {book.num_can_borrow}. Press Enter to keep a value.")
    changes = {
        "book_name": ask("New title", validator.validate_book_name, required=False),
        "author": ask("New author", validator.validate_author, required=False),
        "category": ask("New category", validator.validate_category, required=False),
        "publisher": ask("New publisher", validator.validate_publisher, required=False),
        "publish_time": ask("New publication date", validator.validate_date, required=False),
        "num_storage": ask("New total stock", validator.validate_non_negative_int, required=False),
    }
    changes = {key: value for key, value in changes.items() if value is not None}
    _show(book_service.update_book(bid, **changes))


def delete_book_action():
    bid = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        return
    if not confirm(f"Delete '{book.book_name}' (ID {bid})?"):
        print("  Deletion cancelled.")
        return
    _show(book_service.delete_book(bid))


def list_books_action():
    _print_books(book_service.get_all_books())


def import_books_action():
    path = ask("Path to a .json or .csv book file")
    _show(import_export_service.import_books(path))


def export_books_action():
    path = ask("Output path (Enter for default in data/export)", required=False)
    _show(import_export_service.export_books(path))


def book_management_menu():
    if not _is_admin():
        return
    run_menu("Book Management", [
        ("a", "Add book", add_book_action),
        ("e", "Update book", update_book_action),
        ("x", "Delete book", delete_book_action),
        ("l", "List all books", list_books_action),
        ("s", "Search books", search_books_action),
        ("d", "Book status", book_status_action),
        ("i", "Batch import books (JSON/CSV)", import_books_action),
        ("o", "Export books (JSON)", export_books_action),
    ])


# ----- administrator: circulation management --------------------------------
def active_loans_action():
    _print_loans(borrow_service.get_all_active_loans())


def overdue_loans_action():
    _print_loans([r for r in borrow_service.get_all_active_loans() if r["overdue"]])


def reservations_action():
    print_table(["Book ID", "Queue", "Student ID", "Name"],
                [[r["BookId"], r["BookingState"], r["StudentId"], r["Name"] or "-"]
                 for r in borrow_service.get_all_reservations()])


def circulation_menu():
    if not _is_admin():
        return
    run_menu("Circulation Management", [
        ("a", "View all active loans", active_loans_action),
        ("o", "View overdue loans", overdue_loans_action),
        ("r", "View reservation queues", reservations_action),
    ])


# ----- administrator: statistics --------------------------------------------
def overview_action():
    summary = statistics_service.get_summary()
    if summary is None:
        print("  Statistics are unavailable right now.")
        return
    print(f"  Book titles: {summary['total_books']}   Total copies: {summary['total_copies']}")
    print(f"  Registered users: {summary['total_users']}   Active loans: {summary['active_loans']}   "
          f"Reservations: {summary['reservations']}")


def low_stock_action():
    rows = statistics_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print(f"  Books with stock below {LOW_STOCK_THRESHOLD}:")
    print_table(["Title", "Book ID", "Current stock"],
                [[r["book_name"], r["book_id"], r["num_storage"]] for r in rows])


def frequency_action():
    rows = statistics_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times circulated"],
                [[i, r["book_id"], r["book_name"], r["times"]] for i, r in enumerate(rows, start=1)])


def charts_action():
    paths = statistics_service.generate_charts()
    if not paths:
        print("  [FAILED] No charts were generated (no data or matplotlib error).")
        return
    for path in paths:
        print(f"  [OK] Chart saved: {path}")


def statistics_menu():
    if not _is_admin():
        return
    run_menu("System Statistics", [
        ("o", "Overview", overview_action),
        ("l", "Low-stock books", low_stock_action),
        ("f", "Circulation frequency", frequency_action),
        ("c", "Generate charts (PNG)", charts_action),
    ])


# ----- administrator: data management ---------------------------------------
def backup_action():
    path = backup_service.backup_database()
    if path:
        print(f"  [OK] Backup created: {path}")
    else:
        print("  [FAILED] Backup could not be created. See logs/system.log.")


def list_backups_action():
    backups = backup_service.list_backups()
    print_table(["No.", "Backup file"], [[i, b] for i, b in enumerate(backups, start=1)])


def restore_action():
    backups = backup_service.list_backups()
    if backups:
        list_backups_action()
    path = ask("Backup file path (or the number from the list)")
    if path.isdigit() and backups and 1 <= int(path) <= len(backups):
        path = backups[int(path) - 1]
    if not confirm("Restoring replaces the current database. Continue?"):
        print("  Restore cancelled.")
        return
    if backup_service.restore_database(path):
        print("  [OK] Database restored from backup.")
    else:
        print("  [FAILED] Restore failed: the file is missing or is not a valid backup.")


def import_file_action():
    kind = ask("Import type: u = users, b = books", lambda v: (v.lower() in ("u", "b"), "Enter u or b."))
    path = ask("Path to a .json or .csv file")
    if kind.lower() == "u":
        _show(import_export_service.import_users(path))
    else:
        _show(import_export_service.import_books(path))


def data_menu():
    if not _is_admin():
        return
    run_menu("Data Management", [
        ("b", "Create backup now", backup_action),
        ("r", "Restore from backup", restore_action),
        ("l", "List backups", list_backups_action),
        ("u", "Export users (CSV, no passwords)", export_users_action),
        ("k", "Export books (JSON)", export_books_action),
        ("i", "Import data file (JSON/CSV)", import_file_action),
    ])


# ----- system information and help -----------------------------------------
def system_info_action():
    print(f"  Database mode: {db_mode_manager.current_mode}")
    report_database_status()
    print(f"  Backups available: {len(backup_service.list_backups())} (folder: {FILE_PATHS['backup_dir']})")
    print(f"  Log directory: {FILE_PATHS['log_dir']}")
    print(f"  Borrow limits: regular users {MAX_BORROW_REGULAR}, administrators {MAX_BORROW_ADMIN}; "
          f"max {MAX_SAME_BOOK_BORROW} copies of one book; loan period {LOAN_PERIOD_DAYS} days.")


def help_formats():
    print("  Student ID: 1-20 letters or digits, no special characters.")
    print("  Name: 1-20 characters; Chinese or English letters, spaces, dots and hyphens.")
    print("  Password: 6-40 characters (stored as an MD5 hash).")
    print("  Contact (optional): phone number (digits, +, -, spaces, parentheses) or an email, max 30.")
    print("  Book ID: 1-30 characters, unique (ISBN recommended).")
    print("  Title: 1-30 characters; Author: 1-20; Category (optional): 1-10; Publisher (optional): 1-30.")
    print("  Publication date: YYYY-MM-DD (must be a valid calendar date).")
    print("  Stock quantity: non-negative whole number.")
    print("  Import files: .json (a list of objects) or .csv (header row). User keys: student_id, name,")
    print("  password, tel, is_admin. Book keys: book_name, book_id, author, category, publisher,")
    print("  publish_time, num_storage.")


def help_functions():
    print("  Register: create a regular user account.   Login: access your role's menu.")
    print("  Borrow: borrow one copy (no login needed on the main menu).")
    print("  Return: return one of your borrowed copies; the reservation queue is processed.")
    print("  Reserve: join the queue for a book that is out of stock.")
    print("  Query: search books by title, author, category, book ID or publisher; view book status.")
    print("  Administrators: user management, book management, circulation, statistics,")
    print("  backup/restore, data import and export, and all regular user functions.")


def help_shortcuts():
    show_shortcuts = [
        "Main menu: l login, r register, b borrow, s search, i info, p help",
        "User menu: b borrow, r return, v reserve, i query",
        "Administrator menu: u users, k books, c circulation, s statistics, d data, f regular functions, i info",
        "Every menu: 0 or q goes back, h shows shortcut help, /cancel aborts the current form",
    ]
    for line in show_shortcuts:
        print(f"  {line}")


def help_rules():
    print(f"  Regular users may hold up to {MAX_BORROW_REGULAR} books; administrators up to {MAX_BORROW_ADMIN}.")
    print(f"  A user may hold at most {MAX_SAME_BOOK_BORROW} copies of the same book.")
    print(f"  Loan period: {LOAN_PERIOD_DAYS} days; loans past the due date are shown as OVERDUE.")
    print("  Reservations are only accepted when a book has no copies available.")
    print("  Books with circulation records cannot be deleted; users with unreturned books cannot be deleted.")


def help_menu():
    run_menu("Help", [
        ("f", "Input format instructions", help_formats),
        ("d", "Function descriptions", help_functions),
        ("k", "Shortcut keys", help_shortcuts),
        ("r", "Business rules", help_rules),
    ])


# ----- menus that depend on the role ----------------------------------------
def admin_menu():
    if not _is_admin():
        return
    run_menu("Administrator Menu", [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics", statistics_menu),
        ("d", "Data backup / import / export", data_menu),
        ("f", "Regular user functions", user_menu),
        ("i", "System information", system_info_action),
    ], back_label="Logout")


def run_main_menu():
    run_menu("Library Management System - Main Menu", [
        ("l", "Login", login_action),
        ("r", "Register new user", register_action),
        ("b", "Borrow a book (no login, enter student ID)", public_borrow_action),
        ("s", "Search books", search_books_action),
        ("i", "System information", system_info_action),
        ("p", "Help", help_menu),
    ], back_label="Exit system")
