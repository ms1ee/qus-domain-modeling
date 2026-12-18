"""Administrator menus: user management, book management, circulation, statistics and data."""
from config.settings import FILE_PATHS
from cli.console import (
    ask, ask_valid, confirm, print_header, print_table, press_enter, run_menu, show_result,
)
from cli.user_menu import BOOK_COLUMNS, register_flow, run_user_menu, search_flow, status_flow
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.validators import validator


# ---------------------------------------------------------------- user management
def _print_users(users):
    rows = [dict(user, Role="Admin" if user.get("IsAdmin") else "User") for user in users]
    print_table(rows, [("StudentId", "Student ID", 12), ("Name", "Name", 16), ("Role", "Role", 6),
                       ("tel", "Contact", 22), ("CreateTime", "Created", 19)])


def list_users():
    print_header("ALL USERS")
    _print_users(user_service.get_all_users())
    press_enter()


def view_user():
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    _print_users([user])
    press_enter()


def update_user_info():
    print_header("UPDATE USER")
    student_id = ask_valid("Student ID to update", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print("  Press Enter to keep the current value.")
    name = ask_valid("New name", validator.validate_name, optional=True)
    if name is None:
        return
    password = ask_valid("New password", validator.validate_password, optional=True)
    if password is None:
        return
    tel = ask_valid("New contact", validator.validate_tel, optional=True)
    if tel is None:
        return
    if not any([name, password, tel]):
        show_result(False, "No changes entered.")
        return
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    show_result(ok, message)


def change_role():
    print_header("CHANGE USER ROLE")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    answer = ask("Make this user an administrator? (y/n): ").lower()
    if answer not in ("y", "n"):
        show_result(False, "Please answer y or n.")
        return
    ok, message = user_service.set_user_role(student_id, answer == "y")
    show_result(ok, message)


def delete_user_flow():
    print_header("DELETE USER")
    student_id = ask_valid("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        return
    if student_id == auth_service.operator_id():
        show_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    if not confirm(f"Delete user {student_id} ({user['Name']}) and their circulation records?"):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    show_result(ok, message)


def run_user_management_menu():
    run_menu("USER MANAGEMENT", [
        ("1", "l", "List all users", list_users),
        ("2", "v", "View user details", view_user),
        ("3", "n", "Register new user", register_flow),
        ("4", "u", "Update user information", update_user_info),
        ("5", "p", "Change user role (permission)", change_role),
        ("6", "d", "Delete user", delete_user_flow),
    ], exit_label="Back")


# ---------------------------------------------------------------- book management
def add_book_flow():
    print_header("ADD BOOK")
    title = ask_valid("Book title", validator.validate_book_title)
    if title is None:
        return
    book_id = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return
    if book_service.get_book_by_id(book_id) is not None:
        show_result(False, "This Book ID already exists. Update the existing record instead.")
        return
    author = ask_valid("Author", validator.validate_author)
    if author is None:
        return
    category = ask_valid("Category", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_valid("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_valid("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
    if publish_time is None:
        return
    stock = ask_valid("Stock quantity", validator.validate_stock)
    if stock is None:
        return
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    show_result(ok, message)


def update_book_flow():
    print_header("UPDATE BOOK")
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    print(f"  Current: {book['BookName']} | {book['Auth']} | stock {book['NumStorage']}")
    print("  Press Enter to keep the current value.")
    changes = {}
    fields = [
        ("New title", validator.validate_book_title, "book_name"),
        ("New author", validator.validate_author, "auth"),
        ("New category", validator.validate_category, "category"),
        ("New publisher", validator.validate_publisher, "publisher"),
        ("New publication date (YYYY-MM-DD)", validator.validate_date, "publish_time"),
        ("New total stock", validator.validate_stock, "num_storage"),
    ]
    for prompt, validate, key in fields:
        value = ask_valid(prompt, validate, optional=True)
        if value is None:
            return
        if value:
            changes[key] = int(value) if key == "num_storage" else value
    if not changes:
        show_result(False, "No changes entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    show_result(ok, message)


def delete_book_flow():
    print_header("DELETE BOOK")
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    if not confirm(f"Delete '{book['BookName']}' ({book_id})?"):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)


def run_book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        ("1", "a", "Add book", add_book_flow),
        ("2", "u", "Update book information", update_book_flow),
        ("3", "d", "Delete book", delete_book_flow),
        ("4", "s", "Search books", search_flow),
        ("5", "t", "Book status", status_flow),
        ("6", "l", "List all books", list_all_books),
    ], exit_label="Back")


def list_all_books():
    print_header("ALL BOOKS")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    press_enter()


# ---------------------------------------------------------------- circulation management
def show_all_loans():
    print_header("ACTIVE LOANS")
    print_table(borrow_service.get_all_active_loans(), [
        ("StudentId", "Student", 12), ("BookId", "Book ID", 14), ("BookName", "Title", 24),
        ("BorrowTime", "Borrowed", 11), ("DueDate", "Due", 11), ("Status", "Status", 9),
    ])
    press_enter()


def show_overdue_loans():
    print_header("OVERDUE LOANS")
    print_table(borrow_service.get_overdue_loans(), [
        ("StudentId", "Student", 12), ("BookId", "Book ID", 14), ("BookName", "Title", 24),
        ("BorrowTime", "Borrowed", 11), ("DueDate", "Due", 11),
    ])
    press_enter()


def show_reservations():
    print_header("RESERVATION QUEUE")
    print_table(borrow_service.get_all_reservations(), [
        ("QueueNumber", "Queue", 6), ("BookId", "Book ID", 14), ("BookName", "Title", 24),
        ("StudentId", "Student", 12),
    ])
    press_enter()


def run_circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        ("1", "a", "All active loans", show_all_loans),
        ("2", "o", "Overdue loans", show_overdue_loans),
        ("3", "q2", "Reservation queue", show_reservations),
    ], exit_label="Back")


# ---------------------------------------------------------------- statistics
def show_summary():
    print_header("SYSTEM SUMMARY")
    summary = stats_service.get_summary()
    if not summary:
        show_result(False, "Statistics are unavailable.")
        return
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['active_reservations']}")
    press_enter()


def show_low_stock():
    print_header("LOW STOCK BOOKS (stock below 3)")
    print_table(stats_service.get_low_stock_books(), [
        ("BookName", "Title", 30), ("BookId", "Book ID", 14), ("NumStorage", "Stock", 6),
    ])
    press_enter()


def show_frequency():
    print_header("CIRCULATION FREQUENCY")
    print_table(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID", 14), ("BookName", "Title", 30), ("Times", "Times borrowed", 14),
    ])
    press_enter()


def make_charts():
    print_header("GENERATE CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No charts were generated (there may be no data yet).")
        return
    for path in paths:
        print(f"  Saved: {path}")
    press_enter()


def run_statistics_menu():
    run_menu("SYSTEM STATISTICS", [
        ("1", "s", "Overview summary", show_summary),
        ("2", "l", "Low stock books", show_low_stock),
        ("3", "f", "Circulation frequency", show_frequency),
        ("4", "c", "Generate charts (PNG)", make_charts),
    ], exit_label="Back")


# ---------------------------------------------------------------- data management
def export_users_flow():
    print_header("EXPORT USERS (CSV)")
    path = data_service.export_users_csv()
    show_result(path is not None, f"Users exported to {path}." if path else "Export failed. Check the log for details.")


def export_books_json_flow():
    print_header("EXPORT BOOKS (JSON)")
    path = data_service.export_books_json()
    show_result(path is not None, f"Books exported to {path}." if path else "Export failed. Check the log for details.")


def import_users_flow():
    print_header("IMPORT USERS (JSON or CSV)")
    path = ask("Path to file (or Enter to cancel): ")
    if not path:
        return
    ok, message = data_service.import_users(path)
    show_result(ok, message)


def import_books_flow():
    print_header("IMPORT BOOKS (JSON or CSV)")
    path = ask("Path to file (or Enter to cancel): ")
    if not path:
        return
    ok, message = data_service.import_books(path)
    show_result(ok, message)


def backup_now_flow():
    print_header("BACKUP DATABASE")
    path = backup_service.backup_database()
    show_result(path is not None, f"Backup saved to {path}." if path else "Backup failed. Check the log.")


def restore_flow():
    print_header("RESTORE DATABASE")
    backups = backup_service.list_backups()
    if not backups:
        show_result(False, f"No backups found in {FILE_PATHS['backup_dir']}.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = ask("Backup number to restore (Enter to cancel): ")
    if not choice:
        return
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        show_result(False, "Invalid backup number.")
        return
    selected = backups[int(choice) - 1]
    if not confirm("This will replace the current database (a safety backup is made first)."):
        show_result(False, "Restore cancelled.")
        return
    ok = backup_service.restore_database(selected)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. Check the log.")


def run_data_menu():
    run_menu("DATA IMPORT / EXPORT & BACKUP", [
        ("1", "u", "Export users (CSV)", export_users_flow),
        ("2", "o", "Export books (JSON)", export_books_json_flow),
        ("3", "m", "Import users (JSON/CSV)", import_users_flow),
        ("4", "i", "Import books (JSON/CSV)", import_books_flow),
        ("5", "k", "Backup database now", backup_now_flow),
        ("6", "x", "Restore database from backup", restore_flow),
    ], exit_label="Back")


# ---------------------------------------------------------------- administrator root
def run_admin_menu():
    name = auth_service.current_user.get("Name", "")
    run_menu(f"ADMINISTRATOR MENU - {name}", [
        ("1", "u", "User management", run_user_management_menu),
        ("2", "k", "Book management", run_book_management_menu),
        ("3", "c", "Circulation management", run_circulation_menu),
        ("4", "g", "System statistics and charts", run_statistics_menu),
        ("5", "d", "Data import/export and backup", run_data_menu),
        ("6", "f", "Regular user functions", run_user_menu),
    ], exit_label="Logout")
