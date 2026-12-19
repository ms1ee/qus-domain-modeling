"""Administrator menus: user, book, circulation, statistics and data management."""
from cli.ui import (
    BOOK_COLUMNS,
    RECORD_COLUMNS,
    USER_COLUMNS,
    MenuItem,
    admin_only,
    ask_validated,
    confirm,
    error,
    info,
    print_header,
    print_table,
    run_menu,
    success,
)
from cli.user_menu import print_records, run_user_menu, search_books_flow
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.validators import validator


def _report(ok, message):
    if ok:
        success(message)
    else:
        error(message)


def _admin_id():
    return auth_service.current_user["StudentId"]


def _yes_no(question):
    answer = input(f"{question} (y/n): ").strip().lower()
    if answer in ("y", "yes"):
        return True
    if answer in ("n", "no"):
        return False
    return None


# ----- user management -------------------------------------------------------
@admin_only
def list_users():
    print_header("ALL USERS")
    print_table(user_service.get_all_users(), USER_COLUMNS)


@admin_only
def view_user():
    print_header("VIEW USER")
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        error("User not found.")
        return None
    print(f"Student ID : {user['StudentId']}")
    print(f"Name       : {user['Name']}")
    print(f"Role       : {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
    print(f"Contact    : {user['tel'] or '-'}")
    print(f"Created    : {user['CreateTime']}")
    print(f"Updated    : {user['UpdateTime']}")


@admin_only
def add_user_flow():
    print_header("ADD USER")
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_validated("Name", validator.validate_name)
    if name is None:
        return None
    password = ask_validated("Initial password", validator.validate_password)
    if password is None:
        return None
    tel = ask_validated("Contact (phone or email)", validator.validate_tel)
    if tel is None:
        return None
    ok, message = user_service.register_user(sid, name, password, tel)
    _report(ok, message)


@admin_only
def edit_user_flow():
    print_header("EDIT USER")
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        error("User not found.")
        return None
    name = ask_validated(f"Name [current: {user['Name']}] (Enter keeps)", validator.validate_name, optional=True)
    if name is None:
        return None
    password = ask_validated("New password (Enter keeps)", validator.validate_password, optional=True)
    if password is None:
        return None
    tel = ask_validated(f"Contact [current: {user['tel'] or '-'}] (Enter keeps)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    changes = {}
    if name:
        changes["name"] = name
    if password:
        changes["password"] = password
    if tel:
        changes["tel"] = tel
    if not changes:
        info("No changes were entered.")
        return None
    ok, message = user_service.update_user(sid, **changes)
    _report(ok, message)


@admin_only
def set_role_flow():
    print_header("SET USER PRIVILEGE LEVEL")
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        error("User not found.")
        return None
    current = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
    print(f"Current level: {current}")
    make_admin = _yes_no("Grant administrator rights?")
    if make_admin is None:
        error("Please answer y or n.")
        return None
    if not make_admin and not confirm(f"Revoke administrator rights from '{sid}'."):
        info("Operation cancelled.")
        return None
    ok, message = user_service.set_user_role(sid, make_admin, acting_id=_admin_id())
    _report(ok, message)


@admin_only
def delete_user_flow():
    print_header("DELETE USER")
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    if user_service.get_user_by_id(sid) is None:
        error("User not found.")
        return None
    if not confirm(f"Delete user '{sid}' and all of their records."):
        info("Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(sid, acting_id=_admin_id())
    _report(ok, message)


@admin_only
def run_user_management():
    items = [
        MenuItem("List all users", "l", list_users),
        MenuItem("View user details", "v", view_user),
        MenuItem("Add user", "a", add_user_flow),
        MenuItem("Edit user", "e", edit_user_flow),
        MenuItem("Set user privilege level", "p", set_role_flow),
        MenuItem("Delete user", "d", delete_user_flow),
    ]
    return run_menu("USER MANAGEMENT", items, back_label="Back to administrator menu")


# ----- book management -------------------------------------------------------
@admin_only
def add_book_flow():
    print_header("ADD BOOK")
    specs = [
        ("title", "Book title", validator.validate_book_name, False),
        ("book_id", "Book ID (ISBN recommended)", validator.validate_book_id, False),
        ("author", "Author", validator.validate_author, False),
        ("category", "Category (optional)", validator.validate_category, True),
        ("publisher", "Publisher (optional)", validator.validate_publisher, True),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_date, True),
        ("stock", "Stock quantity", validator.validate_stock, False),
    ]
    values = {}
    for key, label, checker, optional in specs:
        raw = ask_validated(label, checker, optional=optional)
        if raw is None:
            info("Operation cancelled.")
            return None
        values[key] = raw
    ok, message = book_service.add_book(
        book_name=values["title"],
        book_id=values["book_id"],
        auth=values["author"],
        category=values["category"] or None,
        publisher=values["publisher"] or None,
        publish_time=values["publish_time"] or None,
        num_storage=int(values["stock"]),
    )
    _report(ok, message)


@admin_only
def update_book_flow():
    print_header("UPDATE BOOK")
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        error("Book not found.")
        return None
    fields = [
        ("book_name", "Title", validator.validate_book_name, book["BookName"]),
        ("auth", "Author", validator.validate_author, book["Auth"]),
        ("category", "Category", validator.validate_category, book["Category"]),
        ("publisher", "Publisher", validator.validate_publisher, book["Publisher"]),
        ("publish_time", "Publication date", validator.validate_date, book["PublishTime"]),
        ("num_storage", "Stock quantity", validator.validate_stock, book["NumStorage"]),
    ]
    changes = {}
    for key, label, checker, current in fields:
        shown = "-" if current in (None, "") else current
        raw = ask_validated(f"{label} [current: {shown}] (Enter keeps)", checker, optional=True)
        if raw is None:
            info("Operation cancelled.")
            return None
        if raw != "":
            changes[key] = raw
    if not changes:
        info("No changes were entered.")
        return None
    ok, message = book_service.update_book(bid, **changes)
    _report(ok, message)


@admin_only
def delete_book_flow():
    print_header("DELETE BOOK")
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        error("Book not found.")
        return None
    print(f"About to delete: '{book['BookName']}' by {book['Auth']} (ID {bid})")
    if not confirm("This removes the book and its circulation history."):
        info("Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(bid)
    _report(ok, message)


@admin_only
def book_search_admin():
    return search_books_flow()


@admin_only
def import_books_flow():
    print_header("IMPORT BOOKS")
    path = ask_validated("Path to a .json or .csv file", validator.validate_file_path)
    if path is None:
        return None
    ok, summary = data_io_service.import_books(path)
    _report(ok, summary)


@admin_only
def export_books_flow():
    print_header("EXPORT BOOKS (JSON)")
    path = data_io_service.export_books_json()
    if path:
        success(f"Books exported to {path}")
    else:
        error("Export failed. See the log for details.")


@admin_only
def run_book_management():
    items = [
        MenuItem("Add book", "a", add_book_flow),
        MenuItem("Update book", "u", update_book_flow),
        MenuItem("Delete book", "d", delete_book_flow),
        MenuItem("Search books", "s", book_search_admin),
        MenuItem("Import books (JSON or CSV)", "i", import_books_flow),
        MenuItem("Export books (JSON)", "x", export_books_flow),
    ]
    return run_menu("BOOK MANAGEMENT", items, back_label="Back to administrator menu")


# ----- circulation management ------------------------------------------------
@admin_only
def active_loans_flow():
    print_header("ACTIVE LOANS")
    print_table(borrow_service.list_active_loans(), [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue"),
    ])


@admin_only
def user_records_flow():
    print_header("USER CIRCULATION RECORDS")
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    if user_service.get_user_by_id(sid) is None:
        error("User not found.")
        return None
    print_records(borrow_service.get_user_records(sid))


@admin_only
def book_status_admin():
    print_header("BOOK CIRCULATION STATUS")
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return None
    status = borrow_service.get_book_circulation_status(bid)
    if status is None:
        error("Book not found.")
        return None
    book = status["book"]
    print(f"{book['BookName']} (ID {book['BookId']}): stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}, reserved {book['NumBookinged']}, lent {status['times_borrowed']} time(s)")
    print("\n-- Current borrowers --")
    print_table(status["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")])
    print("\n-- Reservation queue --")
    print_table(status["queue"], [("QueueNo", "Queue"), ("StudentId", "Student ID"), ("Name", "Name")])


@admin_only
def run_circulation_management():
    items = [
        MenuItem("View all active loans", "l", active_loans_flow),
        MenuItem("View a user's circulation records", "u", user_records_flow),
        MenuItem("View a book's circulation status", "b", book_status_admin),
    ]
    return run_menu("CIRCULATION MANAGEMENT", items, back_label="Back to administrator menu")


# ----- statistics ------------------------------------------------------------
@admin_only
def overview_flow():
    print_header("SYSTEM OVERVIEW")
    overview = stats_service.get_overview()
    print(f"Total book titles     : {overview['total_books']}")
    print(f"Total copies in stock : {overview['total_copies']}")
    print(f"Copies available      : {overview['available_copies']}")
    print(f"Total users           : {overview['total_users']}")
    print(f"Current loans         : {overview['active_loans']}")
    print(f"Current reservations  : {overview['active_reservations']}")


@admin_only
def low_stock_flow():
    print_header("INSUFFICIENT STOCK (fewer than 3 copies)")
    print_table(stats_service.get_low_stock_books(), [
        ("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock"),
    ])


@admin_only
def frequency_flow():
    print_header("CIRCULATION FREQUENCY")
    print_table(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID"), ("BookName", "Title"), ("TimesBorrowed", "Times borrowed"),
    ])


@admin_only
def charts_flow():
    print_header("GENERATE CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        error("No charts were generated (no data or matplotlib unavailable).")
        return None
    for path in paths:
        success(f"Chart saved: {path}")


@admin_only
def run_statistics():
    items = [
        MenuItem("System overview", "o", overview_flow),
        MenuItem("Books with insufficient stock", "w", low_stock_flow),
        MenuItem("Circulation frequency ranking", "f", frequency_flow),
        MenuItem("Generate statistical charts (PNG)", "c", charts_flow),
    ]
    return run_menu("SYSTEM STATISTICS", items, back_label="Back to administrator menu")


# ----- data management -------------------------------------------------------
@admin_only
def backup_now():
    print_header("BACKUP DATABASE")
    path = backup_manager.backup_database()
    if path:
        success(f"Backup created: {path}")
    else:
        error("Backup failed. See the log for details.")


@admin_only
def list_backups_flow():
    print_header("AVAILABLE BACKUPS")
    backups = backup_manager.list_backups()
    if not backups:
        info("No backups found.")
        return None
    for path in backups:
        print(f"  {path}")


@admin_only
def restore_flow():
    print_header("RESTORE DATABASE")
    path = ask_validated("Path to a library_backup_*.db file", validator.validate_file_path)
    if path is None:
        return None
    if not confirm("Current data will be replaced by the backup."):
        info("Restore cancelled.")
        return None
    if backup_manager.restore_database(path):
        success("Database restored successfully.")
    else:
        error("Restore failed. The database was not changed.")


@admin_only
def export_users_flow():
    print_header("EXPORT USERS (CSV)")
    path = data_io_service.export_users_csv()
    if path:
        success(f"Users exported to {path}")
    else:
        error("Export failed. See the log for details.")


@admin_only
def import_file_flow():
    print_header("IMPORT DATA FILE")
    print("  [1] Books\n  [2] Users")
    kind = input("Import which data? ").strip()
    if kind not in ("1", "2"):
        error("Invalid choice.")
        return None
    path = ask_validated("Path to a .json or .csv file", validator.validate_file_path)
    if path is None:
        return None
    if kind == "1":
        ok, summary = data_io_service.import_books(path)
    else:
        ok, summary = data_io_service.import_users(path)
    _report(ok, summary)


@admin_only
def clean_charts_flow():
    print_header("CLEAN OLD CHARTS")
    removed = chart_generator.clean_old_charts(keep_days=7)
    success(f"Removed {removed} chart file(s) older than 7 days from {FILE_PATHS['charts_dir']}.")


@admin_only
def run_data_management():
    items = [
        MenuItem("Backup database now", "b", backup_now),
        MenuItem("List backups", "l", list_backups_flow),
        MenuItem("Restore database from backup", "r", restore_flow),
        MenuItem("Export users (CSV)", "u", export_users_flow),
        MenuItem("Export books (JSON)", "x", export_books_flow),
        MenuItem("Import data file (JSON or CSV)", "i", import_file_flow),
        MenuItem("Clean old chart files", "c", clean_charts_flow),
    ]
    return run_menu("DATA MANAGEMENT", items, back_label="Back to administrator menu")


# ----- top-level administrator menu -------------------------------------------
@admin_only
def run_admin_menu():
    items = [
        MenuItem("User management", "u", run_user_management),
        MenuItem("Book management", "b", run_book_management),
        MenuItem("Circulation management", "c", run_circulation_management),
        MenuItem("System statistics", "s", run_statistics),
        MenuItem("Data management (backup, import, export)", "d", run_data_management),
        MenuItem("Regular user functions", "r", run_user_menu),
    ]
    session = auth_service.current_user
    title = f"ADMINISTRATOR MENU - {session['Name']} ({session['StudentId']})"
    return run_menu(title, items, back_label="Logout")
