"""Multi-level, shortcut-enabled command-line menus."""
import functools

from config import settings
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import BookService
from services.borrow_service import BorrowService
from services.stats_service import StatsService
from services.user_service import UserService
from ui.console import (ask, ask_new_password, confirm, print_line, print_table,
                        CancelInput, LogoutRequested, ExitRequested)
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager, report_database_status
from utils.logger import log_error
from utils.validators import validator

user_service = UserService()
book_service = BookService()
borrow_service = BorrowService()
stats_service = StatsService()


# ----- generic menu engine ---------------------------------------------------
def _find_item(items, choice):
    if choice.isdigit():
        index = int(choice)
        return items[index - 1] if 1 <= index <= len(items) else None
    for item in items:
        if item[0] == choice:
            return item
    return None


def run_menu(title, items, back_label="Back to previous menu"):
    """Display a menu until the user goes back. items: list of (shortcut, label, handler)."""
    while True:
        print()
        print_line()
        print(f" {title}")
        print_line("-")
        for number, (key, label, _handler) in enumerate(items, start=1):
            print(f"  {number:>2}. {label:<36} [{key}]")
        if back_label:
            print(f"   0. {back_label:<36} [0]")
        print_line("-")
        choice = input("Select an option: ").strip().lower()
        if back_label and choice in ("0", "back"):
            return
        selected = _find_item(items, choice)
        if selected is None:
            print("Invalid option. Enter a menu number or a shortcut key.")
            continue
        try:
            selected[2]()
        except (LogoutRequested, ExitRequested):
            raise
        except (EOFError, KeyboardInterrupt):
            raise
        except CancelInput:
            print("Operation cancelled. Returning to the menu.")
        except DatabaseError as exc:
            print(f"Database error: {exc}")
        except Exception as exc:  # The program must keep running after unexpected failures.
            log_error("menu_action", f"{type(exc).__name__}: {exc}")
            print("An unexpected error occurred; the operation was not completed.")


def admin_only(func):
    """Check administrator rights before running a protected menu."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: this function requires administrator rights.")
            return None
        return func(*args, **kwargs)
    return wrapper


def exit_system():
    raise ExitRequested()


def _sid() -> str:
    return auth_service.current_user.student_id


def _print_book(book):
    print_line("-")
    print(f" Title        : {book.book_name}")
    print(f" Book ID      : {book.book_id}")
    print(f" Author       : {book.author}")
    print(f" Category     : {book.category or '-'}")
    print(f" Publisher    : {book.publisher or '-'}")
    print(f" Publish date : {book.publish_time or '-'}")
    print(f" Total stock  : {book.num_storage}")
    print(f" Available    : {book.num_can_borrow}")
    print(f" Reservations : {book.num_booked}")
    print_line("-")


BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Stock", "Available", "Reserved"]


def _book_rows(books):
    return [[b.book_id, b.book_name, b.author, b.category or "-", b.num_storage,
             b.num_can_borrow, b.num_booked] for b in books]


# ----- guest menus -----------------------------------------------------------
def guest_menu():
    items = [
        ("l", "User login", login_flow),
        ("r", "User registration", register_flow),
        ("i", "System information", system_information),
        ("h", "Help information", help_menu),
        ("x", "Exit system", exit_system),
    ]
    run_menu(f"{settings.APP_NAME} - Main Menu", items, back_label=None)


def login_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    password = ask("Password", None, secret=True)
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        dashboard()
    except LogoutRequested:
        print("You have been logged out.")


def register_flow():
    print("Please enter your details to create a regular user account.")
    student_id = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact phone/email (optional)", validator.validate_contact, allow_empty=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(message)


def system_information():
    print_line()
    print(f" {settings.APP_NAME} v{settings.APP_VERSION}")
    print_line("-")
    report_database_status()
    print_line("-")
    print(f" Borrow limits      : regular users {settings.BORROW_LIMITS['user']}, "
          f"administrators {settings.BORROW_LIMITS['admin']}")
    print(f" Loan period        : {settings.LOAN_PERIOD_DAYS} days")
    print(f" Low stock warning  : fewer than {settings.LOW_STOCK_THRESHOLD} copies")
    print(f" Log file           : {settings.FILE_PATHS['log_file']}")
    print(f" Charts directory   : {settings.FILE_PATHS['charts_dir']}")
    print(f" Backup directory   : {settings.FILE_PATHS['backup_dir']}")


def help_menu():
    items = [
        ("f", "Input format instructions", help_formats),
        ("d", "Function descriptions", help_functions),
        ("k", "Shortcut keys", help_shortcuts),
        ("r", "Borrowing rules", help_rules),
    ]
    run_menu("Help Information", items)


def help_formats():
    print("\nInput format instructions:")
    print("  Student ID : 4-10 letters or digits, no spaces or symbols (e.g. S2024001)")
    print("  Password   : 6-20 characters, no spaces")
    print("  Name       : 1-20 characters (letters, digits, Chinese characters, spaces)")
    print("  Contact    : optional, up to 30 characters (phone number or e-mail)")
    print("  Book ID    : 1-30 characters, letters/digits/-/_/. (ISBN recommended)")
    print("  Date       : YYYY-MM-DD (e.g. 2024-03-15)")
    print("  Stock      : whole number, zero or greater")
    print("  Type 'cancel' at any prompt to abandon the current operation.")


def help_functions():
    print("\nFunction descriptions:")
    print("  Borrow / Return : borrow a book or return one you hold")
    print("  Reserve         : join the queue for a book that is out of stock")
    print("  Cancel reserve  : leave the reservation queue")
    print("  My history      : view current loans, reservations, and past returns")
    print("  Search books    : search by title, author, category, ID, or publisher")
    print("  Admin functions : user management, book management, circulation,")
    print("                    statistics, import/export, and backup/restore")


def help_shortcuts():
    print("\nShortcut keys:")
    print("  Enter the menu number or the letter shown in [brackets].")
    print("  0 - return to the previous menu (where available)")
    print("  h - help (from the main or dashboard menus)")
    print("  x - exit the system;  o - log out from a user dashboard")


def help_rules():
    print("\nBorrowing rules:")
    print(f"  * Regular users may hold up to {settings.BORROW_LIMITS['user']} books; "
          f"administrators up to {settings.BORROW_LIMITS['admin']}.")
    print("  * You cannot borrow the same book twice at the same time.")
    print("  * Borrowing requires available stock; otherwise reserve the book to join the queue.")
    print(f"  * Loan period is {settings.LOAN_PERIOD_DAYS} days; late returns are reported.")
    print("  * Returning a book releases it to the next reader in the reservation queue.")


def exit_from_help():
    return None


# ----- dashboards ------------------------------------------------------------
def dashboard():
    if auth_service.is_admin():
        admin_dashboard()
    else:
        user_dashboard()


def _logout():
    auth_service.logout()
    raise LogoutRequested()


def user_items():
    return [
        ("b", "Borrow a book", borrow_flow),
        ("r", "Return a book", return_flow),
        ("s", "Reserve a book", reserve_flow),
        ("c", "Cancel a reservation", cancel_reservation_flow),
        ("m", "My circulation history", my_history),
        ("f", "Search books", search_books_flow),
        ("d", "Book status details", book_status_flow),
    ]


def user_dashboard():
    items = user_items() + [
        ("h", "Help information", help_menu),
        ("o", "Logout", _logout),
        ("x", "Exit system", exit_system),
    ]
    run_menu(f"Regular User Menu - {auth_service.current_user.name}", items, back_label=None)


def admin_dashboard():
    items = [
        ("u", "User management", user_management_menu),
        ("g", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics", statistics_menu),
        ("e", "Data import/export and backup", data_menu),
        ("p", "Regular user functions", lambda: run_menu("Regular User Functions", user_items())),
        ("h", "Help information", help_menu),
        ("o", "Logout", _logout),
        ("x", "Exit system", exit_system),
    ]
    run_menu(f"Administrator Menu - {auth_service.current_user.name}", items, back_label=None)


# ----- regular user functions --------------------------------------------------
def borrow_flow():
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.borrow_book(_sid(), book_id)[1])


def return_flow():
    book_id = ask("Book ID to return", validator.validate_book_id)
    print(borrow_service.return_book(_sid(), book_id)[1])


def reserve_flow():
    book_id = ask("Book ID to reserve", validator.validate_book_id)
    print(borrow_service.reserve_book(_sid(), book_id)[1])


def cancel_reservation_flow():
    book_id = ask("Book ID of the reservation", validator.validate_book_id)
    print(borrow_service.cancel_reservation(_sid(), book_id)[1])


def my_history():
    data = borrow_service.get_user_circulation(_sid())
    print("\nCurrently borrowed:")
    print_table(["Book ID", "Title", "Borrowed", "Due date", "Status"],
                [[r.book_id, r.book_name, r.borrow_time, r.due_date, r.status] for r in data["borrowed"]])
    print("\nReservations:")
    print_table(["Book ID", "Title", "Queue number"],
                [[r.book_id, r.book_name, r.booking_state] for r in data["reservations"]])
    print("\nPast returns:")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r.book_id, r.book_name, r.borrow_time, r.return_time] for r in data["history"]])


def search_books_flow():
    print("Leave a field blank to skip it. At least one condition is required.")
    title = ask("Title keyword (partial match)", allow_empty=True)
    author = ask("Author (exact)", allow_empty=True)
    category = ask("Category (exact)", allow_empty=True)
    book_id = ask("Book ID (exact)", allow_empty=True)
    publisher = ask("Publisher (exact)", allow_empty=True)
    if not any([title, author, category, book_id, publisher]):
        print("No search condition was entered.")
        return
    results = book_service.search_books(title=title or None, author=author or None,
                                        category=category or None, book_id=book_id or None,
                                        publisher=publisher or None)
    print(f"\n{len(results)} book(s) found:")
    print_table(BOOK_HEADERS, _book_rows(results))


def book_status_flow():
    book_id = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    _print_book(book)
    print("Current loans and reservations:")
    records = borrow_service.get_book_circulation(book_id)
    print_table(["Student ID", "Borrowed", "Due date", "Status"],
                [[r.student_id, r.borrow_time, r.due_date, r.status] for r in records])


# ----- administrator menus -----------------------------------------------------
@admin_only
def user_management_menu():
    items = [
        ("l", "List all users", list_users),
        ("a", "Add user account", add_user_flow),
        ("v", "View user details", view_user_flow),
        ("u", "Update user information", update_user_flow),
        ("p", "Change user permission", change_permission_flow),
        ("d", "Delete user", delete_user_flow),
    ]
    run_menu("User Management", items)


def list_users():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time] for u in users])


def add_user_flow():
    student_id = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact (optional)", validator.validate_contact, allow_empty=True)
    role = ask("Role (1 = administrator, 0 = regular user)",
               lambda v: (True, "") if v in ("0", "1") else (False, "Enter 0 or 1."))
    print(user_service.add_user(student_id, name, password, tel or None, int(role))[1])


def view_user_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print(f" Student ID : {user.student_id}\n Name       : {user.name}\n Role       : {user.role_name}")
    print(f" Contact    : {user.tel or '-'}\n Created    : {user.create_time}\n Updated    : {user.update_time}")


def update_user_flow():
    student_id = ask("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    name = ask("New name (blank = keep)", validator.validate_name, allow_empty=True)
    tel_input = ask("New contact (blank = keep, '-' = clear)", validator.validate_contact,
                    allow_empty=True) if False else ask("New contact (blank = keep, '-' = clear)", None,
                                                       allow_empty=True)
    tel = None
    if tel_input == "-":
        tel = ""
    elif tel_input:
        tel = tel_input
    password = None
    if confirm("Change this user's password?"):
        password = ask_new_password()
    print(user_service.update_user(user.student_id, name=name or None, tel=tel, password=password)[1])


def change_permission_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id == _sid():
        print("You cannot change your own permission level.")
        return
    role = ask("New role (1 = administrator, 0 = regular user)",
               lambda v: (True, "") if v in ("0", "1") else (False, "Enter 0 or 1."))
    if confirm(f"Change the permission of '{student_id}'?"):
        print(user_service.set_user_role(student_id, int(role))[1])


def delete_user_flow():
    student_id = ask("Student ID to delete", validator.validate_student_id)
    if student_id == _sid():
        print("You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    if confirm(f"Permanently delete user '{user.student_id}' ({user.name})?"):
        print(user_service.delete_user(student_id)[1])
    else:
        print("Deletion cancelled.")


@admin_only
def book_management_menu():
    items = [
        ("a", "Add a book", add_book_flow),
        ("u", "Update book information", update_book_flow),
        ("d", "Delete a book", delete_book_flow),
        ("s", "Search books", search_books_flow),
        ("v", "View book status", book_status_flow),
        ("l", "List all books", list_books),
        ("w", "Low stock books", low_stock_flow),
    ]
    run_menu("Book Management", items)


def add_book_flow():
    title = ask("Book title", validator.validate_book_name)
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id):
        print(f"Book ID '{book_id}' already exists. Use 'Update book information' instead.")
        return
    author = ask("Author", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date,
                       allow_empty=True)
    stock = ask("Stock quantity", validator.validate_stock)
    ok, message = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                        publish_time or None, int(stock))
    print(message)


def update_book_flow():
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    _print_book(book)
    print("Press Enter to keep the current value.")
    fields = {}
    value = ask("New title", validator.validate_book_name, allow_empty=True)
    if value:
        fields["book_name"] = value
    value = ask("New author", validator.validate_author, allow_empty=True)
    if value:
        fields["author"] = value
    value = ask("New category", validator.validate_category, allow_empty=True)
    if value:
        fields["category"] = value
    value = ask("New publisher", validator.validate_publisher, allow_empty=True)
    if value:
        fields["publisher"] = value
    value = ask("New publication date (YYYY-MM-DD)", validator.validate_optional_date, allow_empty=True)
    if value:
        fields["publish_time"] = value
    value = ask("New total stock", validator.validate_stock, allow_empty=True)
    if value:
        fields["num_storage"] = int(value)
    if not fields:
        print("No changes were entered.")
        return
    print(book_service.update_book(book_id, **fields)[1])


def delete_book_flow():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    _print_book(book)
    if confirm(f"Permanently delete '{book.book_name}' ({book.book_id})?"):
        print(book_service.delete_book(book_id)[1])
    else:
        print("Deletion cancelled.")


def list_books():
    print_table(BOOK_HEADERS, _book_rows(book_service.get_all_books()))


def low_stock_flow():
    books = book_service.get_low_stock_books()
    print(f"Books with fewer than {settings.LOW_STOCK_THRESHOLD} copies in stock:")
    print_table(["Title", "Stock"], [[b.book_name, b.num_storage] for b in books])


@admin_only
def circulation_menu():
    items = [
        ("l", "List all circulation records", lambda: _show_records("all")),
        ("a", "Active loans", lambda: _show_records("active")),
        ("o", "Overdue records", lambda: _show_records("overdue")),
        ("v", "Reservation queue", lambda: _show_records("reserved")),
        ("b", "Borrow a book for a user", admin_borrow_flow),
        ("t", "Return a book for a user", admin_return_flow),
    ]
    run_menu("Circulation Management", items)


def _show_records(mode):
    records = borrow_service.get_records(mode)
    print_table(["Student ID", "Book ID", "Title", "Borrowed", "Returned", "Status"],
                [[r.student_id, r.book_id, r.book_name, r.borrow_time, r.return_time or "-", r.status]
                 for r in records])


def admin_borrow_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.borrow_book(student_id, book_id)[1])


def admin_return_flow():
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    print(borrow_service.return_book(student_id, book_id)[1])


@admin_only
def statistics_menu():
    items = [
        ("o", "System overview", overview),
        ("l", "Low stock books", low_stock_flow),
        ("f", "Circulation frequency", frequency),
        ("c", "Generate statistical charts", charts),
    ]
    run_menu("System Statistics", items)


def overview():
    stats = stats_service.get_overview()
    print(f" Total books          : {stats['total_books']}")
    print(f" Total copies         : {stats['total_copies']}")
    print(f" Total users          : {stats['total_users']}")
    print(f" Current loans        : {stats['active_loans']}")
    print(f" Current reservations : {stats['active_reservations']}")


def frequency():
    rows = stats_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times circulated"],
                [[i, r["BookId"], r["BookName"], r["Times"]] for i, r in enumerate(rows, start=1)])


def charts():
    if not chart_generator.available:
        print("matplotlib is not installed; charts cannot be generated.")
        return
    paths = stats_service.generate_charts()
    if not paths:
        print("Not enough data to generate charts.")
        return
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")


@admin_only
def data_menu():
    items = [
        ("u", "Export users to CSV", export_users_flow),
        ("j", "Export books to JSON", export_books_flow),
        ("i", "Import users (JSON/CSV)", import_users_flow),
        ("m", "Import books (JSON/CSV)", import_books_flow),
        ("b", "Create backup now", backup_now),
        ("r", "Restore from backup", restore_flow),
        ("c", "Clean old chart files", clean_charts),
    ]
    run_menu("Data Import/Export and Backup", items)


def _optional_path(label):
    return ask(label, allow_empty=True) or None


def export_users_flow():
    path = user_service.export_users_csv(_optional_path("Output file path (blank = default)"))
    print(f"Users exported to {path}" if path else "Export failed. Check the path and permissions.")


def export_books_flow():
    path = book_service.export_books_json(_optional_path("Output file path (blank = default)"))
    print(f"Books exported to {path}" if path else "Export failed. Check the path and permissions.")


def import_users_flow():
    path = ask("Path to a .json or .csv user file")
    print(user_service.import_users(path)[1])


def import_books_flow():
    path = ask("Path to a .json or .csv book file")
    print(book_service.import_books(path)[1])


def backup_now():
    path = backup_service.create_backup()
    print(f"Backup created: {path}" if path else "Backup failed. See the system log.")


def restore_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    choice = ask("Enter the backup number to restore")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("Invalid backup number.")
        return
    selected = backups[int(choice) - 1]
    if not confirm("This replaces the current database. Continue?"):
        print("Restore cancelled.")
        return
    if backup_service.restore_backup(selected):
        print("Database restored successfully. A safety backup of the previous state was created.")
    else:
        print("Restore failed. The current database was not changed.")


def clean_charts():
    removed = chart_generator.clean_old_charts()
    print(f"Removed {removed} chart file(s) older than 7 days.")
