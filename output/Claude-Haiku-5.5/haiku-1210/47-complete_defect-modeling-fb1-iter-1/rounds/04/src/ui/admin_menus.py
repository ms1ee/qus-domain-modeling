"""Administrator menus. Every administrator action re-checks rights before running."""
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.query_service import query_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.console import (PermissionDenied, ask, ask_valid, confirm, print_error, print_info,
                        print_section, print_success, print_table)
from ui.displays import (print_book_detail, print_book_status, print_book_table,
                         print_circulation_table, print_user_table)
from ui.menu import MenuItem, run_menu
from ui.user_menus import (ask_new_password, book_status_flow, register_flow, report_result,
                           search_books_flow, user_main_menu)
from utils.chart_generator import chart_generator
from utils.validators import validator


def require_admin():
    user = auth_service.current_user
    if user is None or user.is_admin != 1:
        raise PermissionDenied("Permission denied: administrator rights are required.")


def admin_action(action):
    """Wrap an action so that administrator rights are verified before it runs."""
    def wrapper():
        require_admin()
        action()
    wrapper.__name__ = action.__name__
    return wrapper


def _ask_student_id():
    return ask_valid("Student ID", validator.validate_student_id)


def _ask_book_id():
    return ask_valid("Book ID", validator.validate_book_id)


def _optional_change(value):
    """'' (empty input) -> None (keep); '-' -> '' (clear); otherwise the new value."""
    if not value:
        return None
    if value == "-":
        return ""
    return value


# ----- user management -------------------------------------------------------
def list_users_flow():
    users = user_service.get_all_users()
    print_section(f"Users ({len(users)})")
    print_user_table(users)


def view_user_flow():
    sid = _ask_student_id()
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_user_table([user])
    history = query_service.get_user_history(sid)
    print_section("Currently borrowed")
    print_circulation_table(history["borrowed"])
    print_section("Reservations")
    print_circulation_table(history["reserved"])


def update_user_flow():
    sid = _ask_student_id()
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_user_table([user])
    print_info("Leave a field empty to keep its current value. Enter '-' to clear the contact.")
    name = ask_valid("New name", validator.validate_name, allow_empty=True)
    password = ask_new_password("New password") if confirm("Change the password?") else None
    tel_input = ask_valid("New contact", validator.validate_tel, allow_empty=True)
    tel = _optional_change(tel_input)
    report_result(user_service.update_user(sid, name=name or None, password=password, tel=tel))


def delete_user_flow():
    sid = _ask_student_id()
    current = auth_service.current_user
    if sid == current.student_id:
        print_error("You cannot delete the account you are currently logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_user_table([user])
    if not confirm(f"Permanently delete user '{user.name}' ({sid}) and all of their history?"):
        print_info("Deletion cancelled.")
        return
    report_result(user_service.delete_user(sid))


def change_role_flow():
    sid = _ask_student_id()
    current = auth_service.current_user
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_user_table([user])
    make_admin = confirm("Grant administrator rights? (answer 'n' to make a regular user)")
    if not make_admin and sid == current.student_id:
        print_error("You cannot revoke your own administrator rights.")
        return
    report_result(user_service.set_user_role(sid, make_admin))


def user_management_menu():
    require_admin()
    items = [
        MenuItem(key="1", label="List all users", action=admin_action(list_users_flow), shortcut="l"),
        MenuItem(key="2", label="Register a new user", action=admin_action(register_flow), shortcut="a"),
        MenuItem(key="3", label="View user details", action=admin_action(view_user_flow), shortcut="v"),
        MenuItem(key="4", label="Update user information", action=admin_action(update_user_flow), shortcut="e"),
        MenuItem(key="5", label="Delete user", action=admin_action(delete_user_flow), shortcut="x"),
        MenuItem(key="6", label="Change user permission (role)", action=admin_action(change_role_flow), shortcut="p"),
    ]
    run_menu("USER MANAGEMENT", items, back_label="Back to administrator menu")


# ----- book management -------------------------------------------------------
def add_book_flow():
    print_section("Add a new book")
    title = ask_valid("Book title (1-30 characters)", validator.validate_book_name)
    book_id = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_valid("Author", validator.validate_author)
    category = ask_valid("Category (optional)", validator.validate_category, allow_empty=True)
    publisher = ask_valid("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional)", validator.validate_date,
                             allow_empty=True)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
    report_result(book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock)))


def update_book_flow():
    book_id = _ask_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_book_detail(book)
    print_info("Leave a field empty to keep it unchanged; enter '-' to clear an optional field.")
    name = ask_valid("New title", validator.validate_book_name, allow_empty=True)
    author = ask_valid("New author", validator.validate_author, allow_empty=True)
    category = ask_valid("New category", validator.validate_category, allow_empty=True)
    publisher = ask_valid("New publisher", validator.validate_publisher, allow_empty=True)
    publish_time = ask_valid("New publication date", validator.validate_date, allow_empty=True)
    stock = ask_valid("New total stock", validator.validate_non_negative_int, allow_empty=True)
    report_result(book_service.update_book(
        book_id,
        book_name=name or None,
        auth=author or None,
        category=_optional_change(category),
        publisher=_optional_change(publisher),
        publish_time=_optional_change(publish_time),
        num_storage=int(stock) if stock else None,
    ))


def delete_book_flow():
    book_id = _ask_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_book_detail(book)
    if not confirm(f"Delete book '{book.book_name}' ({book_id})? Its circulation history will be removed."):
        print_info("Deletion cancelled.")
        return
    report_result(book_service.delete_book(book_id))


def list_books_flow():
    books = book_service.get_all_books()
    print_section(f"All books ({len(books)})")
    print_book_table(books)


def book_management_menu():
    require_admin()
    items = [
        MenuItem(key="1", label="Add a book", action=admin_action(add_book_flow), shortcut="a"),
        MenuItem(key="2", label="Update book information", action=admin_action(update_book_flow), shortcut="e"),
        MenuItem(key="3", label="Delete a book", action=admin_action(delete_book_flow), shortcut="x"),
        MenuItem(key="4", label="Search books", action=admin_action(search_books_flow), shortcut="s"),
        MenuItem(key="5", label="List all books", action=admin_action(list_books_flow), shortcut="l"),
        MenuItem(key="6", label="Book status (details and circulation)", action=admin_action(book_status_flow), shortcut="k"),
    ]
    run_menu("BOOK MANAGEMENT", items, back_label="Back to administrator menu")


# ----- circulation management ------------------------------------------------
def active_loans_flow():
    records = borrow_service.get_all_active_loans()
    print_section(f"Active loans ({len(records)})")
    print_circulation_table(records)


def overdue_flow():
    records = borrow_service.get_overdue_loans()
    print_section(f"Overdue loans ({len(records)})")
    print_circulation_table(records)


def reservation_queue_flow():
    book_id = _ask_book_id()
    records = borrow_service.get_reservation_queue(book_id)
    print_section(f"Reservation queue for {book_id}")
    print_circulation_table(records)


def force_return_flow():
    sid = _ask_student_id()
    book_id = _ask_book_id()
    report_result(borrow_service.return_book(sid, book_id))


def admin_borrow_flow():
    sid = _ask_student_id()
    book_id = _ask_book_id()
    report_result(borrow_service.borrow_book(sid, book_id))


def circulation_menu():
    require_admin()
    items = [
        MenuItem(key="1", label="List active loans", action=admin_action(active_loans_flow), shortcut="l"),
        MenuItem(key="2", label="List overdue loans", action=admin_action(overdue_flow), shortcut="o"),
        MenuItem(key="3", label="Reservation queue for a book", action=admin_action(reservation_queue_flow), shortcut="q"),
        MenuItem(key="4", label="Process a return for a student", action=admin_action(force_return_flow), shortcut="f"),
        MenuItem(key="5", label="Process a borrow for a student", action=admin_action(admin_borrow_flow), shortcut="n"),
    ]
    run_menu("CIRCULATION MANAGEMENT", items, back_label="Back to administrator menu")


# ----- statistics ------------------------------------------------------------
def summary_flow():
    summary = statistics_service.get_summary()
    print_section("System summary")
    labels = [
        ("Total book titles", "total_books"),
        ("Total copies", "total_copies"),
        ("Total users", "total_users"),
        ("Active loans", "active_loans"),
        ("Overdue loans", "overdue_loans"),
        ("Active reservations", "active_reservations"),
    ]
    for label, key in labels:
        print(f"  {label:<22}: {summary[key]}")


def low_stock_flow():
    rows = statistics_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print_section(f"Books with stock below {LOW_STOCK_THRESHOLD}")
    print_table(["Book title", "Book ID", "Stock", "Available"],
                [[r["BookName"], r["BookId"], r["NumStorage"], r["NumCanBorrow"]] for r in rows])


def frequency_flow():
    rows = statistics_service.get_circulation_frequency()
    print_section("Circulation frequency (most circulated first)")
    print_table(["Rank", "Book title", "Book ID", "Times circulated"],
                [[i, r["BookName"], r["BookId"], r["Times"]] for i, r in enumerate(rows, 1)])


def charts_flow():
    paths = statistics_service.generate_charts()
    if not paths:
        print_error("No charts were generated (there may be no data yet).")
    for path in paths:
        print_success(f"Chart saved: {path}")
    removed = chart_generator.cleanup_old_charts()
    print_info(f"Removed {removed} outdated chart file(s).")


def statistics_menu():
    require_admin()
    items = [
        MenuItem(key="1", label="System summary", action=admin_action(summary_flow), shortcut="s"),
        MenuItem(key="2", label="Low stock books", action=admin_action(low_stock_flow), shortcut="l"),
        MenuItem(key="3", label="Circulation frequency", action=admin_action(frequency_flow), shortcut="f"),
        MenuItem(key="4", label="Generate statistical charts (PNG)", action=admin_action(charts_flow), shortcut="c"),
    ]
    run_menu("SYSTEM STATISTICS", items, back_label="Back to administrator menu")


# ----- data management -------------------------------------------------------
def export_users_flow():
    report_result(data_io_service.export_users_csv())


def export_books_flow():
    report_result(data_io_service.export_books_json())


def import_users_flow():
    path = ask("Path to a JSON or CSV user file")
    report_result(data_io_service.import_users(path))


def import_books_flow():
    path = ask("Path to a JSON or CSV book file")
    report_result(data_io_service.import_books(path))


def backup_flow():
    report_result(backup_service.backup_database())


def restore_flow():
    backups = backup_service.list_backups()
    print_section("Available backups")
    if backups:
        for index, path in enumerate(backups, 1):
            print(f"  {index}. {path}")
    else:
        print_info("No backups found in data/backup.")
    entry = ask("Enter a backup file path or a backup number from the list")
    path = entry
    if entry.isdigit() and backups and 1 <= int(entry) <= len(backups):
        path = backups[int(entry) - 1]
    if not confirm("Restoring replaces the current database. Continue?"):
        print_info("Restore cancelled.")
        return
    report_result(backup_service.restore_database(path))


def log_flow():
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-30:]
    except FileNotFoundError:
        print_error("Log file not found.")
        return
    except PermissionError:
        print_error("Permission denied when reading the log file.")
        return
    except OSError as exc:
        print_error(f"Could not read the log file: {exc.strerror or exc}")
        return
    print_section("Recent system log entries")
    for line in lines:
        print(line.rstrip())


def data_menu():
    require_admin()
    items = [
        MenuItem(key="1", label="Export users to CSV", action=admin_action(export_users_flow), shortcut="u"),
        MenuItem(key="2", label="Export books to JSON", action=admin_action(export_books_flow), shortcut="j"),
        MenuItem(key="3", label="Import users (JSON/CSV)", action=admin_action(import_users_flow), shortcut="i"),
        MenuItem(key="4", label="Import books (JSON/CSV)", action=admin_action(import_books_flow), shortcut="m"),
        MenuItem(key="5", label="Back up the database now", action=admin_action(backup_flow), shortcut="p"),
        MenuItem(key="6", label="Restore the database from a backup", action=admin_action(restore_flow), shortcut="r"),
        MenuItem(key="7", label="View recent system log", action=admin_action(log_flow), shortcut="g"),
    ]
    run_menu("DATA MANAGEMENT", items, back_label="Back to administrator menu")


# ----- administrator main menu -----------------------------------------------
def admin_main_menu():
    require_admin()
    user = auth_service.current_user
    items = [
        MenuItem(key="1", label="User management", action=user_management_menu, shortcut="u"),
        MenuItem(key="2", label="Book management", action=book_management_menu, shortcut="k"),
        MenuItem(key="3", label="Circulation management", action=circulation_menu, shortcut="c"),
        MenuItem(key="4", label="System statistics", action=statistics_menu, shortcut="s"),
        MenuItem(key="5", label="Data management (import/export/backup)", action=data_menu, shortcut="d"),
        MenuItem(key="6", label="Regular user functions", action=user_main_menu, shortcut="r"),
    ]
    run_menu(f"ADMINISTRATOR MENU - {user.name}", items, back_label="Logout / back")
