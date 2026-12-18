"""Multi-level command-line menus for regular users and administrators."""
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.file_service import file_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.validators import validator
from ui.console import (
    ExitApplication,
    ask_password,
    ask_text,
    confirm,
    print_header,
    print_table,
    read_input,
    run_menu,
    show_help,
)

BOOK_LIST_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                     "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_LIST_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _allow_dash(check):
    """Wrap a validator so that '-' (clear field) is accepted."""
    def wrapper(value):
        if value == "-":
            return True, ""
        return check(value)
    return wrapper


def _clear_or_keep(raw):
    """Map an edit prompt answer to an update value: '' keeps, '-' clears."""
    if raw == "":
        return None
    if raw == "-":
        return ""
    return raw


def _current_sid():
    return auth_service.current_user["StudentId"]


def _ask_sid():
    return ask_text("Student ID", validator.validate_student_id)


def _ask_book_id():
    return ask_text("Book ID", validator.validate_book_id)


# ---------------------------------------------------------------- main menu

def main_menu():
    items = [
        ("l", "User login", login_action),
        ("r", "User registration", register_action),
        ("s", "System information", system_information),
        ("f", "Help information", help_menu),
        ("x", "Exit system", exit_system),
    ]
    run_menu(f"{APP_NAME} - MAIN MENU", items, allow_back=False, help_topic="general")


def login_action():
    print_header("USER LOGIN")
    student_id = ask_text("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu("Logout")
    finally:
        auth_service.logout()
        print("You have been logged out.")


def register_action():
    print_header("USER REGISTRATION")
    student_id = ask_text("Student ID", validator.validate_student_id)
    name = ask_text("Name", validator.validate_name)
    while True:
        password = ask_password("Password")
        ok, message = validator.validate_password(password)
        if not ok:
            print(message)
            continue
        confirm_password = ask_password("Confirm password")
        if password != confirm_password:
            print("Passwords do not match. Please try again.")
            continue
        break
    tel = ask_text("Contact (phone or e-mail)", _allow_dash(validator.validate_tel), optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print(message)


def system_information():
    print_header("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print(f"Application      : {APP_NAME}")
    print(f"Database mode    : {db_mode_manager.mode or 'not selected'}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection       : {'OK' if connected else 'FAILED'}")
    if connected:
        try:
            print(f"Total books      : {book_service.count_books()}")
            print(f"Total users      : {user_service.count_users()}")
        except Exception:
            print("Statistics      : unavailable")
    print(f"Log file         : {FILE_PATHS['log_file']}")
    print(f"Charts directory : {FILE_PATHS['charts_dir']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Loan period      : {LOAN_PERIOD_DAYS} days")
    print(f"Borrow limit     : {MAX_BORROW_LIMIT} books per user")
    read_input("\nPress Enter to return to the menu...")


def help_menu():
    items = [
        ("i", "Input format instructions", lambda: show_help("input")),
        ("f", "Function descriptions", lambda: show_help("functions")),
        ("k", "Shortcut key prompts", lambda: show_help("shortcuts")),
    ]
    run_menu("HELP", items, back_label="Back to main menu", help_topic="general")


def exit_system():
    if confirm("Exit the system?"):
        raise ExitApplication()


# ---------------------------------------------------------------- user menus

def user_menu(back_label="Back to previous menu"):
    user = auth_service.current_user or {}
    items = [
        ("o", "Borrow a book", lambda: _borrow_flow(_current_sid())),
        ("n", "Return a book", lambda: _return_flow(_current_sid())),
        ("v", "Reserve a book (join queue when out of stock)", lambda: _reserve_flow(_current_sid())),
        ("c", "Cancel a reservation", lambda: _cancel_flow(_current_sid())),
        ("m", "My circulation records", lambda: _records_flow(_current_sid())),
        ("q", "Query books", search_books_menu),
        ("d", "Book status and circulation", book_status_action),
    ]
    run_menu(f"USER MENU - {user.get('Name', 'Guest')}", items, back_label=back_label, help_topic="functions")


def admin_menu():
    user = auth_service.current_user or {}
    items = [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics", stats_menu),
        ("e", "Data import/export and backup", data_menu),
        ("r", "Regular user functions", lambda: user_menu("Back to admin menu")),
    ]
    run_menu(f"ADMIN MENU - {user.get('Name', '')}", items, back_label="Logout", help_topic="shortcuts")


def _borrow_flow(student_id):
    book_id = _ask_book_id()
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print(message)


def _return_flow(student_id):
    book_id = _ask_book_id()
    ok, message = borrow_service.return_book(student_id, book_id)
    print(message)


def _reserve_flow(student_id):
    book_id = _ask_book_id()
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print(message)


def _cancel_flow(student_id):
    book_id = _ask_book_id()
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    print(message)


def _records_flow(student_id):
    records = borrow_service.get_user_records(student_id)
    print_header(f"CIRCULATION RECORDS - {student_id}")
    print("Currently borrowed:")
    print_table(records["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\nReservations:")
    print_table(records["reserved"], ["BookId", "BookName", "QueueNumber"])
    print("\nPast records (returned):")
    print_table(records["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])


def book_status_action():
    print_header("BOOK STATUS")
    book_id = _ask_book_id()
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print(f"Book ID          : {book['BookId']}")
    print(f"Title            : {book['BookName']}")
    print(f"Author           : {book['Auth']}")
    print(f"Category         : {book['Category'] or '-'}")
    print(f"Publisher        : {book['Publisher'] or '-'}")
    print(f"Publication date : {book['PublishTime'] or '-'}")
    print(f"Total stock      : {book['NumStorage']}")
    print(f"Available        : {book['NumCanBorrow']}")
    print(f"Reservations     : {book['NumBookinged']}")
    print("\nActive loans:")
    print_table(status["active_loans"], ["StudentId", "Name", "BorrowTime", "DueDate", "Overdue"])
    print("\nReservation queue:")
    print_table(status["reservations"], ["QueueNumber", "StudentId", "Name"])


def _search_action(label, search_func):
    def action():
        keyword = ask_text(label, validator.validate_search_keyword)
        rows = search_func(keyword)
        print(f"\n{len(rows)} book(s) found.")
        print_table(rows, BOOK_LIST_COLUMNS)
    return action


def search_books_menu():
    items = [
        ("t", "Fuzzy search by title", _search_action("Title keyword", book_service.search_by_title)),
        ("a", "Exact search by author", _search_action("Author name", book_service.search_by_author)),
        ("c", "Filter by category", _search_action("Category", book_service.search_by_category)),
        ("i", "Exact search by book ID", _search_action("Book ID", book_service.search_by_book_id)),
        ("p", "Search by publisher", _search_action("Publisher", book_service.search_by_publisher)),
        ("l", "List all books", list_books_action),
    ]
    run_menu("BOOK SEARCH", items, help_topic="functions")


# ---------------------------------------------------------------- admin: books

def book_management_menu():
    items = [
        ("a", "Add a book", add_book_action),
        ("e", "Edit book information", edit_book_action),
        ("x", "Delete a book", delete_book_action),
        ("s", "Search books", search_books_menu),
        ("l", "List all books", list_books_action),
        ("d", "Book status and circulation", book_status_action),
    ]
    run_menu("BOOK MANAGEMENT", items, help_topic="input")


def add_book_action():
    print_header("ADD BOOK")
    title = ask_text("Book title", validator.validate_book_title)
    book_id = ask_text("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask_text("Author", validator.validate_author)
    category = ask_text("Category", _allow_dash(validator.validate_category), optional=True)
    publisher = ask_text("Publisher", _allow_dash(validator.validate_publisher), optional=True)
    publish_time = ask_text("Publication date (YYYY-MM-DD)", validator.validate_optional_date, optional=True)
    stock = ask_text("Stock quantity", validator.validate_stock)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    print(message)


def edit_book_action():
    print_header("EDIT BOOK")
    book_id = _ask_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print("Press Enter to keep the current value, or type '-' to clear an optional field.")
    title = ask_text(f"Title [{book['BookName']}]", validator.validate_book_title, optional=True)
    author = ask_text(f"Author [{book['Auth']}]", validator.validate_author, optional=True)
    category = ask_text(f"Category [{book['Category'] or '-'}]",
                        _allow_dash(validator.validate_category), optional=True)
    publisher = ask_text(f"Publisher [{book['Publisher'] or '-'}]",
                         _allow_dash(validator.validate_publisher), optional=True)
    publish_time = ask_text(f"Publication date [{book['PublishTime'] or '-'}]",
                            _allow_dash(validator.validate_optional_date), optional=True)
    stock_text = ask_text(f"Stock quantity [{book['NumStorage']}]", validator.validate_stock, optional=True)
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=_clear_or_keep(category),
        publisher=_clear_or_keep(publisher),
        publish_time=_clear_or_keep(publish_time),
        num_storage=int(stock_text) if stock_text else None,
    )
    print(message)


def delete_book_action():
    print_header("DELETE BOOK")
    book_id = _ask_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    if not confirm(f"Delete book '{book['BookName']}' ({book['BookId']})? This cannot be undone."):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    print(message)


def list_books_action():
    rows = book_service.get_all_books()
    print(f"{len(rows)} book(s) in the catalogue.")
    print_table(rows, BOOK_LIST_COLUMNS)


# ---------------------------------------------------------------- admin: users

def user_management_menu():
    items = [
        ("l", "List all users", list_users_action),
        ("v", "View user details", view_user_action),
        ("a", "Add a user (registration)", register_action),
        ("e", "Edit user information", edit_user_action),
        ("p", "Change user privilege level", change_privilege_action),
        ("x", "Delete a user account", delete_user_action),
    ]
    run_menu("USER MANAGEMENT", items, help_topic="input")


def list_users_action():
    rows = user_service.get_all_users()
    print(f"{len(rows)} user(s) registered.")
    print_table(rows, USER_LIST_COLUMNS)


def view_user_action():
    student_id = _ask_sid()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print(f"Student ID : {user['StudentId']}")
    print(f"Name       : {user['Name']}")
    print(f"Role       : {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
    print(f"Contact    : {user['tel'] or '-'}")
    print(f"Created    : {user['CreateTime']}")
    print(f"Updated    : {user['UpdateTime']}")


def edit_user_action():
    print_header("EDIT USER")
    student_id = _ask_sid()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print("Press Enter to keep the current value.")
    name = ask_text(f"Name [{user['Name']}]", validator.validate_name, optional=True)
    change_password = ask_text("Change password? (y/N)", optional=True)
    password = None
    if change_password.lower() in ("y", "yes"):
        password = ask_password("New password")
        ok, message = validator.validate_password(password)
        if not ok:
            print(message)
            return
    tel = ask_text(f"Contact [{user['tel'] or '-'}]", _allow_dash(validator.validate_tel), optional=True)
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=password,
        tel=_clear_or_keep(tel),
    )
    print(message)


def change_privilege_action():
    print_header("CHANGE PRIVILEGE LEVEL")
    student_id = _ask_sid()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"
    print(f"Current level: {current}")
    print("  1. Regular user")
    print("  2. Administrator")
    choice = ask_text("Select new level (1 or 2)")
    if choice not in ("1", "2"):
        print("Invalid choice.")
        return
    if not confirm(f"Change privilege of {student_id} to {'Administrator' if choice == '2' else 'Regular user'}?"):
        print("Change cancelled.")
        return
    ok, message = user_service.set_privilege(student_id, choice == "2")
    print(message)


def delete_user_action():
    print_header("DELETE USER")
    student_id = _ask_sid()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    if not confirm(f"Delete user {user['StudentId']} ({user['Name']})? This cannot be undone."):
        print("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print(message)


# ---------------------------------------------------------------- admin: circulation

def circulation_menu():
    items = [
        ("l", "List active loans", list_loans_action),
        ("r", "Show reservation queues", list_reservations_action),
        ("o", "Borrow a book for a user", lambda: _borrow_flow(_ask_sid())),
        ("n", "Return a book for a user", lambda: _return_flow(_ask_sid())),
        ("v", "Reserve a book for a user", lambda: _reserve_flow(_ask_sid())),
        ("c", "Cancel a user's reservation", lambda: _cancel_flow(_ask_sid())),
        ("u", "View a user's circulation records", lambda: _records_flow(_ask_sid())),
    ]
    run_menu("CIRCULATION MANAGEMENT", items, help_topic="functions")


def list_loans_action():
    rows = borrow_service.list_active_loans()
    overdue = sum(1 for row in rows if row["Overdue"] == "Yes")
    print(f"{len(rows)} active loan(s), {overdue} overdue.")
    print_table(rows, ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])


def list_reservations_action():
    rows = borrow_service.list_reservations()
    print(f"{len(rows)} pending reservation(s).")
    print_table(rows, ["BookId", "BookName", "QueueNumber", "StudentId"])


# ---------------------------------------------------------------- admin: statistics

def stats_menu():
    items = [
        ("s", "System summary", summary_action),
        ("l", "Books with insufficient stock", low_stock_action),
        ("f", "Circulation frequency ranking", frequency_action),
        ("c", "Generate statistical charts (PNG)", charts_action),
    ]
    run_menu("SYSTEM STATISTICS", items, help_topic="functions")


def summary_action():
    summary = stats_service.system_summary()
    print_header("SYSTEM SUMMARY")
    print(f"Total books          : {summary['total_books']}")
    print(f"Total users          : {summary['total_users']}")
    print(f"Current loans        : {summary['active_loans']}")
    print(f"Current reservations : {summary['active_reservations']}")


def low_stock_action():
    rows = stats_service.low_stock_books()
    print(f"Books with stock quantity below {LOW_STOCK_THRESHOLD}:")
    print_table(rows, ["BookName", "BookId", "NumStorage"])


def frequency_action():
    rows = stats_service.circulation_frequency()
    print("Circulation frequency (highest first):")
    print_table(rows, ["BookId", "BookName", "Circulations"])


def charts_action():
    removed = chart_generator.cleanup_old_charts()
    if removed:
        print(f"Removed {removed} outdated chart file(s).")
    paths = stats_service.generate_charts()
    if not paths:
        print("No chart data is available, or chart generation failed.")
        return
    for path in paths:
        print(f"Chart saved: {path}")


# ---------------------------------------------------------------- admin: data

def data_menu():
    items = [
        ("e", "Export user data (CSV)", export_users_action),
        ("o", "Export book data (JSON)", export_books_action),
        ("i", "Import book data (JSON/CSV)", import_books_action),
        ("u", "Import user data (JSON/CSV)", import_users_action),
        ("k", "Back up database now", backup_action),
        ("r", "Restore database from backup", restore_action),
    ]
    run_menu("DATA IMPORT / EXPORT / BACKUP", items, help_topic="input")


def export_users_action():
    path = file_service.export_users_csv()
    print(f"Users exported to: {path}" if path else "Export failed. Check the log for details.")


def export_books_action():
    path = file_service.export_books_json()
    print(f"Books exported to: {path}" if path else "Export failed. Check the log for details.")


def import_books_action():
    path = ask_text("Path to a .json or .csv file", validator.validate_file_path)
    ok, message = file_service.import_books(path)
    print(message)


def import_users_action():
    path = ask_text("Path to a .json or .csv file", validator.validate_file_path)
    ok, message = file_service.import_users(path)
    print(message)


def backup_action():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed. Check the log for details.")


def restore_action():
    backups = backup_service.list_backups()
    shown = backups[:10]
    if shown:
        print("Available backups (newest first):")
        for index, path in enumerate(shown, 1):
            print(f"  {index}. {path}")
    else:
        print(f"No backups found in {FILE_PATHS['backup_dir']}.")
    answer = ask_text("Backup file path, or the number from the list", validator.validate_file_path)
    path = answer
    if answer.isdigit() and shown and 1 <= int(answer) <= len(shown):
        path = shown[int(answer) - 1]
    if not confirm("Restoring overwrites the current database (a safety backup is made first)."):
        print("Restore cancelled.")
        return
    if backup_service.restore_database(path):
        print("Database restored successfully.")
    else:
        print("Restore failed. Check the backup file and try again.")
