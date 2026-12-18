"""Multi-level command-line menus: main, user, administrator and sub-menus."""
import os

from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.console import (
    CancelInput,
    confirm,
    pause,
    print_result,
    print_title,
    prompt,
    prompt_password,
    prompt_validated,
    read_secret,
    run_menu,
)
from utils.database import db_manager
from utils.validators import validator


# ----- helpers ---------------------------------------------------------------
def _current_student_id():
    user = auth_service.current_user
    return user.student_id if user else None


def _is_admin():
    user = auth_service.current_user
    return user is not None and user.is_administrator


def _require_admin():
    if not _is_admin():
        print_result(False, "Administrator privileges are required for this function.")
        return False
    return True


def _cut(text, width):
    text = "-" if text is None or text == "" else str(text)
    return text if len(text) <= width else text[: width - 2] + ".."


def print_books(books):
    if not books:
        print("No matching books found.")
        return
    header = f"{'Book ID':<16}{'Title':<30}{'Author':<18}{'Category':<12}{'Stock':>6}{'Avail':>7}{'Queue':>7}"
    print(header)
    print("-" * len(header))
    for book in books:
        print(
            f"{_cut(book.book_id, 15):<16}{_cut(book.book_name, 28):<30}{_cut(book.author, 16):<18}"
            f"{_cut(book.category, 10):<12}{book.num_storage:>6}{book.num_can_borrow:>7}{book.num_booked:>7}"
        )


def print_users(users):
    if not users:
        print("No users found.")
        return
    header = f"{'Student ID':<16}{'Name':<22}{'Role':<16}{'Contact':<26}{'Created':<20}"
    print(header)
    print("-" * len(header))
    for user in users:
        print(
            f"{_cut(user.student_id, 15):<16}{_cut(user.name, 20):<22}{user.role_name:<16}"
            f"{_cut(user.tel, 24):<26}{_cut(user.create_time, 19):<20}"
        )


def print_loans(loans):
    if not loans:
        print("  (none)")
        return
    for loan in loans:
        if loan.return_time:
            status = f"returned {loan.return_time}"
        elif loan.is_overdue():
            status = f"OVERDUE (due {loan.due_date})"
        else:
            status = f"due {loan.due_date}"
        print(
            f"  {_cut(loan.book_id, 15):<16} {_cut(loan.book_name, 26):<27} "
            f"student {_cut(loan.student_id, 12):<13} borrowed {loan.borrow_time}  {status}"
        )


# ----- main menu -------------------------------------------------------------
def main_menu():
    run_menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            ("1", "l", "User login", login_flow),
            ("2", "r", "User registration", register_flow),
            ("3", "i", "System information", system_info),
            ("4", "h", "Help information", help_menu),
        ],
        back_label="Exit system",
    )


def login_flow():
    print_title("USER LOGIN")
    print("Enter 0 at the student ID prompt to return to the main menu.")
    student_id = prompt_validated("Student ID", validator.validate_student_id)
    password = read_secret("Password (input hidden): ")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        pause()
        return
    try:
        if auth_service.current_user.is_administrator:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def register_flow():
    print_title("USER REGISTRATION")
    print("Enter 0 at any prompt to cancel.")
    student_id = prompt_validated("Student ID (letters and digits, max 20)", validator.validate_student_id)
    name = prompt_validated("Name (1-20 characters)", validator.validate_name)
    password = prompt_password("Password")
    tel = prompt_validated("Contact (phone or email, optional)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel)
    print_result(ok, message)
    pause()


def system_info():
    print_title("SYSTEM INFORMATION")
    print(f"Version:          {APP_VERSION}")
    print(f"Database mode:    {db_mode_manager.get_mode()}")
    print(f"Database file:    {db_manager.db_path}")
    print(f"Log file:         {os.path.join(FILE_PATHS['log_dir'], 'system.log')}")
    print(f"Charts directory: {FILE_PATHS['charts_dir']}")
    print(f"Backup directory: {FILE_PATHS['backup_dir']}")
    print(f"Loan period:      {LOAN_PERIOD_DAYS} days; max loans per user: {MAX_BORROW_LIMIT}")
    summary = statistics_service.get_summary()
    if summary:
        print(f"Books: {summary['total_books']}  Copies: {summary['total_copies']}  Users: {summary['total_users']}")
        print(f"Active loans: {summary['active_loans']}  Active reservations: {summary['active_reservations']}")
    pause()


def help_menu():
    run_menu(
        "HELP INFORMATION",
        [
            ("1", "i", "Input format instructions", show_input_help),
            ("2", "f", "Function descriptions", show_function_help),
            ("3", "k", "Shortcut keys", show_shortcut_help),
        ],
        back_label="Back",
    )


def show_input_help():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print("Student ID : letters and digits only, 1-20 characters, no spaces or symbols.")
    print("Name       : 1-20 characters; letters (Chinese or English), digits, spaces, . - '")
    print("Password   : cannot be empty; typed without echo; stored as an MD5 hash.")
    print("Contact    : optional; phone number (digits, +, -, spaces) or email address; max 30.")
    print("Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended), must be unique.")
    print("Title      : 1-30 characters.   Author: 1-20 characters.")
    print("Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.")
    print("Dates      : YYYY-MM-DD (for example 2024-03-15).")
    print("Stock      : non-negative whole number.")
    print("Files      : .json or .csv for import; full path to the file.")
    pause()


def show_function_help():
    print_title("FUNCTION DESCRIPTIONS")
    print("Regular users : borrow, return, reserve (queue) and query books and personal records.")
    print("Administrators: user management, book management, circulation management,")
    print("                system statistics and charts, data import/export, backup and restore.")
    print(f"Borrowing     : up to {MAX_BORROW_LIMIT} books at a time, {LOAN_PERIOD_DAYS}-day loan period.")
    print(f"Low stock     : books with fewer than {LOW_STOCK_THRESHOLD} available copies are flagged.")
    print("Reservations  : possible when all copies are out; the queue is served in order on return.")
    pause()


def show_shortcut_help():
    print_title("SHORTCUT KEYS")
    print("Type the number shown in a menu, or its letter shortcut, then press Enter.")
    print("0 or q : go back to the previous menu (or exit from the main menu).")
    print("0      : cancel the current operation at any input prompt.")
    print("Examples in the main menu: l = login, r = register, i = info, h = help.")
    pause()


# ----- regular user menu -----------------------------------------------------
def user_menu():
    if _current_student_id() is None:
        print_result(False, "You must be logged in to use this menu.")
        return
    user = auth_service.current_user
    run_menu(
        f"USER MENU - {user.name} ({user.student_id})",
        [
            ("1", "b", "Borrow a book", borrow_action),
            ("2", "t", "Return a book", return_action),
            ("3", "v", "Reservations (reserve / cancel)", reservation_menu),
            ("4", "s", "Query books and my records", query_menu),
        ],
        back_label="Back",
    )


def borrow_action():
    print_title("BORROW A BOOK")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    print_result(ok, message)
    pause()


def return_action():
    print_title("RETURN A BOOK")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    print_result(ok, message)
    pause()


def reservation_menu():
    run_menu(
        "RESERVATIONS",
        [
            ("1", "r", "Reserve an out-of-stock book", reserve_action),
            ("2", "c", "Cancel my reservation", cancel_reservation_action),
        ],
        back_label="Back",
    )


def reserve_action():
    print_title("RESERVE A BOOK")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    print_result(ok, message)
    pause()


def cancel_reservation_action():
    print_title("CANCEL RESERVATION")
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
    print_result(ok, message)
    pause()


def query_menu():
    run_menu(
        "QUERY BOOKS AND RECORDS",
        [
            ("1", "t", "Search by title (fuzzy match)", _search_action("title", "Title keyword")),
            ("2", "a", "Search by author (exact match)", _search_action("author", "Author name")),
            ("3", "c", "Search by category", _search_action("category", "Category")),
            ("4", "i", "Search by book ID", _search_action("book_id", "Book ID")),
            ("5", "p", "Search by publisher", _search_action("publisher", "Publisher")),
            ("6", "l", "List all books", list_books_action),
            ("7", "s", "Book status and circulation", book_status_action),
            ("8", "m", "My circulation history", my_history_action),
        ],
        back_label="Back",
    )


def _search_action(param, label):
    def action():
        value = prompt_validated(label, validator.validate_search_text)
        print_books(book_service.search_books(**{param: value}))
        pause()

    return action


def list_books_action():
    print_books(book_service.get_all_books())
    pause()


def book_status_action(show_borrowers=False):
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print_result(False, "Book not found.")
        pause()
        return
    book = status["book"]
    print_title(f"BOOK STATUS - {book.book_name}")
    print(f"Book ID:    {book.book_id}")
    print(f"Author:     {book.author}")
    print(f"Category:   {book.category or '-'}")
    print(f"Publisher:  {book.publisher or '-'}")
    print(f"Published:  {book.publish_time or '-'}")
    print(f"Copies:     {book.num_storage} total, {book.num_can_borrow} available")
    print(f"Active loans: {len(status['active_loans'])}")
    print(f"Reservations: {len(status['reservation_queue'])}")
    if show_borrowers:
        for loan in status["active_loans"]:
            print(f"  on loan to {loan['StudentId']} since {loan['BorrowTime']}")
        for entry in status["reservation_queue"]:
            print(f"  queue #{entry['BookingState']}: student {entry['StudentId']}")
    pause()


def my_history_action():
    records = borrow_service.get_user_circulation(_current_student_id())
    if records is None:
        print_result(False, "Could not load your records. Please try again later.")
        pause()
        return
    print_title("MY CIRCULATION HISTORY")
    print("[Currently borrowed]")
    print_loans(records["current"])
    print("\n[Reservation queue]")
    if not records["reservations"]:
        print("  (none)")
    for entry in records["reservations"]:
        print(f"  {_cut(entry.book_id, 15):<16} {_cut(entry.book_name, 26):<27} queue position {entry.booking_state}")
    print("\n[Past returns]")
    print_loans(records["history"])
    pause()


# ----- administrator menu ----------------------------------------------------
def admin_menu():
    if not _require_admin():
        return
    run_menu(
        "ADMINISTRATOR MENU",
        [
            ("1", "u", "User management", user_management_menu),
            ("2", "k", "Book management", book_management_menu),
            ("3", "c", "Circulation management", circulation_menu),
            ("4", "s", "System statistics and charts", statistics_menu),
            ("5", "d", "Data import/export and backup", data_menu),
            ("6", "r", "Regular user functions", user_menu),
        ],
        back_label="Logout",
    )


def user_management_menu():
    if not _require_admin():
        return
    run_menu(
        "USER MANAGEMENT",
        [
            ("1", "l", "List all users", list_users_action),
            ("2", "v", "View user details", view_user_action),
            ("3", "a", "Add a new user", register_flow),
            ("4", "e", "Edit user information", edit_user_action),
            ("5", "d", "Delete user (confirmation required)", delete_user_action),
            ("6", "p", "Change user permission level", set_role_action),
        ],
        back_label="Back",
    )


def list_users_action():
    if not _require_admin():
        return
    print_title("ALL USERS")
    print_users(user_service.get_all_users())
    pause()


def _prompt_existing_user(label="Student ID"):
    student_id = prompt_validated(label, validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
    return user


def view_user_action():
    if not _require_admin():
        return
    user = _prompt_existing_user()
    if user is not None:
        print_title("USER DETAILS")
        print(f"Student ID: {user.student_id}")
        print(f"Name:       {user.name}")
        print(f"Role:       {user.role_name}")
        print(f"Contact:    {user.tel or '-'}")
        print(f"Created:    {user.create_time}")
        print(f"Updated:    {user.update_time}")
    pause()


def edit_user_action():
    if not _require_admin():
        return
    user = _prompt_existing_user("Student ID of the user to edit")
    if user is None:
        pause()
        return
    print("Press Enter to keep the current value.")
    name = prompt_validated(f"New name [{user.name}]", validator.validate_name, optional=True)
    tel = prompt_validated(f"New contact [{user.tel or '-'}]", validator.validate_tel, optional=True)
    password = prompt_password("New password") if confirm("Change the password?") else None
    if name is None and tel is None and password is None:
        print("No changes were made.")
        pause()
        return
    ok, message = user_service.update_user(user.student_id, name=name, password=password, tel=tel)
    print_result(ok, message)
    pause()


def delete_user_action():
    if not _require_admin():
        return
    student_id = prompt_validated("Student ID of the user to delete", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print_result(False, "User not found.")
        pause()
        return
    if not confirm(f"Are you sure you want to delete user '{student_id}'? This cannot be undone."):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id, acting_student_id=_current_student_id())
    print_result(ok, message)
    pause()


def set_role_action():
    if not _require_admin():
        return
    user = _prompt_existing_user("Student ID of the user")
    if user is None:
        pause()
        return
    print(f"Current role: {user.role_name}")
    target_admin = not user.is_administrator
    if not target_admin and user.student_id == _current_student_id():
        print_result(False, "You cannot revoke your own administrator rights.")
        pause()
        return
    action_text = "grant administrator rights to" if target_admin else "change to regular user:"
    if not confirm(f"Do you want to {action_text} '{user.student_id}'?"):
        print("Permission change cancelled.")
        pause()
        return
    ok, message = user_service.set_admin_role(user.student_id, target_admin)
    print_result(ok, message)
    pause()


def book_management_menu():
    if not _require_admin():
        return
    run_menu(
        "BOOK MANAGEMENT",
        [
            ("1", "a", "Add a new book", add_book_action),
            ("2", "u", "Update book information", update_book_action),
            ("3", "d", "Delete book (confirmation required)", delete_book_action),
            ("4", "s", "Search books", query_menu),
            ("5", "l", "List all books", list_books_action),
            ("6", "t", "Book status (with borrowers)", lambda: book_status_action(show_borrowers=True)),
        ],
        back_label="Back",
    )


def add_book_action():
    if not _require_admin():
        return
    print_title("ADD A NEW BOOK")
    print("Enter 0 at any prompt to cancel. Optional fields may be left blank.")
    book_name = prompt_validated("Title (1-30 characters)", validator.validate_book_name)
    book_id = prompt_validated("Book ID (ISBN recommended, max 30)", validator.validate_book_id)
    author = prompt_validated("Author (1-20 characters)", validator.validate_author)
    category = prompt_validated("Category (optional, max 10)", validator.validate_category, optional=True)
    publisher = prompt_validated("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    publish_time = prompt_validated(
        "Publication date (optional, YYYY-MM-DD)", validator.validate_optional_date, optional=True
    )
    stock = prompt_validated("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    ok, message = book_service.add_book(
        book_name, book_id, author, category, publisher, publish_time, int(stock)
    )
    print_result(ok, message)
    pause()


def update_book_action():
    if not _require_admin():
        return
    book_id = prompt_validated("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        pause()
        return
    print(f"Editing '{book.book_name}'. Press Enter to keep the current value.")
    name = prompt_validated(f"Title [{book.book_name}]", validator.validate_book_name, optional=True)
    author = prompt_validated(f"Author [{book.author}]", validator.validate_author, optional=True)
    category = prompt_validated(f"Category [{book.category or '-'}]", validator.validate_category, optional=True)
    publisher = prompt_validated(f"Publisher [{book.publisher or '-'}]", validator.validate_publisher, optional=True)
    publish_time = prompt_validated(
        f"Publication date [{book.publish_time or '-'}]", validator.validate_optional_date, optional=True
    )
    stock = prompt_validated(
        f"Stock quantity [{book.num_storage}]", validator.validate_non_negative_int, optional=True
    )
    ok, message = book_service.update_book(
        book_id,
        book_name=name,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=int(stock) if stock is not None else None,
    )
    print_result(ok, message)
    pause()


def delete_book_action():
    if not _require_admin():
        return
    book_id = prompt_validated("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_result(False, "Book not found.")
        pause()
        return
    if not confirm(f"Are you sure you want to delete '{book.book_name}' ({book_id})? This cannot be undone."):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)
    pause()


def circulation_menu():
    if not _require_admin():
        return
    run_menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "a", "View active loans", active_loans_action),
            ("2", "r", "View reservation queues", reservation_queue_action),
            ("3", "o", "View overdue loans", overdue_action),
            ("4", "f", "Process a return for a student", forced_return_action),
        ],
        back_label="Back",
    )


def active_loans_action():
    if not _require_admin():
        return
    print_title("ACTIVE LOANS")
    print_loans(borrow_service.get_active_loans())
    pause()


def overdue_action():
    if not _require_admin():
        return
    print_title(f"OVERDUE LOANS (more than {LOAN_PERIOD_DAYS} days)")
    print_loans(borrow_service.get_overdue_loans())
    pause()


def reservation_queue_action():
    if not _require_admin():
        return
    print_title("RESERVATION QUEUES")
    current_book = None
    for entry in borrow_service.get_reservation_queues():
        if entry.book_id != current_book:
            current_book = entry.book_id
            print(f"\n{entry.book_id} - {entry.book_name}")
        print(f"  #{entry.booking_state}  student {entry.student_id}")
    if current_book is None:
        print("No reservations are queued.")
    pause()


def forced_return_action():
    if not _require_admin():
        return
    student_id = prompt_validated("Student ID", validator.validate_student_id)
    book_id = prompt_validated("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)
    pause()


def statistics_menu():
    if not _require_admin():
        return
    run_menu(
        "SYSTEM STATISTICS",
        [
            ("1", "m", "Overall summary", summary_action),
            ("2", "l", "Low-stock books", low_stock_action),
            ("3", "f", "Circulation frequency ranking", frequency_action),
            ("4", "c", "Generate statistical charts (PNG)", charts_action),
        ],
        back_label="Back",
    )


def summary_action():
    if not _require_admin():
        return
    summary = statistics_service.get_summary()
    print_title("OVERALL SUMMARY")
    if summary is None:
        print_result(False, "Statistics are unavailable right now.")
    else:
        print(f"Total books:          {summary['total_books']}")
        print(f"Total copies:         {summary['total_copies']}")
        print(f"Total users:          {summary['total_users']}")
        print(f"Current loans:        {summary['active_loans']}")
        print(f"Current reservations: {summary['active_reservations']}")
    pause()


def low_stock_action():
    if not _require_admin():
        return
    print_title(f"LOW-STOCK BOOKS (fewer than {LOW_STOCK_THRESHOLD} available)")
    items = statistics_service.get_low_stock_books()
    if not items:
        print("No books are low on stock.")
    for item in items:
        print(f"  {_cut(item['book_name'], 32):<33} ID {item['book_id']:<16} available: {item['current_stock']}")
    pause()


def frequency_action():
    if not _require_admin():
        return
    print_title("CIRCULATION FREQUENCY (highest first)")
    rows = statistics_service.get_circulation_frequency()
    if not rows:
        print("No books in the library yet.")
    for rank, row in enumerate(rows, start=1):
        print(f"  {rank:>3}. {_cut(row['book_name'], 32):<33} ID {row['book_id']:<16} loans: {row['times']}")
    pause()


def charts_action():
    if not _require_admin():
        return
    paths = statistics_service.generate_charts()
    if paths:
        print_result(True, "Charts saved:")
        for path in paths:
            print(f"  {path}")
    else:
        print_result(False, "No chart was generated (no circulation or category data, or matplotlib is missing).")
    pause()


def data_menu():
    if not _require_admin():
        return
    run_menu(
        "DATA IMPORT / EXPORT AND BACKUP",
        [
            ("1", "e", "Export users to CSV", export_users_action),
            ("2", "b", "Export books to JSON", export_books_action),
            ("3", "i", "Import users/books (JSON or CSV)", import_action),
            ("4", "k", "Create database backup", backup_action),
            ("5", "r", "Restore database from backup", restore_action),
        ],
        back_label="Back",
    )


def export_users_action():
    if not _require_admin():
        return
    path = data_io_service.export_users_csv()
    if path:
        print_result(True, f"Users exported to {path}")
    else:
        print_result(False, "Export failed. See logs/system.log for details.")
    pause()


def export_books_action():
    if not _require_admin():
        return
    path = data_io_service.export_books_json()
    if path:
        print_result(True, f"Books exported to {path}")
    else:
        print_result(False, "Export failed. See logs/system.log for details.")
    pause()


def import_action():
    if not _require_admin():
        return
    path = prompt_validated("Path to a .json or .csv file", validator.validate_file_path)
    ok, message = data_io_service.import_data(path)
    print_result(ok, message)
    pause()


def backup_action():
    if not _require_admin():
        return
    path = backup_service.backup_database()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. See logs/system.log for details.")
    pause()


def restore_action():
    if not _require_admin():
        return
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backup files were found in data/backup.")
        pause()
        return
    print_title("AVAILABLE BACKUPS")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")
    choice = prompt("Select a backup number (0 to cancel)")
    if choice == "0":
        raise CancelInput()
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print_result(False, "Invalid backup number.")
        pause()
        return
    selected = backups[int(choice) - 1]
    if not confirm("Restoring replaces the current database (a safety backup is made first). Continue?"):
        print("Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_database(selected)
    print_result(ok, "Database restored successfully." if ok else "Restore failed. See logs/system.log.")
    pause()
