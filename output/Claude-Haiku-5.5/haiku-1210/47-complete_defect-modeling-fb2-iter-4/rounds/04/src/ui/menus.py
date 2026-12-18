"""Command-line menus for regular users and administrators."""
import os

from config.settings import APP_NAME, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.data_io import export_books_json, export_users_csv, import_file
from utils.database import db_manager
from utils.validators import validator
from ui.console import (SessionEnded, ask, ask_password, confirm, pause, print_error,
                        print_header, print_info, print_success, print_table, run_menu)

BOOK_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 24), ("Auth", "Author", 12),
                ("Category", "Category", 10), ("Publisher", "Publisher", 14),
                ("PublishTime", "Pub. date", 11), ("NumStorage", "Stock", 6),
                ("NumCanBorrow", "Avail.", 6), ("NumBookinged", "Queued", 6)]
LOAN_COLUMNS = [("StudentId", "Student", 12), ("Name", "Name", 10), ("BookId", "Book ID", 14),
                ("BookName", "Title", 22), ("BorrowTime", "Borrowed", 11),
                ("due_date", "Due", 11), ("status", "Status", 10)]
RESERVATION_COLUMNS = [("StudentId", "Student", 12), ("Name", "Name", 10), ("BookId", "Book ID", 14),
                       ("BookName", "Title", 22), ("BookingState", "Queue #", 8)]
USER_COLUMNS = [("StudentId", "Student ID", 14), ("Name", "Name", 12), ("Role", "Role", 14),
                ("tel", "Contact", 20), ("CreateTime", "Created", 19)]
MY_LOAN_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 11),
                   ("due_date", "Due", 11), ("status", "Status", 10)]
MY_HISTORY_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 11),
                      ("ReturnTime", "Returned", 11)]
MY_RESERVATION_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 26),
                          ("BorrowTime", "Requested", 11), ("BookingState", "Queue #", 8)]


# ---------------------------------------------------------------- helpers

def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()


def _cancelled():
    print_info("Operation cancelled.")
    pause()


def _current_student_id():
    user = auth_service.current_user
    return user["StudentId"] if user else None


def _require_login():
    if auth_service.is_logged_in():
        return True
    print_error("Please log in first.")
    pause()
    return False


def _require_admin():
    if auth_service.is_admin():
        return True
    print_error("Administrator privileges are required for this function.")
    pause()
    return False


def _show_chart(generator):
    path = generator()
    if path:
        print_success(f"Chart saved to {path}")
    else:
        print_error("Chart could not be generated (no data or write error). See logs/system.log.")
    pause()


def show_table_structure():
    """Print the structure of the user, book, and user_book tables."""
    for table in ("user", "book", "user_book"):
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print(f"\nTable '{table}':")
        if not columns:
            print("  (table not accessible)")
            continue
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            if col["dflt_value"] is not None:
                flags.append(f"DEFAULT {col['dflt_value']}")
            print(f"  {col['name']:<14} {(col['type'] or 'TEXT'):<14} {' '.join(flags)}")


# ---------------------------------------------------------------- main & info & help

def show_system_info():
    print_header("System Information")
    summary = stats_service.get_summary()
    connected = db_manager.test_connection()
    print(f"Application      : {APP_NAME}")
    print(f"Database         : SQLite ({db_manager.db_path})")
    print(f"Connection       : {'Connected' if connected else 'NOT connected'}")
    print(f"Book titles      : {summary['total_books']} (copies: {summary['total_copies']}, "
          f"available: {summary['available_copies']})")
    print(f"Users            : {summary['total_users']}")
    print(f"Current loans    : {summary['current_loans']} (overdue: {summary['overdue_loans']})")
    print(f"Reservations     : {summary['reservations']}")
    print(f"Log file         : {FILE_PATHS['log_file']}")
    print(f"Chart directory  : {FILE_PATHS['chart_dir']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    show_table_structure()
    pause()


def _help_input_formats():
    print_header("Input format instructions")
    print("Student ID : letters and digits only, 1-20 characters, no special characters.")
    print("Name       : 1-20 characters; Chinese characters, English letters, spaces, . ' -")
    print("Password   : 1-64 characters, cannot be empty or only spaces.")
    print("Contact    : optional, up to 30 characters (phone number or e-mail).")
    print("Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).")
    print("Title      : 1-30 characters.   Author: 1-20 characters.")
    print("Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.")
    print("Dates      : YYYY-MM-DD (for example 2024-03-15).")
    print("Quantities : non-negative whole numbers.")
    print("Import     : JSON (list of records or {'users': [...]} / {'books': [...]}) or CSV with headers.")
    pause()


def _help_functions():
    print_header("Function descriptions")
    print("Regular users : borrow, return, reserve (queue when out of stock), cancel reservation,")
    print("                view circulation records, search books, view book status.")
    print("Administrators: user management, book management (add/update/delete/search),")
    print("                circulation management, system statistics and charts,")
    print("                data import/export, backup and restore, system log viewer.")
    pause()


def _help_shortcuts():
    print_header("Shortcut keys")
    print("Enter the number or the letter in brackets to choose a menu item.")
    print("'?' shows shortcut help, '0' returns to the previous menu.")
    print("Enter '!' at any prompt to cancel the current operation.")
    print("Passwords are hidden while typing.")
    pause()


def _help_rules():
    print_header("Business rules")
    print("Loan period        : 30 days; loans past the due date are shown as OVERDUE.")
    print("Borrowing limit    : at most 5 books on loan at the same time.")
    print("Stock              : borrowing reduces available copies; returning restores them.")
    print("Reservations       : only when no copy is available; first come, first served.")
    print("Low stock          : titles with fewer than 3 copies appear in statistics.")
    print("Confirmation       : deleting books or users requires confirmation.")
    pause()


def help_menu():
    items = [
        ("i", "Input format instructions", _help_input_formats),
        ("f", "Function descriptions", _help_functions),
        ("s", "Shortcut keys", _help_shortcuts),
        ("r", "Business rules", _help_rules),
        ("x", "Back", None),
    ]
    run_menu("HELP", items)


def register_flow():
    print_header("New User Registration")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return _cancelled()
    name = ask("Name", validator.validate_name)
    if name is None:
        return _cancelled()
    password = ask_password("Password", validator.validate_password)
    if password is None:
        return _cancelled()
    confirmation = ask_password("Confirm password", validator.validate_password)
    if confirmation is None:
        return _cancelled()
    if confirmation != password:
        return _report(False, "Passwords do not match.")
    tel = ask("Contact (phone or e-mail, optional)", validator.validate_tel, required=False)
    if tel is None:
        return _cancelled()
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    _report(ok, msg)


def login_flow():
    print_header("User Login")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return _cancelled()
    password = ask_password("Password", validator.validate_password)
    if password is None:
        return _cancelled()
    ok, msg = auth_service.login(sid, password)
    if not ok:
        return _report(False, msg)
    print_success(msg)
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def main_menu():
    items = [
        ("l", "Login", login_flow),
        ("r", "Register new account", register_flow),
        ("i", "System information", show_system_info),
        ("h", "Help", help_menu),
        ("x", "Exit system", None),
    ]
    run_menu(f"{APP_NAME.upper()} - MAIN MENU", items)


# ---------------------------------------------------------------- regular user

def user_menu(from_admin=False):
    if not _require_login():
        return
    back_label = "Back to administrator menu" if from_admin else "Logout"
    items = [
        ("b", "Borrow a book", action_borrow_book),
        ("r", "Return a book", action_return_book),
        ("v", "Reserve an out-of-stock book", action_reserve_book),
        ("c", "Cancel a reservation", action_cancel_reservation),
        ("q", "My circulation records", action_my_records),
        ("s", "Search books", action_search_books),
        ("t", "Book status details", action_book_status),
        ("x", back_label, None),
    ]
    run_menu(f"USER MENU - {auth_service.current_user['Name']} ({_current_student_id()})", items)


def action_borrow_book():
    if not _require_login():
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    ok, msg = borrow_service.borrow_book(_current_student_id(), bid)
    _report(ok, msg)


def action_return_book():
    if not _require_login():
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    ok, msg = borrow_service.return_book(_current_student_id(), bid)
    _report(ok, msg)


def action_reserve_book():
    if not _require_login():
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    ok, msg = borrow_service.reserve_book(_current_student_id(), bid)
    _report(ok, msg)


def action_cancel_reservation():
    if not _require_login():
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    if not confirm(f"Cancel your reservation for book {bid}?"):
        return _cancelled()
    ok, msg = borrow_service.cancel_reservation(_current_student_id(), bid)
    _report(ok, msg)


def action_my_records():
    if not _require_login():
        return
    records = borrow_service.get_user_records(_current_student_id())
    print_header("Currently borrowed")
    print_table(records["current"], MY_LOAN_COLUMNS)
    print_header("Reservation queue")
    print_table(records["reservations"], MY_RESERVATION_COLUMNS)
    print_header("Past records (returned)")
    print_table(records["history"], MY_HISTORY_COLUMNS)
    pause()


def action_search_books():
    print_header("Search books (leave a field empty to skip it)")
    fields = [
        ("title", "Title keyword (fuzzy)", validator.validate_book_name),
        ("author", "Author (exact)", validator.validate_author),
        ("category", "Category (exact)", validator.validate_category),
        ("book_id", "Book ID (exact)", validator.validate_book_id),
        ("publisher", "Publisher (exact)", validator.validate_publisher),
    ]
    criteria = {}
    for key, label, check in fields:
        value = ask(label, check, required=False)
        if value is None:
            return _cancelled()
        criteria[key] = value or None
    rows = book_service.search_books(**criteria)
    print_info(f"{len(rows)} book(s) found.")
    print_table(rows, BOOK_COLUMNS)
    pause()


def action_book_status():
    print_header("Book status")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    status = book_service.get_book_status(bid)
    if status is None:
        return _report(False, f"Book ID {bid} not found.")
    book = status["book"]
    print(f"Title      : {book['BookName']}")
    print(f"Book ID    : {book['BookId']}")
    print(f"Author     : {book['Auth']}")
    print(f"Category   : {book['Category'] or '-'}")
    print(f"Publisher  : {book['Publisher'] or '-'}")
    print(f"Pub. date  : {book['PublishTime'] or '-'}")
    print(f"Stock      : {book['NumStorage']}   Available: {book['NumCanBorrow']}   "
          f"Queued: {book['NumBookinged']}")
    print_header("Current loans")
    print_table(status["loans"], [("StudentId", "Student", 12), ("Name", "Name", 10),
                                  ("BorrowTime", "Borrowed", 11), ("due_date", "Due", 11),
                                  ("status", "Status", 10)])
    print_header("Reservation queue")
    print_table(status["reservations"], [("StudentId", "Student", 12), ("Name", "Name", 10),
                                         ("BookingState", "Queue #", 8)])
    pause()


# ---------------------------------------------------------------- administrator

def admin_menu():
    if not _require_admin():
        return
    items = [
        ("u", "User management", admin_user_menu),
        ("k", "Book management", admin_book_menu),
        ("c", "Circulation management", admin_circulation_menu),
        ("s", "System statistics and charts", admin_stats_menu),
        ("d", "Data import/export and backup", admin_data_menu),
        ("r", "Regular user functions", lambda: user_menu(from_admin=True)),
        ("x", "Logout", None),
    ]
    run_menu(f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}", items)


def admin_book_menu():
    if not _require_admin():
        return
    items = [
        ("a", "Add book", action_add_book),
        ("e", "Update book", action_update_book),
        ("d", "Delete book", action_delete_book),
        ("s", "Search books", action_search_books),
        ("t", "Book status details", action_book_status),
        ("l", "List all books", action_list_books),
        ("x", "Back", None),
    ]
    run_menu("BOOK MANAGEMENT", items)


def action_add_book():
    if not _require_admin():
        return
    print_header("Add a new book (all fields are required except where noted)")
    name = ask("Book title", validator.validate_book_name)
    if name is None:
        return _cancelled()
    bid = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    author = ask("Author", validator.validate_author)
    if author is None:
        return _cancelled()
    category = ask("Category (optional)", validator.validate_category, required=False)
    if category is None:
        return _cancelled()
    publisher = ask("Publisher (optional)", validator.validate_publisher, required=False)
    if publisher is None:
        return _cancelled()
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, required=False)
    if publish_time is None:
        return _cancelled()
    stock = ask("Stock quantity", validator.validate_non_negative_int, required=False)
    if stock is None:
        return _cancelled()
    ok, msg = book_service.add_book(
        book_name=name, book_id=bid, auth=author,
        category=category or None, publisher=publisher or None,
        publish_time=publish_time or None, num_storage=int(stock) if stock else 0,
    )
    _report(ok, msg)


def action_update_book():
    if not _require_admin():
        return
    print_header("Update book")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    book = book_service.get_book_by_id(bid)
    if book is None:
        return _report(False, f"Book ID {bid} not found.")
    print(f"Current: title={book['BookName']} | author={book['Auth']} | category={book['Category'] or '-'} "
          f"| publisher={book['Publisher'] or '-'} | date={book['PublishTime'] or '-'} "
          f"| stock={book['NumStorage']} | available={book['NumCanBorrow']}")
    print("Press Enter to keep the current value.")
    prompts = [
        ("book_name", "New title", validator.validate_book_name),
        ("auth", "New author", validator.validate_author),
        ("category", "New category", validator.validate_category),
        ("publisher", "New publisher", validator.validate_publisher),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_date),
        ("num_storage", "New stock quantity", validator.validate_non_negative_int),
    ]
    fields = {}
    for key, label, check in prompts:
        value = ask(label, check, required=False)
        if value is None:
            return _cancelled()
        fields[key] = value or None
    ok, msg = book_service.update_book(bid, **fields)
    _report(ok, msg)


def action_delete_book():
    if not _require_admin():
        return
    print_header("Delete book")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    book = book_service.get_book_by_id(bid)
    if book is None:
        return _report(False, f"Book ID {bid} not found.")
    print(f"You are about to delete '{book['BookName']}' (ID: {bid}).")
    if not confirm("Are you sure you want to delete this book?"):
        return _cancelled()
    ok, msg = book_service.delete_book(bid)
    _report(ok, msg)


def action_list_books():
    if not _require_admin():
        return
    print_header("All books")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    pause()


def admin_user_menu():
    if not _require_admin():
        return
    items = [
        ("l", "List users", action_list_users),
        ("a", "Add user", action_add_user),
        ("e", "Edit user", action_edit_user),
        ("d", "Delete user", action_delete_user),
        ("p", "Change permission level", action_change_permission),
        ("x", "Back", None),
    ]
    run_menu("USER MANAGEMENT", items)


def _users_with_role():
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    return users


def action_list_users():
    if not _require_admin():
        return
    print_header("Registered users")
    print_table(_users_with_role(), USER_COLUMNS)
    pause()


def action_add_user():
    if not _require_admin():
        return
    print_header("Add user")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return _cancelled()
    name = ask("Name", validator.validate_name)
    if name is None:
        return _cancelled()
    password = ask_password("Initial password", validator.validate_password)
    if password is None:
        return _cancelled()
    tel = ask("Contact (optional)", validator.validate_tel, required=False)
    if tel is None:
        return _cancelled()
    make_admin = confirm("Grant administrator privilege?")
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    if ok and make_admin:
        ok2, msg2 = user_service.set_admin(sid, True, _current_student_id())
        msg = f"{msg} {msg2}" if ok2 else f"{msg} (privilege change failed: {msg2})"
    _report(ok, msg)


def action_edit_user():
    if not _require_admin():
        return
    print_header("Edit user")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return _cancelled()
    user = user_service.get_user_by_id(sid)
    if user is None:
        return _report(False, f"User {sid} not found.")
    print(f"Current: name={user['Name']} | contact={user['tel'] or '-'} | "
          f"role={'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
    print("Press Enter to keep a value. For contact, type '-' to clear it.")
    name = ask("New name", validator.validate_name, required=False)
    if name is None:
        return _cancelled()
    password = ask_password("New password", validator.validate_password, allow_blank=True)
    if password is None:
        return _cancelled()
    tel = ask("New contact", validator.validate_tel, required=False)
    if tel is None:
        return _cancelled()
    if tel == "-":
        tel_value = ""
    elif tel == "":
        tel_value = None
    else:
        tel_value = tel
    ok, msg = user_service.update_user(sid, name=name or None, password=password or None, tel=tel_value)
    _report(ok, msg)


def action_delete_user():
    if not _require_admin():
        return
    print_header("Delete user")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return _cancelled()
    user = user_service.get_user_by_id(sid)
    if user is None:
        return _report(False, f"User {sid} not found.")
    print(f"You are about to delete user {sid} ({user['Name']}) and their circulation history.")
    if not confirm("Are you sure you want to delete this user?"):
        return _cancelled()
    ok, msg = user_service.delete_user(sid, acting_student_id=_current_student_id())
    _report(ok, msg)


def action_change_permission():
    if not _require_admin():
        return
    print_header("Change permission level")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return _cancelled()
    user = user_service.get_user_by_id(sid)
    if user is None:
        return _report(False, f"User {sid} not found.")
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"Current role: {current}")
    make_admin = confirm("Grant administrator privilege? (answer 'n' to make a regular user)")
    ok, msg = user_service.set_admin(sid, make_admin, _current_student_id())
    _report(ok, msg)


def admin_circulation_menu():
    if not _require_admin():
        return
    items = [
        ("l", "List active loans and reservations", action_list_circulation),
        ("r", "Process a return for a student", action_return_for_student),
        ("x", "Back", None),
    ]
    run_menu("CIRCULATION MANAGEMENT", items)


def action_list_circulation():
    if not _require_admin():
        return
    print_header("Active loans")
    print_table(stats_service.get_active_loans(), LOAN_COLUMNS)
    print_header("Pending reservations")
    print_table(stats_service.get_pending_reservations(), RESERVATION_COLUMNS)
    pause()


def action_return_for_student():
    if not _require_admin():
        return
    print_header("Process a return")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return _cancelled()
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return _cancelled()
    ok, msg = borrow_service.return_book(sid, bid)
    _report(ok, msg)


def admin_stats_menu():
    if not _require_admin():
        return
    items = [
        ("s", "Summary statistics", action_stats_summary),
        ("w", "Low-stock books", action_low_stock),
        ("f", "Circulation frequency", action_circulation_frequency),
        ("g", "Generate statistical charts", action_charts_menu),
        ("x", "Back", None),
    ]
    run_menu("SYSTEM STATISTICS", items)


def action_stats_summary():
    if not _require_admin():
        return
    summary = stats_service.get_summary()
    print_header("Summary")
    print(f"Total book titles      : {summary['total_books']}")
    print(f"Total copies           : {summary['total_copies']}")
    print(f"Available copies       : {summary['available_copies']}")
    print(f"Total users            : {summary['total_users']}")
    print(f"Current loans          : {summary['current_loans']}")
    print(f"Overdue loans          : {summary['overdue_loans']}")
    print(f"Pending reservations   : {summary['reservations']}")
    print(f"Low-stock titles       : {summary['low_stock_count']}")
    pause()


def action_low_stock():
    if not _require_admin():
        return
    print_header("Books with insufficient stock (fewer than 3 copies)")
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("NumStorage", "Stock", 8)])
    pause()


def action_circulation_frequency():
    if not _require_admin():
        return
    print_header("Circulation frequency (most borrowed first)")
    rows = stats_service.get_circulation_frequency()
    print_table(rows, [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("times", "Times", 8)])
    pause()


def action_charts_menu():
    if not _require_admin():
        return

    def _all_charts():
        for generator in (chart_generator.generate_circulation_bar_chart,
                          chart_generator.generate_stock_bar_chart,
                          chart_generator.generate_category_pie_chart,
                          chart_generator.generate_loan_status_pie_chart):
            path = generator()
            print_success(f"Chart saved: {path}") if path else print_error("A chart could not be generated.")
        pause()

    items = [
        ("c", "Circulation frequency bar chart", lambda: _show_chart(chart_generator.generate_circulation_bar_chart)),
        ("s", "Stock and availability bar chart", lambda: _show_chart(chart_generator.generate_stock_bar_chart)),
        ("p", "Category pie chart", lambda: _show_chart(chart_generator.generate_category_pie_chart)),
        ("l", "Loan status pie chart", lambda: _show_chart(chart_generator.generate_loan_status_pie_chart)),
        ("a", "All charts", _all_charts),
        ("x", "Back", None),
    ]
    run_menu("STATISTICAL CHARTS (saved as PNG in data/charts)", items)


def admin_data_menu():
    if not _require_admin():
        return
    items = [
        ("e", "Export users (CSV)", action_export_users),
        ("j", "Export books (JSON)", action_export_books),
        ("i", "Import data file (JSON or CSV)", action_import_data),
        ("p", "Create backup now", action_backup_now),
        ("o", "Restore database from backup", action_restore_backup),
        ("g", "View system log (last 20 lines)", action_view_log),
        ("x", "Back", None),
    ]
    run_menu("DATA IMPORT/EXPORT AND BACKUP", items)


def action_export_users():
    if not _require_admin():
        return
    path = export_users_csv()
    _report(path is not None, f"Users exported to {path}" if path else "User export failed. See logs.")


def action_export_books():
    if not _require_admin():
        return
    path = export_books_json()
    _report(path is not None, f"Books exported to {path}" if path else "Book export failed. See logs.")


def action_import_data():
    if not _require_admin():
        return
    print_header("Import data (JSON or CSV)")
    print("Records with a StudentId field are imported as users; records with a BookId field as books.")
    path = ask("Path to the data file", None)
    if path is None:
        return _cancelled()
    ok, msg, _count = import_file(path)
    _report(ok, msg)


def action_backup_now():
    if not _require_admin():
        return
    path = backup_manager.create_backup()
    _report(path is not None, f"Backup created: {path}" if path else "Backup failed. See logs.")


def action_restore_backup():
    if not _require_admin():
        return
    print_header("Restore database from backup")
    backups = backup_manager.list_backups()
    if not backups:
        return _report(False, "No backup files found in data/backup.")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")

    def _valid_index(value):
        if not value.isdigit() or not (1 <= int(value) <= len(backups)):
            return False, f"Enter a number between 1 and {len(backups)}."
        return True, ""

    choice = ask("Backup number", _valid_index)
    if choice is None:
        return _cancelled()
    if not confirm("This replaces the current database with the selected backup. Continue?"):
        return _cancelled()
    ok = backup_manager.restore_backup(backups[int(choice) - 1])
    _report(ok, "Database restored from backup." if ok
            else "Restore failed. Check logs/system.log for details.")


def action_view_log():
    if not _require_admin():
        return
    print_header("Last 20 log entries")
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
        for line in lines:
            print(line.rstrip())
        if not lines:
            print("(log is empty)")
    except FileNotFoundError:
        print_info("No log file yet.")
    except OSError as exc:
        print_error(f"Cannot read log file: {exc}")
    pause()
