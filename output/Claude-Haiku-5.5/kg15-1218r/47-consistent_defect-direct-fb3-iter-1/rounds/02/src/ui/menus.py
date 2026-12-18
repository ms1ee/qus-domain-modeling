"""Multi-level command-line menus for guests, regular users and administrators."""
import datetime
import os

from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    CancelInput,
    ExitProgram,
    Menu,
    MenuItem,
    confirm,
    print_table,
    read_input,
    read_password,
)
from utils.backup import backup_manager
from utils.database import init_database
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]


def _stamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _optional_or_clear(validator_func):
    """Validator that also accepts '-' (used to clear optional fields)."""
    def wrapper(value):
        if value == "-":
            return True, ""
        return validator_func(value)
    return wrapper


# ----- help ------------------------------------------------------------------
def show_help():
    print(
        """
=== Help ===
1. Input formats
   - Student ID : 1-20 letters or digits (no special characters), e.g. 2023001
   - Name       : 1-20 Chinese or English letters (spaces . ' - allowed)
   - Password   : 6-40 characters
   - Book ID    : 1-30 letters, digits or hyphens (ISBN recommended)
   - Dates      : YYYY-MM-DD, e.g. 2024-01-31 (must be a real date)
   - Contact    : phone number or e-mail address (optional, max 30 characters)
   - Stock      : a non-negative whole number

2. Functions
   - Borrow  : up to 5 books for regular users, 10 for administrators;
               at most 2 copies of the same book; loan period 30 days.
   - Return  : closes an active loan. The next reservation in the queue
               receives the returned copy automatically.
   - Reserve : only for books with no copy on the shelf; the queue cannot
               exceed the stock quantity.
   - History : your current loans, reservations and past returns.
   - Search  : fuzzy title search plus exact filters (author, category,
               book ID, publisher); blank fields are ignored.
   - Admin   : user management, book management, circulation overview,
               statistics and charts, import/export, backup and restore.

3. Navigation and shortcuts
   - Type the option number or its shortcut letter shown in brackets.
   - 0 goes back to the previous menu (logs out from the role menu,
     exits from the main menu).
   - ? shows short key usage in any menu.
   - /cancel at any input prompt cancels the current operation.
"""
    )


# ----- circulation actions ---------------------------------------------------
def _student_for_action():
    """Regular users always act on their own account; others enter a student ID."""
    user = auth_service.current_user
    if user is not None and not auth_service.is_admin():
        return user["StudentId"]
    return read_input("Student ID: ", validator.validate_student_id)


def action_borrow():
    student_id = _student_for_action()
    book_id = read_input("Book ID: ", validator.validate_book_id)
    _, message = borrow_service.borrow_book(student_id, book_id)
    print(message)


def action_return():
    student_id = _student_for_action()
    book_id = read_input("Book ID: ", validator.validate_book_id)
    _, message = borrow_service.return_book(student_id, book_id)
    print(message)


def action_reserve():
    student_id = _student_for_action()
    book_id = read_input("Book ID: ", validator.validate_book_id)
    _, message = borrow_service.reserve_book(student_id, book_id)
    print(message)


def action_my_history():
    student_id = _student_for_action()
    history = borrow_service.get_user_history(student_id)
    if history is None:
        print("Could not load the circulation history.")
        return
    print(f"\n--- Currently borrowed ({len(history['borrowing'])}) ---")
    print_table(history["borrowing"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("DueDate", "Due"), ("Status", "Status"),
    ])
    print(f"\n--- Reservations ({len(history['reservations'])}) ---")
    print_table(history["reservations"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue #"),
    ])
    print(f"\n--- Past records ({len(history['returned'])}) ---")
    print_table(history["returned"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned"),
    ])


def action_search_books():
    print("Fill in any of the conditions below (leave blank to skip).")
    title = read_input("Title (fuzzy): ", validator.validate_book_title, allow_empty=True)
    author = read_input("Author (exact): ", validator.validate_author, allow_empty=True)
    category = read_input("Category (exact): ", validator.validate_category, allow_empty=True)
    book_id = read_input("Book ID (exact): ", validator.validate_book_id, allow_empty=True)
    publisher = read_input("Publisher (exact): ", validator.validate_publisher, allow_empty=True)
    results = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        book_id=book_id or None, publisher=publisher or None,
    )
    print(f"\nFound {len(results)} book(s):")
    print_table(results, BOOK_COLUMNS)


def action_book_status():
    book_id = read_input("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print(f"\nTitle     : {book['BookName']}")
    print(f"Book ID   : {book['BookId']}")
    print(f"Author    : {book['Auth']}")
    print(f"Category  : {book['Category'] or '-'}")
    print(f"Publisher : {book['Publisher'] or '-'}")
    print(f"Published : {book['PublishTime'] or '-'}")
    print(f"Stock     : total {book['NumStorage']}, available {book['NumCanBorrow']}, "
          f"reserved {book['NumBookinged']}")
    print("\nCurrent loans:")
    print_table(status["loans"], [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed"),
        ("DueDate", "Due"), ("Overdue", "Overdue"),
    ])
    print("\nReservation queue:")
    print_table(status["reservations"], [
        ("BookingState", "Queue #"), ("StudentId", "Student ID"), ("Name", "Name"),
    ])


def build_regular_menu(include_logout=True):
    items = [
        MenuItem("1", "b", "Borrow a book", action_borrow),
        MenuItem("2", "r", "Return a book", action_return),
        MenuItem("3", "v", "Reserve an out-of-stock book", action_reserve),
        MenuItem("4", "m", "My circulation history", action_my_history),
        MenuItem("5", "s", "Search books", action_search_books),
        MenuItem("6", "t", "Book status (details and loans)", action_book_status),
    ]
    if include_logout:
        items.append(MenuItem("0", "o", "Logout", _logout_action))
    return Menu("Regular User Menu", items)


def _logout_action():
    _, message = auth_service.logout()
    print(message)
    return True


def build_anonymous_circulation_menu():
    return Menu("Circulation (no login required)", [
        MenuItem("1", "b", "Borrow a book", action_borrow),
        MenuItem("2", "r", "Return a book", action_return),
        MenuItem("3", "v", "Reserve an out-of-stock book", action_reserve),
    ])


# ----- book management (administrator) ---------------------------------------
def action_add_book():
    title = read_input("Book title: ", validator.validate_book_title)
    book_id = read_input("Book ID (unique, ISBN recommended): ", validator.validate_book_id)
    author = read_input("Author: ", validator.validate_author)
    category = read_input("Category (optional): ", validator.validate_category, allow_empty=True)
    publisher = read_input("Publisher (optional): ", validator.validate_publisher, allow_empty=True)
    publish_time = read_input("Publication date YYYY-MM-DD (optional): ", validator.validate_date, allow_empty=True)
    stock = read_input("Stock quantity: ", lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
    _, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, stock
    )
    print(message)


def action_update_book():
    book_id = read_input("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print("Press Enter to keep the current value. Use '-' to clear an optional field.")
    changes = {}

    title = read_input(f"Title [{book['BookName']}]: ", validator.validate_book_title, allow_empty=True)
    if title:
        changes["book_name"] = title
    author = read_input(f"Author [{book['Auth']}]: ", validator.validate_author, allow_empty=True)
    if author:
        changes["auth"] = author
    category = read_input(
        f"Category [{book['Category'] or '-'}]: ", _optional_or_clear(validator.validate_category), allow_empty=True
    )
    if category:
        changes["category"] = "" if category == "-" else category
    publisher = read_input(
        f"Publisher [{book['Publisher'] or '-'}]: ", _optional_or_clear(validator.validate_publisher), allow_empty=True
    )
    if publisher:
        changes["publisher"] = "" if publisher == "-" else publisher
    publish_time = read_input(
        f"Publication date [{book['PublishTime'] or '-'}]: ",
        _optional_or_clear(validator.validate_date),
        allow_empty=True,
    )
    if publish_time:
        changes["publish_time"] = "" if publish_time == "-" else publish_time
    stock = read_input(
        f"Stock quantity [{book['NumStorage']}]: ",
        lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
        allow_empty=True,
    )
    if stock:
        changes["num_storage"] = stock

    if not changes:
        print("No changes were entered.")
        return
    _, message = book_service.update_book(book_id, **changes)
    print(message)


def action_delete_book():
    book_id = read_input("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    if not confirm(f"Delete '{book['BookName']}' (ID: {book['BookId']})? This cannot be undone."):
        print("Deletion cancelled.")
        return
    _, message = book_service.delete_book(book_id)
    print(message)


def action_list_books():
    books = book_service.get_all_books()
    print(f"\n{len(books)} book(s) in the catalogue:")
    print_table(books, BOOK_COLUMNS)


def build_book_menu():
    return Menu("Book Management", [
        MenuItem("1", "a", "Add a book", action_add_book),
        MenuItem("2", "u", "Update book information", action_update_book),
        MenuItem("3", "d", "Delete a book", action_delete_book),
        MenuItem("4", "s", "Search books", action_search_books),
        MenuItem("5", "t", "Book status (details and loans)", action_book_status),
        MenuItem("6", "l", "List all books", action_list_books),
    ])


# ----- user management (administrator) ---------------------------------------
def action_list_users():
    users = user_service.get_all_users()
    print(f"\n{len(users)} user(s):")
    print_table(users, USER_COLUMNS)


def action_view_user():
    student_id = read_input("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    role = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"Student ID : {user['StudentId']}\nName       : {user['Name']}\n"
          f"Role       : {role}\nContact    : {user['tel'] or '-'}\n"
          f"Created    : {user['CreateTime']}\nUpdated    : {user['UpdateTime']}")


def action_register_user():
    student_id = read_input("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = read_input("Name: ", validator.validate_name)
    password = read_password("Password (6-40 characters): ", validator.validate_password)
    confirm_pw = read_password("Confirm password: ")
    if password != confirm_pw:
        print("Passwords do not match. Registration cancelled.")
        return
    tel = read_input("Contact (phone/e-mail, optional): ", validator.validate_tel, allow_empty=True)
    _, message = user_service.register_user(student_id, name, password, tel or None)
    print(message)


def action_update_user():
    student_id = read_input("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    name = read_input(f"New name [{user['Name']}] (Enter to keep): ", validator.validate_name, allow_empty=True)
    password = read_password("New password (Enter to keep): ", validator.validate_password, allow_empty=True)
    raw_tel = read_input(
        f"New contact [{user['tel'] or '-'}] (Enter to keep, '-' to clear): ",
        _optional_or_clear(validator.validate_tel),
        allow_empty=True,
    )
    tel = None
    if raw_tel == "-":
        tel = ""
    elif raw_tel:
        tel = raw_tel
    _, message = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel,
    )
    print(message)


def action_change_role():
    student_id = read_input("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    if auth_service.current_user and student_id == auth_service.current_user["StudentId"]:
        print("You cannot change your own role.")
        return
    make_admin = int(user["IsAdmin"] or 0) != 1
    target = "administrator" if make_admin else "regular user"
    if not confirm(f"Change the role of {student_id} to {target}?"):
        print("Cancelled.")
        return
    _, message = user_service.set_user_role(student_id, make_admin)
    print(message)


def action_delete_user():
    student_id = read_input("Student ID to delete: ", validator.validate_student_id)
    if auth_service.current_user and student_id == auth_service.current_user["StudentId"]:
        print("You cannot delete the account you are logged in with.")
        return
    if user_service.get_user_by_id(student_id) is None:
        print("User not found.")
        return
    if not confirm(f"Delete user {student_id}? Returned-history records will be removed too."):
        print("Deletion cancelled.")
        return
    _, message = user_service.delete_user(student_id)
    print(message)


def build_user_management_menu():
    return Menu("User Management", [
        MenuItem("1", "l", "List all users", action_list_users),
        MenuItem("2", "r", "Register a new user", action_register_user),
        MenuItem("3", "v", "View user details", action_view_user),
        MenuItem("4", "e", "Update user information", action_update_user),
        MenuItem("5", "p", "Change user role (permission)", action_change_role),
        MenuItem("6", "d", "Delete a user", action_delete_user),
    ])


# ----- circulation management (administrator) --------------------------------
def action_list_loans():
    loans = borrow_service.get_active_loans()
    print(f"\n{len(loans)} active loan(s):")
    print_table(loans, [
        ("StudentId", "Student ID"), ("StudentName", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue"),
    ])


def action_list_overdue():
    loans = borrow_service.get_overdue_loans()
    print(f"\n{len(loans)} overdue loan(s):")
    print_table(loans, [
        ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"), ("DueDate", "Due"),
    ])


def action_list_reservations():
    reservations = borrow_service.get_reservations()
    print(f"\n{len(reservations)} pending reservation(s):")
    print_table(reservations, [
        ("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"), ("QueueNo", "Queue #"),
    ])


def build_circulation_menu():
    return Menu("Circulation Management", [
        MenuItem("1", "l", "List active loans", action_list_loans),
        MenuItem("2", "o", "List overdue loans", action_list_overdue),
        MenuItem("3", "r", "Process a return (on behalf of a user)", action_return),
        MenuItem("4", "q", "List reservation queues", action_list_reservations),
        MenuItem("5", "b", "Borrow on behalf of a user", action_borrow),
    ])


# ----- statistics (administrator) --------------------------------------------
def action_totals():
    totals = stats_service.get_totals()
    counts = stats_service.get_loan_and_reservation_counts()
    if totals is None:
        print("Could not load totals.")
        return
    print(f"Total books (titles/IDs) : {totals['books']}")
    print(f"Total copies             : {totals['copies']}")
    print(f"Total users              : {totals['users']}")
    print(f"Current loans            : {counts['loans']}")
    print(f"Current reservations     : {counts['reservations']}")


def action_low_stock():
    rows = stats_service.get_low_stock_books()
    print(f"\n{len(rows)} book(s) with stock below 5:")
    print_table(rows, [
        ("BookId", "Book ID"), ("BookName", "Title"), ("CurrentStock", "Current stock"),
        ("TotalCopies", "Total copies"),
    ])


def action_frequency():
    rows = stats_service.get_circulation_frequency()
    print("\nCirculation frequency (highest first):")
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")])


def action_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print("No chart data is available yet.")
        return
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")


def build_stats_menu():
    return Menu("System Statistics", [
        MenuItem("1", "t", "Totals and current loans/reservations", action_totals),
        MenuItem("2", "l", "Low-stock books", action_low_stock),
        MenuItem("3", "f", "Circulation frequency", action_frequency),
        MenuItem("4", "c", "Generate statistical charts (PNG)", action_charts),
    ])


# ----- import / export (administrator) ---------------------------------------
def _format_validator(value):
    if value.lower() in ("csv", "json"):
        return True, ""
    return False, "Format must be csv or json."


def _output_path(default_name_prefix, fmt):
    return os.path.join(FILE_PATHS["export_dir"], f"{default_name_prefix}_{_stamp()}.{fmt}")


def action_export_users():
    fmt = (read_input("Export format csv/json [csv]: ", _format_validator, allow_empty=True) or "csv").lower()
    default = _output_path("users", fmt)
    path = read_input(f"Output file [{default}]: ", allow_empty=True) or default
    _, message = data_io_service.export_users(path.strip('"'), fmt)
    print(message)


def action_export_books():
    fmt = (read_input("Export format json/csv [json]: ", _format_validator, allow_empty=True) or "json").lower()
    default = _output_path("books", fmt)
    path = read_input(f"Output file [{default}]: ", allow_empty=True) or default
    _, message = data_io_service.export_books(path.strip('"'), fmt)
    print(message)


def action_import_users():
    path = read_input("Path to a .json or .csv user file: ")
    _, message = data_io_service.import_users(path.strip('"'))
    print(message)


def action_import_books():
    path = read_input("Path to a .json or .csv book file: ")
    _, message = data_io_service.import_books(path.strip('"'))
    print(message)


def build_data_menu():
    return Menu("Data Import / Export", [
        MenuItem("1", "u", "Export user data (default CSV)", action_export_users),
        MenuItem("2", "b", "Export book data (default JSON)", action_export_books),
        MenuItem("3", "i", "Import users (JSON/CSV)", action_import_users),
        MenuItem("4", "m", "Import books (JSON/CSV)", action_import_books),
    ])


# ----- backup and recovery (administrator) -----------------------------------
def action_create_backup():
    path = backup_manager.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")


def action_list_backups():
    backups = backup_manager.list_backups()
    if not backups:
        print("No backups found.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {os.path.basename(path)}")


def action_restore_backup():
    backups = backup_manager.list_backups()
    if not backups:
        print("No backups found.")
        return
    action_list_backups()
    choice = read_input(
        "Select a backup number: ",
        lambda v: (v.isdigit() and 1 <= int(v) <= len(backups), "Invalid selection."),
    )
    if not confirm("Restoring replaces the current data. Continue?"):
        print("Restore cancelled.")
        return
    if backup_manager.restore_database(backups[int(choice) - 1]):
        print("Database restored successfully.")
    else:
        print("Restore failed. The current data was not changed.")


def build_backup_menu():
    return Menu("Backup and Recovery", [
        MenuItem("1", "c", "Create a backup now", action_create_backup),
        MenuItem("2", "l", "List backups", action_list_backups),
        MenuItem("3", "r", "Restore from a backup", action_restore_backup),
    ])


# ----- role menus ------------------------------------------------------------
def build_admin_menu():
    return Menu("Administrator Menu", [
        MenuItem("1", "u", "User management", lambda: build_user_management_menu().run()),
        MenuItem("2", "k", "Book management", lambda: build_book_menu().run()),
        MenuItem("3", "c", "Circulation management", lambda: build_circulation_menu().run()),
        MenuItem("4", "t", "System statistics and charts", lambda: build_stats_menu().run()),
        MenuItem("5", "e", "Data import / export", lambda: build_data_menu().run()),
        MenuItem("6", "p", "Backup and recovery", lambda: build_backup_menu().run()),
        MenuItem("7", "f", "Regular user functions", lambda: build_regular_menu(include_logout=False).run()),
        MenuItem("0", "o", "Logout", _logout_action),
    ])


# ----- main menu actions -----------------------------------------------------
def login_flow():
    student_id = read_input("Student ID: ", validator.validate_student_id)
    password = read_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            build_admin_menu().run()
        else:
            build_regular_menu(include_logout=True).run()
    finally:
        if auth_service.is_logged_in():
            auth_service.logout()


def register_flow():
    action_register_user()


def system_information():
    print("\n=== System information ===")
    print(f"Database mode : {db_mode_manager.mode}")
    print(f"Database file : {FILE_PATHS['db_file']}")
    init_database(verbose=True)
    totals = stats_service.get_totals()
    if totals:
        print(f"Books (titles): {totals['books']}, copies: {totals['copies']}, users: {totals['users']}")
    print(f"Log directory : {FILE_PATHS['log_dir']}")
    print(f"Backups stored: {len(backup_manager.list_backups())}")


def exit_system():
    print("Exiting the system...")
    raise ExitProgram()


def build_main_menu():
    anonymous_menu = build_anonymous_circulation_menu()
    return Menu("Library Management System - Main Menu", [
        MenuItem("1", "l", "Login", login_flow),
        MenuItem("2", "r", "Register a new account", register_flow),
        MenuItem("3", "i", "System information", system_information),
        MenuItem("4", "h", "Help", show_help),
        MenuItem("5", "c", "Borrow / return / reserve without login", anonymous_menu.run),
        MenuItem("0", "x", "Exit system", exit_system),
    ])
