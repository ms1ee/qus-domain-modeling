"""Command-line screens: main menu, user menu, administrator menu and sub-menus."""
import os

from config.database_mode import db_mode_manager
from config.settings import CHART_RETENTION_DAYS, FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.circulation_service import circulation_service
from services.data_io_service import data_io_service
from services.user_service import user_service
from ui.console import (CancelInput, Menu, MenuItem, ask, ask_optional, ask_password,
                        ask_valid, confirm, print_error, print_info, print_subtitle,
                        print_success, print_table, print_title)
from ui.help import show_help_menu
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.validators import validator

SEARCH_FIELDS = {
    "title": ("Title keyword", validator.validate_book_name),
    "author": ("Author name", validator.validate_author),
    "category": ("Category", validator.validate_category),
    "book_id": ("Book ID", validator.validate_book_id),
    "publisher": ("Publisher", validator.validate_publisher),
}


def _report(ok: bool, message: str) -> None:
    if ok:
        print_success(message)
    else:
        print_error(message)


def _non_empty(value: str):
    return (True, "") if value.strip() else (False, "Input cannot be empty.")


# ----------------------------------------------------------------- formatters

def _print_user_detail(user) -> None:
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Role       : {user.role_name}")
    print(f"  Created    : {user.create_time or '-'}")


def _print_users(users) -> None:
    rows = [[u.student_id, u.name, u.tel or "-", u.role_name, u.create_time or "-"] for u in users]
    print_table(["Student ID", "Name", "Contact", "Role", "Created"], rows)


def _print_book_detail(book) -> None:
    print(f"  Title      : {book.book_name}")
    print(f"  Book ID    : {book.book_id}")
    print(f"  Author     : {book.author}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Pub. date  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage}")
    print(f"  Available  : {book.num_can_borrow}")
    print(f"  Reserved   : {book.num_bookinged}")


def _print_books(books) -> None:
    rows = [[b.book_id, b.book_name, b.author, b.category or "-", b.publisher or "-",
             b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_bookinged]
            for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Pub. date",
                 "Stock", "Available", "Reserved"], rows)


def _print_loans(views) -> None:
    rows = []
    for v in views:
        status = "OVERDUE" if v["overdue"] else "On loan"
        rows.append([v["student_id"], v["user_name"] or "-", v["book_id"], v["book_name"],
                     v["borrow_time"], v["due_date"] or "-", status])
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"], rows)


def _print_reservations(views) -> None:
    rows = [[v["student_id"], v["book_id"], v["book_name"], v["booking_state"], v["borrow_time"]]
            for v in views]
    print_table(["Student ID", "Book ID", "Title", "Queue #", "Reserved on"], rows)


def _print_history(views) -> None:
    rows = [[v["book_id"], v["book_name"], v["borrow_time"], v["return_time"] or "-"] for v in views]
    print_table(["Book ID", "Title", "Borrowed", "Returned"], rows)


# ----------------------------------------------------------------- shared input

def _new_password() -> str:
    while True:
        password = ask_password("Password (6-40 characters): ")
        ok, err = validator.validate_password(password)
        if not ok:
            print_error(err)
            continue
        repeat = ask_password("Confirm password: ")
        if repeat != password:
            print_error("Passwords do not match. Please try again.")
            continue
        return password


def _borrower_id() -> str:
    """Regular users act only on their own account; administrators enter the student ID."""
    user = auth_service.current_user
    if user is not None and not user.is_administrator:
        return user.student_id
    return ask_valid("Student ID", validator.validate_student_id)


# ----------------------------------------------------------------- main menu

def main_menu() -> Menu:
    return Menu("LIBRARY MANAGEMENT SYSTEM", [
        MenuItem("l", "Login", login_flow),
        MenuItem("r", "Register new account", register_flow),
        MenuItem("i", "System information", system_information),
        MenuItem("h", "Help", show_help_menu),
    ], back_label="Exit system")


def login_flow() -> None:
    print_subtitle("Login")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    password = ask_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.current_user.is_administrator:
            admin_menu().run()
        else:
            user_menu("Logout").run()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def register_flow(by_admin: bool = False) -> None:
    print_subtitle("New user registration" if by_admin else "New account registration")
    student_id = ask_valid("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask_valid("Name (max 20 characters)", validator.validate_name)
    password = _new_password()
    tel = ask_valid("Contact phone or e-mail (Enter to skip)", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    _report(ok, message)
    if ok and by_admin and confirm_optional("Grant administrator privileges to this user?"):
        granted, grant_msg = user_service.set_admin_role(student_id, True)
        _report(granted, grant_msg)


def confirm_optional(question: str) -> bool:
    return ask(f"{question} (y/n): ").lower() in ("y", "yes")


def system_information() -> None:
    print_title("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log directory : {FILE_PATHS['log_dir']}")
    print(f"  Charts        : {FILE_PATHS['charts_dir']}")
    print(f"  Backups       : {FILE_PATHS['backup_dir']}")
    overview = circulation_service.get_system_overview()
    print(f"  Books / users : {overview['total_books']} / {overview['total_users']}")
    print(f"  Active loans  : {overview['active_loans']}")


# ----------------------------------------------------------------- regular user functions

def user_menu(back_label: str = "Logout") -> Menu:
    return Menu("USER MENU", [
        MenuItem("b", "Borrow a book", borrow_flow),
        MenuItem("r", "Return a book", return_flow),
        MenuItem("v", "Reserve an out-of-stock book", reserve_flow),
        MenuItem("c", "Cancel a reservation", cancel_reservation_flow),
        MenuItem("s", "Search books", search_flow),
        MenuItem("m", "My circulation history", my_history_flow),
        MenuItem("t", "Book status", book_status_flow),
    ], back_label=back_label)


def borrow_flow() -> None:
    print_subtitle("Borrow a book")
    student_id = _borrower_id()
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _report(*borrow_service.borrow_book(student_id, book_id))


def return_flow() -> None:
    print_subtitle("Return a book")
    student_id = _borrower_id()
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _report(*borrow_service.return_book(student_id, book_id))


def reserve_flow() -> None:
    print_subtitle("Reserve a book")
    student_id = _borrower_id()
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _report(*borrow_service.reserve_book(student_id, book_id))


def cancel_reservation_flow() -> None:
    print_subtitle("Cancel a reservation")
    student_id = _borrower_id()
    book_id = ask_valid("Book ID", validator.validate_book_id)
    _report(*borrow_service.cancel_reservation(student_id, book_id))


def search_flow() -> None:
    print_subtitle("Book search")
    options = {
        "1": ("Fuzzy search by title", ["title"]),
        "2": ("Exact search by author", ["author"]),
        "3": ("Filter by category", ["category"]),
        "4": ("Exact search by book ID", ["book_id"]),
        "5": ("Search by publisher", ["publisher"]),
        "6": ("Multi-condition search", ["title", "author", "category", "book_id", "publisher"]),
    }
    for key, (label, _) in options.items():
        print(f"  {key}. {label}")
    choice = ask("Choose search type ['!' to cancel]: ")
    if choice == "!":
        raise CancelInput()
    if choice not in options:
        print_error("Invalid search type.")
        return
    multi = choice == "6"
    criteria = {}
    for field in options[choice][1]:
        label, validate = SEARCH_FIELDS[field]
        if multi:
            label += " (Enter to skip)"
        value = ask_valid(label, validate, allow_empty=multi)
        if value:
            criteria[field] = value
    if not criteria:
        print_error("Please enter at least one search condition.")
        return
    books = book_service.search_books(**criteria)
    print_info(f"{len(books)} book(s) found.")
    _print_books(books)


def my_history_flow() -> None:
    print_subtitle("Circulation history")
    student_id = _borrower_id()
    data = circulation_service.get_user_circulation(student_id)
    print_subtitle("Currently borrowed")
    _print_loans(data["current"])
    print_subtitle("Reservations")
    _print_reservations(data["reservations"])
    print_subtitle("Past records")
    _print_history(data["history"])


def book_status_flow() -> None:
    print_subtitle("Book status")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    status = circulation_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    _print_book_detail(status["book"])
    print_subtitle("Currently on loan")
    _print_loans(status["active_loans"])
    print_subtitle("Reservation queue")
    _print_reservations(status["reservations"])
    print_info(f"Completed (returned) loans: {status['history_count']}")


# ----------------------------------------------------------------- administrator

def admin_menu() -> Menu:
    return Menu("ADMINISTRATOR MENU", [
        MenuItem("u", "User management", lambda: user_management_menu().run()),
        MenuItem("k", "Book management", lambda: book_management_menu().run()),
        MenuItem("c", "Circulation management", lambda: circulation_management_menu().run()),
        MenuItem("y", "System statistics", lambda: statistics_menu().run()),
        MenuItem("e", "Data import / export", lambda: data_menu().run()),
        MenuItem("p", "Backup and recovery", lambda: backup_menu().run()),
        MenuItem("f", "Regular user functions", lambda: user_menu("Back to admin menu").run()),
    ], back_label="Logout")


def user_management_menu() -> Menu:
    return Menu("USER MANAGEMENT", [
        MenuItem("a", "Add user", lambda: register_flow(by_admin=True)),
        MenuItem("l", "List all users", list_users),
        MenuItem("e", "Update user information", update_user_flow),
        MenuItem("d", "Delete user", delete_user_flow),
        MenuItem("p", "Change user role (admin/regular)", change_role_flow),
    ])


def list_users() -> None:
    _print_users(user_service.get_all_users())


def update_user_flow() -> None:
    print_subtitle("Update user")
    student_id = ask_valid("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    _print_user_detail(user)
    name = ask_optional("New name", validator.validate_name)
    tel = ask_optional("New contact", validator.validate_tel)
    password = None
    if confirm_optional("Change the password?"):
        password = _new_password()
    if name is None and tel is None and password is None:
        print_info("No changes were entered.")
        return
    ok, message = user_service.update_user(student_id, name=name, tel=tel, password=password)
    _report(ok, message)


def delete_user_flow() -> None:
    print_subtitle("Delete user")
    student_id = ask_valid("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    _print_user_detail(user)
    if not confirm("Delete this user and all of their circulation history?"):
        print_info("Deletion cancelled.")
        return
    _report(*user_service.delete_user(student_id))


def change_role_flow() -> None:
    print_subtitle("Change user role")
    student_id = ask_valid("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    _print_user_detail(user)
    make_admin = not user.is_administrator
    target = "administrator" if make_admin else "regular user"
    if not confirm(f"Change this user's role to {target}?"):
        print_info("Role change cancelled.")
        return
    _report(*user_service.set_admin_role(student_id, make_admin))


def book_management_menu() -> Menu:
    return Menu("BOOK MANAGEMENT", [
        MenuItem("a", "Add book", add_book_flow),
        MenuItem("u", "Update book information", update_book_flow),
        MenuItem("d", "Delete book", delete_book_flow),
        MenuItem("s", "Search books", search_flow),
        MenuItem("l", "List all books", lambda: _print_books(book_service.get_all_books())),
        MenuItem("t", "Book status", book_status_flow),
    ])


def add_book_flow() -> None:
    print_subtitle("Add book")
    book_id = ask_valid("Book ID (letters/digits/-_. max 30)", validator.validate_book_id)
    title = ask_valid("Title (max 30 characters)", validator.validate_book_name)
    author = ask_valid("Author (max 20 characters)", validator.validate_author)
    category = ask_valid("Category (max 10, Enter to skip)", validator.validate_category, allow_empty=True)
    publisher = ask_valid("Publisher (max 30, Enter to skip)", validator.validate_publisher, allow_empty=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD (Enter to skip)",
                             validator.validate_date, allow_empty=True)
    stock = ask_valid("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, message = book_service.add_book(
        book_name=title,
        book_id=book_id,
        auth=author,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock,
    )
    _report(ok, message)


def update_book_flow() -> None:
    print_subtitle("Update book")
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    _print_book_detail(book)
    print_info("Press Enter to keep the current value; type '-' to clear an optional field.")
    title = ask_optional("New title", validator.validate_book_name)
    author = ask_optional("New author", validator.validate_author)
    category = ask_optional("New category", validator.validate_category)
    publisher = ask_optional("New publisher", validator.validate_publisher)
    publish_time = ask_optional("New publication date", validator.validate_date)
    stock = ask_optional("New stock quantity", validator.validate_stock)
    if all(v is None for v in (title, author, category, publisher, publish_time, stock)):
        print_info("No changes were entered.")
        return
    ok, message = book_service.update_book(
        book_id,
        book_name=title,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=stock,
    )
    _report(ok, message)


def delete_book_flow() -> None:
    print_subtitle("Delete book")
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    _print_book_detail(book)
    if not confirm("Delete this book permanently?"):
        print_info("Deletion cancelled.")
        return
    _report(*book_service.delete_book(book_id))


def circulation_management_menu() -> Menu:
    return Menu("CIRCULATION MANAGEMENT", [
        MenuItem("l", "Active loans (incl. overdue)", list_active_loans),
        MenuItem("q", "Reservation queues", list_reservations),
        MenuItem("b", "Borrow on behalf of a user", borrow_flow),
        MenuItem("r", "Return on behalf of a user", return_flow),
    ])


def list_active_loans() -> None:
    _print_loans(circulation_service.get_active_loans())


def list_reservations() -> None:
    _print_reservations(circulation_service.get_all_reservations())


def statistics_menu() -> Menu:
    return Menu("SYSTEM STATISTICS", [
        MenuItem("o", "System overview", statistics_overview),
        MenuItem("i", "Low-stock books", low_stock_report),
        MenuItem("f", "Circulation frequency", frequency_report),
        MenuItem("c", "Generate charts (PNG)", generate_charts),
    ])


def statistics_overview() -> None:
    overview = circulation_service.get_system_overview()
    print_subtitle("System overview")
    entries = [
        ("Total books (titles)", "total_books"),
        ("Total copies in stock", "total_copies"),
        ("Registered users", "total_users"),
        ("Current loans", "active_loans"),
        ("Overdue loans", "overdue_loans"),
        ("Reservations", "reservations"),
        ("Low-stock titles", "low_stock_titles"),
    ]
    for label, key in entries:
        print(f"  {label:<24}: {overview[key]}")


def low_stock_report() -> None:
    print_subtitle(f"Books with stock below {LOW_STOCK_THRESHOLD}")
    rows = circulation_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
    print_table(["Title", "Book ID", "Current stock"],
                [[r["title"], r["book_id"], r["stock"]] for r in rows])


def frequency_report() -> None:
    print_subtitle("Circulation frequency (most borrowed first)")
    rows = circulation_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times borrowed"],
                [[i, r["book_id"], r["book_name"], r["frequency"]] for i, r in enumerate(rows, 1)])


def generate_charts() -> None:
    print_subtitle("Chart generation")
    removed = chart_generator.cleanup_old_charts(CHART_RETENTION_DAYS)
    if removed:
        print_info(f"Removed {removed} outdated chart file(s).")
    paths = chart_generator.generate_all()
    if not paths:
        print_info("No chart could be generated (no data or a file error occurred).")
        return
    for path in paths:
        print_success(f"Chart saved: {path}")


def data_menu() -> Menu:
    return Menu("DATA IMPORT / EXPORT", [
        MenuItem("u", "Export users to CSV", export_users),
        MenuItem("b", "Export books to JSON", export_books),
        MenuItem("i", "Import users/books from JSON or CSV", import_data),
    ])


def export_users() -> None:
    path = data_io_service.export_users_csv()
    if path:
        print_success(f"Users exported to {path}")
    else:
        print_error("User export failed. See the system log for details.")


def export_books() -> None:
    path = data_io_service.export_books_json()
    if path:
        print_success(f"Books exported to {path}")
    else:
        print_error("Book export failed. See the system log for details.")


def import_data() -> None:
    path = ask_valid("Path to the .json or .csv file", _non_empty)
    ok, message = data_io_service.import_data_file(path)
    _report(ok, message)


def backup_menu() -> Menu:
    return Menu("BACKUP AND RECOVERY", [
        MenuItem("c", "Create backup now", create_backup),
        MenuItem("r", "Restore from backup", restore_backup),
        MenuItem("l", "List backups", list_backups),
    ])


def create_backup() -> None:
    path = backup_service.create_backup()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. See the system log for details.")


def list_backups() -> None:
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index:>2}. {os.path.basename(path)}")


def restore_backup() -> None:
    print_subtitle("Restore from backup")
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found.")
        return
    list_backups()

    def _valid_index(value: str):
        if value.isdigit() and 1 <= int(value) <= len(backups):
            return True, ""
        return False, f"Enter a number between 1 and {len(backups)}."

    choice = ask_valid("Backup number", _valid_index)
    print_info("Restoring will overwrite the current database. A safety backup is created first.")
    if not confirm("Restore the database from the selected backup?"):
        print_info("Restore cancelled.")
        return
    if backup_service.restore_from_backup(backups[int(choice) - 1]):
        print_success("Database restored successfully.")
    else:
        print_error("Restore failed. The current database was not changed.")
