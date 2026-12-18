"""Multi-level command-line menus for regular users and administrators."""
import os

from cli.console import (
    ExitRequest,
    GoBack,
    ask,
    ask_password,
    ask_valid,
    ask_yes_no,
    confirm,
    pause,
    print_table,
    print_title,
    show_menu,
)
from config.database_mode import db_mode_manager
from config.settings import (
    BORROW_LIMIT_ADMIN,
    BORROW_LIMIT_USER,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_COPIES_PER_BOOK_PER_USER,
    MAX_RESERVATIONS_PER_BOOK,
    LOW_STOCK_THRESHOLD as _LOW,  # noqa: F401  (kept for readability of help text)
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager, get_table_structure
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]
CIRC_HEADERS = ["Book ID", "Title", "Student ID", "Date", "Due / Returned", "Status"]


# ======================================================================
# Shared helpers
# ======================================================================
def _ask_student_id(prompt="Student ID: "):
    """Regular users may only act on their own student ID; administrators may enter any ID."""
    current = auth_service.current_user
    if current is not None and not current.is_administrator:
        print(f"  Using your own student ID: {current.student_id}")
        return current.student_id
    return ask_valid(prompt, validator.validate_student_id)


def _book_rows(books):
    return [
        [b.book_id, b.book_name, b.author, b.category or "-", b.publisher or "-",
         b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booked]
        for b in books
    ]


def _show_books(books, heading):
    print(f"\n  {heading} ({len(books)} found)")
    print_table(BOOK_HEADERS, _book_rows(books))


def _print_book_details(book):
    print(f"  Book ID        : {book.book_id}")
    print(f"  Title          : {book.book_name}")
    print(f"  Author         : {book.author}")
    print(f"  Category       : {book.category or '-'}")
    print(f"  Publisher      : {book.publisher or '-'}")
    print(f"  Publish date   : {book.publish_time or '-'}")
    print(f"  Stock          : {book.num_storage}")
    print(f"  Available      : {book.num_can_borrow}")
    print(f"  Reserved       : {book.num_booked}")


def _circulation_rows(records):
    rows = []
    for c in records:
        end = c.return_time or (c.due_date.isoformat() if c.due_date else "-")
        rows.append([c.book_id, c.book_name or "-", c.student_id, c.borrow_time, end, c.status_text])
    return rows


# ======================================================================
# Main menu
# ======================================================================
def main_menu():
    items = [
        (1, "l", "User login", login_action),
        (2, "r", "User registration", register_action),
        (3, "i", "System information", system_info),
        (4, "g", "Help", help_menu),
        (5, "x", "Exit system", exit_system),
    ]
    show_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, allow_back=False)


def exit_system():
    raise ExitRequest()


def login_action():
    print_title("USER LOGIN")
    print("  Enter /cancel at any prompt to abort.")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    password = ask_password("Password: ")
    ok, msg = auth_service.login(student_id, password)
    print(f"  {msg}")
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
        print("  You have been logged out.")


def register_action():
    print_title("USER REGISTRATION")
    print("  Enter /cancel at any prompt to abort.")
    student_id = ask_valid("Student ID (letters/digits, max 20): ", validator.validate_student_id)
    name = ask_valid("Name (Chinese or English, max 20): ", validator.validate_name)
    while True:
        password = ask_password("Password (6-40 characters): ")
        ok, msg = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {msg}")
            continue
        if ask_password("Confirm password: ") != password:
            print("  Passwords do not match, please try again.")
            continue
        break
    tel = ask_valid("Contact phone or email (optional): ", validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    print(f"  {msg}")


def system_info():
    print_title("SYSTEM INFORMATION")
    print(f"  Database mode  : {db_mode_manager.current_mode or 'sqlite'}")
    print(f"  Database file  : {db_manager.db_path}")
    print(f"  Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
    try:
        for table, columns in get_table_structure().items():
            names = ", ".join(col[0] for col in columns)
            print(f"  Table {table:<10}: {names}")
    except DatabaseError:
        print("  Table structure : unavailable (database error)")
    print(f"  Log directory  : {FILE_PATHS['log_dir']}")
    print(f"  Backup dir     : {FILE_PATHS['backup_dir']}")
    print(f"  Chart dir      : {FILE_PATHS['chart_dir']}")
    print(f"  Borrow limits  : regular users {BORROW_LIMIT_USER}, administrators {BORROW_LIMIT_ADMIN}")
    print(f"  Loan period    : {LOAN_PERIOD_DAYS} days")
    pause()


def help_menu():
    items = [
        (1, "f", "Input format instructions", help_input),
        (2, "d", "Function descriptions", help_functions),
        (3, "k", "Shortcut keys", help_shortcuts),
    ]
    show_menu("HELP", items)


def help_input():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print("  Student ID : 1-20 letters or digits, no spaces or special characters.")
    print("  Name       : 1-20 characters, Chinese or English letters.")
    print("  Password   : 6-40 characters.")
    print("  Contact    : optional, up to 30 characters (phone number or e-mail).")
    print("  Book ID    : 1-30 characters, letters/digits/'-'/'_'/'.' (ISBN recommended).")
    print("  Title      : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, up to 10 characters.   Publisher: optional, up to 30.")
    print("  Pub. date  : optional, YYYY-MM-DD (e.g. 2021-09-30), must be a real date.")
    print("  Stock      : non-negative whole number.")
    print("  Enter /cancel at any prompt to cancel the current operation.")
    pause()


def help_functions():
    print_title("FUNCTION DESCRIPTIONS")
    print("  Regular users : borrow, return, reserve (queue when out of stock),")
    print(f"                  cancel reservation, circulation history, book status, search.")
    print(f"                  Limits: {BORROW_LIMIT_USER} books at a time, max "
          f"{MAX_COPIES_PER_BOOK_PER_USER} copies of one title, {LOAN_PERIOD_DAYS}-day loans.")
    print("  Administrators: user management, book management (add/update/delete/search),")
    print("                  circulation management, system statistics and charts,")
    print("                  data import/export (JSON/CSV), backup and restore.")
    print(f"  Reservations  : up to {MAX_RESERVATIONS_PER_BOOK} users per title; the queue is processed")
    print("                  in order when copies are returned.")
    print(f"  Low stock     : books with fewer than {LOW_STOCK_THRESHOLD} copies are reported in statistics.")
    pause()


def help_shortcuts():
    print_title("SHORTCUT KEYS")
    print("  b  back to previous menu     m  main menu     q  quit program")
    print("  h  show shortcut help        /cancel  cancel the current input")
    print("  Menu items can be chosen by number or by their shortcut letter.")
    pause()


# ======================================================================
# Regular user menu
# ======================================================================
def user_menu(back_label="Logout"):
    name = auth_service.current_user.name if auth_service.current_user else "guest"
    items = [
        (1, "a", "Borrow book", borrow_action),
        (2, "u", "Return book", return_action),
        (3, "v", "Reserve book (join queue)", reserve_action),
        (4, "c", "Cancel reservation", cancel_reservation_action),
        (5, "s", "Search books", search_menu),
        (6, "i", "My circulation history", my_history_action),
        (7, "t", "Book status query", book_status_action),
        (8, "o", back_label, logout_action),
    ]
    show_menu(f"REGULAR USER MENU - {name}", items)


def logout_action():
    raise GoBack()


def borrow_action():
    print_title("BORROW BOOK")
    student_id = _ask_student_id()
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(student_id, book_id)
    print(f"  {msg}")


def return_action():
    print_title("RETURN BOOK")
    student_id = _ask_student_id()
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, msg = borrow_service.return_book(student_id, book_id)
    print(f"  {msg}")


def reserve_action():
    print_title("RESERVE BOOK")
    student_id = _ask_student_id()
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(student_id, book_id)
    print(f"  {msg}")


def cancel_reservation_action():
    print_title("CANCEL RESERVATION")
    student_id = _ask_student_id()
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(student_id, book_id)
    print(f"  {msg}")


def my_history_action():
    print_title("CIRCULATION HISTORY")
    student_id = _ask_student_id()
    history = borrow_service.get_user_history(student_id)
    if history is None:
        print("  Student ID not found.")
        return
    print(f"\n  Currently borrowed ({len(history['current'])}):")
    print_table(CIRC_HEADERS, _circulation_rows(history["current"]))
    print(f"\n  Reservations ({len(history['reservations'])}):")
    print_table(CIRC_HEADERS, _circulation_rows(history["reservations"]))
    print(f"\n  Past records ({len(history['history'])}):")
    print_table(CIRC_HEADERS, _circulation_rows(history["history"]))


def book_status_action():
    print_title("BOOK STATUS")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        return
    _print_book_details(status["book"])
    print(f"  Total circulations: {status['total_circulations']}")
    print(f"\n  Active loans ({len(status['active_loans'])}):")
    print_table(CIRC_HEADERS, _circulation_rows(status["active_loans"]))
    print(f"\n  Reservation queue ({len(status['reservations'])}):")
    print_table(CIRC_HEADERS, _circulation_rows(status["reservations"]))


def search_menu():
    items = [
        (1, "t", "Fuzzy search by title", search_title_action),
        (2, "a", "Exact search by author", search_author_action),
        (3, "c", "Filter by category", search_category_action),
        (4, "i", "Exact search by book ID", search_id_action),
        (5, "p", "Search by publisher", search_publisher_action),
        (6, "x", "Multi-condition search", multi_search_action),
    ]
    show_menu("BOOK SEARCH", items)


def search_title_action():
    keyword = ask("Title keyword: ")
    _show_books(book_service.search_by_title(keyword), f"Books whose title contains '{keyword}'")


def search_author_action():
    author = ask("Author (exact): ")
    _show_books(book_service.search_by_author(author), f"Books by '{author}'")


def search_category_action():
    category = ask("Category: ")
    _show_books(book_service.search_by_category(category), f"Books in category '{category}'")


def search_id_action():
    book_id = ask("Book ID (exact): ")
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  No book found with this ID.")
    else:
        _print_book_details(book)


def search_publisher_action():
    publisher = ask("Publisher (exact): ")
    _show_books(book_service.search_by_publisher(publisher), f"Books from '{publisher}'")


def multi_search_action():
    print("  Fill in any conditions (press Enter to skip a condition).")
    title = ask("Title keyword (fuzzy): ", optional=True)
    author = ask("Author (exact): ", optional=True)
    category = ask("Category (exact): ", optional=True)
    publisher = ask("Publisher (exact): ", optional=True)
    book_id = ask("Book ID (exact): ", optional=True)
    if not any([title, author, category, publisher, book_id]):
        print("  Enter at least one search condition.")
        return
    books = book_service.search_books(title=title, author=author, category=category,
                                      publisher=publisher, book_id=book_id)
    _show_books(books, "Multi-condition search results")


# ======================================================================
# Administrator menu
# ======================================================================
def admin_menu():
    items = [
        (1, "u", "User management", user_management_menu),
        (2, "k", "Book management", book_management_menu),
        (3, "c", "Circulation management", circulation_management_menu),
        (4, "t", "System statistics", statistics_menu),
        (5, "d", "Data import / export / backup", data_management_menu),
        (6, "r", "Regular user functions", lambda: user_menu(back_label="Back to admin menu")),
        (7, "s", "System information", system_info),
        (8, "o", "Logout", logout_action),
    ]
    show_menu(f"ADMINISTRATOR MENU - {auth_service.current_user.name}", items)


# ----- user management --------------------------------------------------
def user_management_menu():
    items = [
        (1, "l", "List all users", list_users_action),
        (2, "v", "View user details", view_user_action),
        (3, "n", "Register new user", register_action),
        (4, "e", "Update user information", update_user_action),
        (5, "r", "Change user role (permission)", change_role_action),
        (6, "d", "Delete user", delete_user_action),
    ]
    show_menu("USER MANAGEMENT", items)


def list_users_action():
    users = user_service.get_all_users()
    print(f"\n  Registered users: {len(users)}")
    rows = [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"] for u in users]
    print_table(["Student ID", "Name", "Role", "Contact", "Created"], rows)


def view_user_action():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")
    history = borrow_service.get_user_history(student_id)
    if history:
        print(f"  Current loans: {len(history['current'])}, reservations: "
              f"{len(history['reservations'])}, past records: {len(history['history'])}")


def update_user_action():
    student_id = ask_valid("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print("  Press Enter to keep the current value.")
    name = ask_valid(f"Name [{user.name}]: ", validator.validate_name, optional=True)
    tel = ask_valid(f"Contact [{user.tel or '-'}]: ", validator.validate_tel, optional=True)
    password = ask_password("New password (Enter to keep): ")
    if password:
        ok, msg = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {msg}")
            return
    ok, msg = user_service.update_user(
        student_id,
        name=name or None,
        tel=tel or None,
        password=password or None,
    )
    print(f"  {msg}")


def change_role_action():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print(f"  Current role: {user.role_name}")
    make_admin = ask_yes_no("  Grant administrator privileges")
    ok, msg = user_service.set_admin(student_id, make_admin)
    print(f"  {msg}")


def delete_user_action():
    student_id = ask_valid("Student ID to delete: ", validator.validate_student_id)
    current = auth_service.current_user
    if current is not None and current.student_id == student_id:
        print("  You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    if not confirm(f"Delete user '{user.name}' ({student_id})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(student_id)
    print(f"  {msg}")


# ----- book management --------------------------------------------------
def book_management_menu():
    items = [
        (1, "a", "Add book", add_book_action),
        (2, "u", "Update book", update_book_action),
        (3, "d", "Delete book", delete_book_action),
        (4, "s", "Search books", search_menu),
        (5, "l", "List all books", list_books_action),
        (6, "t", "Book status / circulation", book_status_action),
        (7, "w", "Low stock warning list", low_stock_action),
    ]
    show_menu("BOOK MANAGEMENT", items)


def add_book_action():
    print_title("ADD BOOK")
    print("  Enter /cancel at any prompt to abort.")
    title = ask_valid("Title (1-30 characters): ", validator.validate_book_name)
    book_id = ask_valid("Book ID (1-30 characters, e.g. ISBN): ", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    category = ask_valid("Category (optional, max 10): ", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher (optional, max 30): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional): ",
                             validator.validate_optional_date, optional=True)
    stock = ask_valid("Stock quantity (non-negative integer): ", validator.validate_stock)
    ok, msg = book_service.add_book(title, book_id, author, category, publisher, publish_time, stock)
    print(f"  {msg}")


def update_book_action():
    book_id = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    _print_book_details(book)
    print("  Press Enter to keep the current value.")
    changes = {}
    value = ask_valid(f"Title [{book.book_name}]: ", validator.validate_book_name, optional=True)
    if value:
        changes["book_name"] = value
    value = ask_valid(f"Author [{book.author}]: ", validator.validate_author, optional=True)
    if value:
        changes["auth"] = value
    value = ask_valid(f"Category [{book.category or '-'}]: ", validator.validate_category, optional=True)
    if value:
        changes["category"] = value
    value = ask_valid(f"Publisher [{book.publisher or '-'}]: ", validator.validate_publisher, optional=True)
    if value:
        changes["publisher"] = value
    value = ask_valid(f"Publication date [{book.publish_time or '-'}]: ",
                      validator.validate_optional_date, optional=True)
    if value:
        changes["publish_time"] = value
    value = ask_valid(f"Stock quantity [{book.num_storage}]: ", validator.validate_stock, optional=True)
    if value:
        changes["num_storage"] = value
    if not changes:
        print("  No changes entered.")
        return
    ok, msg = book_service.update_book(book_id, **changes)
    print(f"  {msg}")


def delete_book_action():
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    if not confirm(f"Delete '{book.book_name}' ({book_id})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(book_id)
    print(f"  {msg}")


def list_books_action():
    _show_books(book_service.get_all_books(), "All books")


def low_stock_action():
    books = book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print(f"\n  Books with fewer than {LOW_STOCK_THRESHOLD} copies ({len(books)} found)")
    print_table(["Book ID", "Title", "Stock"], [[b.book_id, b.book_name, b.num_storage] for b in books])


# ----- circulation management ------------------------------------------
def circulation_management_menu():
    items = [
        (1, "l", "List all active loans", list_loans_action),
        (2, "v", "Borrow on behalf of a student", borrow_action),
        (3, "u", "Return on behalf of a student", return_action),
        (4, "r", "List reservation queues", list_reservations_action),
        (5, "o", "Overdue loans", overdue_action),
    ]
    show_menu("CIRCULATION MANAGEMENT", items)


def list_loans_action():
    loans = borrow_service.get_all_active_loans()
    print(f"\n  Active loans: {len(loans)}")
    print_table(CIRC_HEADERS, _circulation_rows(loans))


def list_reservations_action():
    reservations = borrow_service.get_all_reservations()
    print(f"\n  Reservations waiting: {len(reservations)}")
    print_table(CIRC_HEADERS, _circulation_rows(reservations))


def overdue_action():
    overdue = [c for c in borrow_service.get_all_active_loans() if c.is_overdue]
    print(f"\n  Overdue loans: {len(overdue)}")
    print_table(CIRC_HEADERS, _circulation_rows(overdue))


# ----- statistics -------------------------------------------------------
def statistics_menu():
    items = [
        (1, "o", "Overview (totals, loans, reservations)", overview_action),
        (2, "l", "Low stock books", low_stock_action),
        (3, "f", "Circulation frequency ranking", frequency_action),
        (4, "g", "Generate statistical charts (PNG)", charts_action),
    ]
    show_menu("SYSTEM STATISTICS", items)


def overview_action():
    overview = stats_service.get_overview()
    if overview is None:
        print("  Statistics are unavailable due to a database error.")
        return
    print(f"  Total books         : {overview['total_books']}")
    print(f"  Total users         : {overview['total_users']}")
    print(f"  Current loans       : {overview['current_loans']}")
    print(f"  Reservations        : {overview['reservations']}")
    print(f"  Copies on shelf     : {overview['available_copies']}")
    print(f"  Low stock titles    : {len(overview['low_stock'])}")
    print(f"\n  Low stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(["Title", "Stock"], [[b.book_name, b.num_storage] for b in overview["low_stock"]])


def frequency_action():
    ranking = stats_service.get_circulation_frequency()
    rows = [[i, f["book_id"], f["book_name"], f["frequency"]] for i, f in enumerate(ranking, 1)]
    print("\n  Circulation frequency (highest first):")
    print_table(["Rank", "Book ID", "Title", "Times circulated"], rows)


def charts_action():
    paths = stats_service.generate_charts()
    if not paths:
        print("  No chart data available yet, or the charts could not be saved.")
        return
    print("  Charts saved:")
    for path in paths:
        print(f"    {path}")


# ----- data management --------------------------------------------------
def data_management_menu():
    items = [
        (1, None, "Export users (CSV / JSON)", export_users_action),
        (2, None, "Export books (JSON / CSV)", export_books_action),
        (3, None, "Import users from file (JSON / CSV)", import_users_action),
        (4, None, "Import books from file (JSON / CSV)", import_books_action),
        (5, None, "Backup database now", backup_action),
        (6, None, "List backup files", list_backups_action),
        (7, None, "Restore database from backup", restore_action),
    ]
    show_menu("DATA IMPORT / EXPORT / BACKUP", items)


def _ask_path(prompt, default_path):
    value = ask(f"{prompt} [{default_path}]: ", optional=True)
    return value or default_path


def export_users_action():
    path = _ask_path("Export file path", os.path.join(FILE_PATHS["export_dir"], "users.csv"))
    ok, msg = data_io_service.export_users(path)
    print(f"  {msg}")


def export_books_action():
    path = _ask_path("Export file path", os.path.join(FILE_PATHS["export_dir"], "books.json"))
    ok, msg = data_io_service.export_books(path)
    print(f"  {msg}")


def import_users_action():
    path = ask("Import file path (.json or .csv): ")
    ok, msg = data_io_service.import_users(path)
    print(f"  {msg}")


def import_books_action():
    path = ask("Import file path (.json or .csv): ")
    ok, msg = data_io_service.import_books(path)
    print(f"  {msg}")


def backup_action():
    path = backup_service.backup_database()
    print(f"  Backup created: {path}" if path else "  Backup failed. See logs/system.log.")


def list_backups_action():
    backups = backup_service.list_backups()
    print(f"\n  Backup files in {FILE_PATHS['backup_dir']}: {len(backups)}")
    for index, path in enumerate(backups[:20], 1):
        print(f"    [{index}] {os.path.basename(path)}")


def restore_action():
    backups = backup_service.list_backups()[:20]
    if not backups:
        print("  No backup files found.")
        return
    for index, path in enumerate(backups, 1):
        print(f"    [{index}] {os.path.basename(path)}")

    def _valid_index(value):
        if value.isdigit() and 1 <= int(value) <= len(backups):
            return True, ""
        return False, f"Enter a number between 1 and {len(backups)}."

    choice = ask_valid("Backup number to restore: ", _valid_index)
    selected = backups[int(choice) - 1]
    if not confirm(f"Restore '{os.path.basename(selected)}'? Current data will be replaced "
                   "(a safety backup is made first)."):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_database(selected)
    print("  Database restored successfully." if ok else "  Restore failed. See logs/system.log.")
