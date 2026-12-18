"""Administrator menus: user, book, circulation, statistics and data management."""
from cli.console import ask, ask_new_password, ask_valid, confirm_action, print_header, print_table, run_menu
from cli.user_menu import run_user_menu
from cli.views import (
    book_search_flow,
    book_status_flow,
    print_book_detail,
    print_loans,
    print_reservations,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service, is_overdue
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _is_admin():
    user = auth_service.current_user
    return user is not None and user.is_administrator


def _admin_guard():
    if not _is_admin():
        print("  Administrator privileges are required for this function.")
        return False
    return True


def run_admin_menu():
    if not _admin_guard():
        return
    items = [
        (1, "us", "User management", user_management_menu),
        (2, "bk", "Book management", book_management_menu),
        (3, "ci", "Circulation management", circulation_menu),
        (4, "st", "System statistics", statistics_menu),
        (5, "da", "Data import/export and backup", data_menu),
        (6, "uf", "Regular user functions", run_user_menu),
    ]
    run_menu(f"ADMINISTRATOR MENU - {auth_service.current_user.name}", items, back_label="Logout", back_shortcut="b")


# ---------------------------------------------------------------- user management

def user_management_menu():
    if not _admin_guard():
        return
    items = [
        (1, "ls", "List all users", list_users_flow),
        (2, "vw", "View user details", view_user_flow),
        (3, "ad", "Add user", add_user_flow),
        (4, "up", "Update user information", update_user_flow),
        (5, "de", "Delete user", delete_user_flow),
        (6, "ro", "Change user role (permission)", change_role_flow),
    ]
    run_menu("USER MANAGEMENT", items)


def list_users_flow():
    users = user_service.get_all_users()
    rows = [
        [u.student_id, u.name, "Administrator" if u.is_administrator else "Regular user", u.tel or "-", u.create_time or "-"]
        for u in users
    ]
    print_table(["Student ID", "Name", "Role", "Contact", "Created"], rows)
    print(f"  {len(users)} user(s).")


def view_user_flow():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_administrator else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")
    records = borrow_service.get_user_records(user.student_id)
    print(f"  Current loans: {len(records['borrowed'])}, reservations: {len(records['reserved'])}")


def add_user_flow():
    print_header("Add User")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    name = ask_valid("Name: ", validator.validate_name)
    password = ask_new_password()
    tel = ask_valid("Contact (optional): ", validator.validate_contact, optional=True)
    make_admin = ask("Grant administrator role? [y/N]: ").lower() == "y"
    ok, message = user_service.register_user(student_id, name, password, tel)
    if ok and make_admin:
        _, role_message = user_service.set_admin_flag(student_id, 1)
        message += " " + role_message
    print(f"  {message}")


def update_user_flow():
    print_header("Update User Information")
    student_id = ask_valid("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print(f"  Current name: {user.name}, contact: {user.tel or '-'}")
    print("  Leave a field blank to keep its current value.")
    name = ask_valid("New name: ", validator.validate_name, optional=True)
    tel = ask_valid("New contact: ", validator.validate_contact, optional=True)
    password = ask_new_password() if ask("Change password? [y/N]: ").lower() == "y" else None
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    print(f"  {message}")


def delete_user_flow():
    print_header("Delete User")
    student_id = ask_valid("Student ID to delete: ", validator.validate_student_id)
    if student_id == auth_service.current_user.student_id:
        print("  You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    if not confirm_action(f"Delete user '{student_id}' ({user.name}) and all of their records?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print(f"  {message}")


def change_role_flow():
    print_header("Change User Role")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    if student_id == auth_service.current_user.student_id:
        print("  You cannot change your own role.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  User not found.")
        return
    print(f"  Current role: {'Administrator' if user.is_administrator else 'Regular user'}")
    value = ask_valid(
        "New role (1 = administrator, 0 = regular user): ",
        lambda v: (v in ("0", "1"), "Enter 0 or 1."),
    )
    if not confirm_action(f"Change the role of '{student_id}'?"):
        print("  Role change cancelled.")
        return
    ok, message = user_service.set_admin_flag(student_id, int(value))
    print(f"  {message}")


# ---------------------------------------------------------------- book management

def book_management_menu():
    if not _admin_guard():
        return
    items = [
        (1, "ad", "Add book", add_book_flow),
        (2, "up", "Update book information", update_book_flow),
        (3, "de", "Delete book", delete_book_flow),
        (4, "se", "Search books", book_search_flow),
        (5, "ss", "Book status and circulation", book_status_flow),
    ]
    run_menu("BOOK MANAGEMENT", items)


def add_book_flow():
    print_header("Add Book")
    title = ask_valid("Title (1-30 characters): ", validator.validate_book_name)
    book_id = ask_valid("Book ID (ISBN recommended): ", validator.validate_book_id)
    author = ask_valid("Author (1-20 characters): ", validator.validate_author)
    category = ask_valid("Category (optional, max 10): ", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher (optional, max 30): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date (optional, YYYY-MM-DD): ", validator.validate_date, optional=True)
    stock = ask_valid("Stock quantity (default 0): ", validator.validate_non_negative_int, optional=True)
    ok, message = book_service.add_book(
        book_name=title,
        book_id=book_id,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=stock or 0,
    )
    print(f"  {message}")


def update_book_flow():
    print_header("Update Book Information")
    book_id = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    print_book_detail(book)
    print("  Leave a field blank to keep its current value.")
    title = ask_valid("New title: ", validator.validate_book_name, optional=True)
    author = ask_valid("New author: ", validator.validate_author, optional=True)
    category = ask_valid("New category: ", validator.validate_category, optional=True)
    publisher = ask_valid("New publisher: ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("New publication date (YYYY-MM-DD): ", validator.validate_date, optional=True)
    stock = ask_valid("New stock quantity: ", validator.validate_non_negative_int, optional=True)
    ok, message = book_service.update_book(
        book_id,
        book_name=title,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=stock,
    )
    print(f"  {message}")


def delete_book_flow():
    print_header("Delete Book")
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        return
    print_book_detail(book)
    if not confirm_action(f"Delete book '{book.book_name}' ({book.book_id})? Its circulation history will be removed."):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print(f"  {message}")


# ---------------------------------------------------------------- circulation management

def circulation_menu():
    if not _admin_guard():
        return
    items = [
        (1, "al", "All active loans", active_loans_flow),
        (2, "od", "Overdue loans", overdue_flow),
        (3, "rq", "Reservation queue of a book", queue_flow),
        (4, "fr", "Return a book on behalf of a user", force_return_flow),
    ]
    run_menu("CIRCULATION MANAGEMENT", items)


def active_loans_flow():
    print_header("Active Loans")
    print_loans(borrow_service.get_all_active_loans())


def overdue_flow():
    print_header("Overdue Loans")
    overdue = borrow_service.get_overdue_loans()
    print_loans(overdue)
    print(f"  {len(overdue)} overdue loan(s).")


def queue_flow():
    print_header("Reservation Queue")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    print_reservations(borrow_service.get_reservation_queue(book_id))


def force_return_flow():
    print_header("Return on Behalf of a User")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    print(f"  {message}")


# ---------------------------------------------------------------- statistics

def statistics_menu():
    if not _admin_guard():
        return
    items = [
        (1, "ov", "System overview", overview_flow),
        (2, "ls", "Low-stock books", low_stock_flow),
        (3, "cf", "Circulation frequency ranking", frequency_flow),
        (4, "ch", "Generate statistical charts (PNG)", charts_flow),
    ]
    run_menu("SYSTEM STATISTICS", items)


def overview_flow():
    overview = stats_service.get_overview()
    labels = [
        ("Total books", "total_books"),
        ("Total users", "total_users"),
        ("Current loans", "active_loans"),
        ("Current reservations", "active_reservations"),
        ("Available copies", "available_copies"),
    ]
    print_table(["Metric", "Value"], [[label, overview[key]] for label, key in labels])


def low_stock_flow():
    print_header("Books with Insufficient Stock (fewer than 3 copies)")
    books = stats_service.get_low_stock_books()
    print_table(["Book ID", "Title", "Current Stock"], [[b.book_id, b.book_name, b.num_storage] for b in books])


def frequency_flow():
    print_header("Circulation Frequency (highest first)")
    rows = stats_service.get_circulation_frequency()
    print_table(
        ["Rank", "Book ID", "Title", "Circulations"],
        [[index, r["BookId"], r["BookName"], r["Times"]] for index, r in enumerate(rows, start=1)],
    )


def charts_flow():
    print_header("Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data or a chart error occurred).")
    for path in paths:
        print(f"  Saved: {path}")
    removed = chart_generator.cleanup_old_charts()
    if removed:
        print(f"  Removed {removed} outdated chart file(s).")


# ---------------------------------------------------------------- data management

def data_menu():
    if not _admin_guard():
        return
    items = [
        (1, "eu", "Export users (CSV)", export_users_flow),
        (2, "eb", "Export books (JSON)", export_books_flow),
        (3, "iu", "Import users (JSON or CSV)", import_users_flow),
        (4, "ib", "Import books (JSON or CSV)", import_books_flow),
        (5, "bk", "Create backup now", backup_flow),
        (6, "lb", "List backups", list_backups_flow),
        (7, "rb", "Restore from backup", restore_flow),
    ]
    run_menu("DATA IMPORT / EXPORT AND BACKUP", items)


def _report(path, success_text):
    if path:
        print(f"  {success_text}: {path}")
    else:
        print("  Export failed. Check the file permissions and the system log.")


def export_users_flow():
    _report(data_io_service.export_users_csv(), "Users exported to")


def export_books_flow():
    _report(data_io_service.export_books_json(), "Books exported to")


def _ask_import_path():
    path = ask("Path to a .json or .csv file (blank to cancel): ").strip('"').strip("'")
    return path or None


def import_users_flow():
    path = _ask_import_path()
    if path is None:
        return
    ok, message = data_io_service.import_users(path)
    print(f"  {message}")


def import_books_flow():
    path = _ask_import_path()
    if path is None:
        return
    ok, message = data_io_service.import_books(path)
    print(f"  {message}")


def backup_flow():
    path = backup_service.create_backup()
    if path:
        print(f"  Backup created: {path}")
    else:
        print("  Backup failed. Check the system log for details.")


def list_backups_flow():
    backups = backup_service.list_backups()
    print_table(["Backup file"], [[b] for b in backups])


def restore_flow():
    print_header("Restore from Backup")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = ask("Enter the backup number to restore (blank to cancel): ")
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print("  Restore cancelled.")
        return
    selected = backups[int(choice) - 1]
    if not confirm_action("Restoring overwrites the current database. Continue?"):
        print("  Restore cancelled.")
        return
    ok, message = backup_service.restore_backup(selected)
    print(f"  {message}")
