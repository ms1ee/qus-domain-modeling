"""Multi-level command menus: main menu, user menu, administrator menu and their sub-menus."""

import functools

from cli.console import (
    EXIT,
    LOGOUT,
    Menu,
    MenuItem,
    ask,
    ask_secret,
    ask_validated,
    confirm,
    print_table,
    report,
)
from cli.help_text import show_help
from config.database_mode import db_mode_manager
from config.settings import CHART_RETENTION_DAYS, FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import validator


# ----- shared helpers ---------------------------------------------------------
def _admin_required(func):
    """Permission check executed before every administrator operation."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Access denied: administrator privileges are required.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _sub(menu: Menu):
    """Run a sub-menu; propagate logout/exit signals, otherwise return to the parent."""
    result = menu.run()
    return result if result in (LOGOUT, EXIT) else None


def _current_student_id() -> str:
    return auth_service.current_user.student_id


def _qty(value):
    return validator.validate_non_negative_int(value, "Quantity")


def _print_books(books):
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
               "Stock", "Available", "Reserved"]
    rows = [[b.book_id, b.book_name, b.auth, b.category, b.publisher, b.publish_time,
             b.num_storage, b.num_can_borrow, b.num_booked] for b in books]
    print_table(headers, rows)
    print(f"  Total: {len(books)} book(s)")


def _print_loans(loans):
    headers = ["Student ID", "Book ID", "Title", "Borrowed", "Due", "Status"]
    rows = [[l["student_id"], l["book_id"], l["title"], l["borrow_time"], l["due_date"],
             "OVERDUE" if l["overdue"] else "On time"] for l in loans]
    print_table(headers, rows)


# ----- main menu actions ------------------------------------------------------
def _login_action():
    sid = ask("Student ID: ")
    password = ask_secret("Password: ")
    ok, message = auth_service.login(sid, password)
    report(ok, message)
    if not ok:
        return None
    user = auth_service.current_user
    menu = build_admin_menu() if user.is_administrator else build_user_menu()
    result = menu.run()
    auth_service.logout()
    print("You have been logged out.")
    return EXIT if result == EXIT else None


def _register_action():
    print("=== New user registration ===")
    sid = ask_validated("Student ID (4-20 letters/digits, 0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_validated("Name (1-20 characters): ", validator.validate_name)
    if name is None:
        return None
    password = ask_validated("Password (6-20 characters, hidden): ", validator.validate_password, secret=True)
    if password is None:
        return None
    tel = ask_validated("Contact phone/email (optional, Enter to skip): ",
                        validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(sid, name, password, tel or None)
    report(ok, message)
    return None


def _system_info_action():
    print("=== System information ===")
    print(f"  Database mode : {db_mode_manager.current_mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Auto backup   : {'running' if backup_service.is_auto_backup_running() else 'stopped'}")
    summary = stats_service.get_summary()
    print(f"  Books         : {summary['total_books']}")
    print(f"  Users         : {summary['total_users']}")
    print("  Table structure:")
    for table, columns in db_manager.describe_tables().items():
        names = ", ".join(column["name"] for column in columns)
        print(f"    {table}: {names}")
    return None


def build_main_menu() -> Menu:
    return Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("l", "User login", _login_action),
            MenuItem("r", "User registration", _register_action),
            MenuItem("i", "System information", _system_info_action),
            MenuItem("h", "Help information", show_help),
            MenuItem("q", "Exit system", lambda: EXIT),
        ],
        back_label="Exit system",
        help_func=show_help,
    )


# ----- regular user functions -------------------------------------------------
def _borrow_action():
    bid = ask_validated("Book ID to borrow (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return None
    ok, message = borrow_service.borrow_book(_current_student_id(), bid)
    report(ok, message)
    return None


def _return_action():
    bid = ask_validated("Book ID to return (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return None
    ok, message = borrow_service.return_book(_current_student_id(), bid)
    report(ok, message)
    return None


def _reserve_action():
    bid = ask_validated("Book ID to reserve (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return None
    ok, message = borrow_service.reserve_book(_current_student_id(), bid)
    report(ok, message)
    return None


def _cancel_reservation_action():
    bid = ask_validated("Book ID of the reservation to cancel (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return None
    ok, message = borrow_service.cancel_reservation(_current_student_id(), bid)
    report(ok, message)
    return None


def _my_records_action():
    records = borrow_service.get_user_records(_current_student_id())
    print("--- Currently borrowed ---")
    print_table(["Book ID", "Title", "Borrowed", "Due", "Status"],
                [[r["book_id"], r["title"], r["borrow_time"], r["due_date"],
                  "OVERDUE" if r["overdue"] else "On time"] for r in records["borrowed"]])
    print("--- Reservations ---")
    print_table(["Book ID", "Title", "Queue number"],
                [[r["book_id"], r["title"], r["queue_position"]] for r in records["reserved"]])
    print("--- Returned history ---")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["book_id"], r["title"], r["borrow_time"], r["return_time"]] for r in records["returned"]])
    return None


def _search_action():
    print("  Search type: [1] Title (fuzzy)  [2] Author (exact)  [3] Category (filter)"
          "  [4] Book ID (exact)  [5] Publisher (exact)")
    choice = ask("Select search type (0 to cancel): ")
    if choice in ("", "0"):
        return None
    results = []
    if choice == "1":
        keyword = ask_validated("Title keyword: ", lambda v: validator.validate_text(v, "Keyword", 30))
        if keyword is None:
            return None
        results = book_service.search_by_title(keyword)
    elif choice == "2":
        author = ask_validated("Author name: ", lambda v: validator.validate_text(v, "Author", 20))
        if author is None:
            return None
        results = book_service.search_by_author(author)
    elif choice == "3":
        category = ask_validated("Category: ", lambda v: validator.validate_text(v, "Category", 10))
        if category is None:
            return None
        results = book_service.search_by_category(category)
    elif choice == "4":
        bid = ask_validated("Book ID: ", validator.validate_book_id)
        if bid is None:
            return None
        book = book_service.get_book_by_id(bid)
        results = [book] if book else []
    elif choice == "5":
        publisher = ask_validated("Publisher: ", lambda v: validator.validate_text(v, "Publisher", 30))
        if publisher is None:
            return None
        results = book_service.search_by_publisher(publisher)
    else:
        print("Invalid search type.")
        return None
    _print_books(results)
    return None


def _book_status_action():
    bid = ask_validated("Book ID (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        report(False, "Book not found.")
        return None
    print(f"  Title      : {book.book_name}")
    print(f"  Book ID    : {book.book_id}")
    print(f"  Author     : {book.auth}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage}")
    print(f"  Available  : {book.num_can_borrow}")
    print(f"  Reserved   : {book.num_booked}")
    status = "Available for loan" if book.num_can_borrow > 0 else "Out of stock - reservations accepted"
    print(f"  Status     : {status}")
    if auth_service.is_admin():
        records = borrow_service.get_all_circulation_records(bid)
        print("  Circulation records:")
        print_table(["Student ID", "Borrowed", "Returned", "Status", "Queue"],
                    [[r["student_id"], r["borrow_time"], r["return_time"], r["status"],
                      r["queue_position"] or "-"] for r in records])
    return None


def _change_password_action():
    user = auth_service.current_user
    password = ask_validated("New password (6-20 characters, 0 to cancel): ",
                             validator.validate_password, secret=True)
    if password is None:
        return None
    from utils.validators import validator as _v  # noqa: F401  (kept for clarity)
    again = ask_secret("Confirm new password: ")
    if again != password:
        report(False, "The passwords do not match.")
        return None
    ok, message = user_service.update_user(user.student_id, password=password)
    report(ok, message)
    if ok:
        auth_service.current_user = user_service.get_user_by_id(user.student_id)
    return None


def build_query_menu() -> Menu:
    return Menu(
        "QUERY MENU",
        [
            MenuItem("m", "My circulation records", _my_records_action),
            MenuItem("s", "Search books", _search_action),
            MenuItem("d", "Book status / details", _book_status_action),
        ],
        back_label="Back",
        help_func=show_help,
    )


def build_user_menu(back_label="Logout") -> Menu:
    return Menu(
        "USER MENU",
        [
            MenuItem("b", "Borrow book", _borrow_action),
            MenuItem("t", "Return book", _return_action),
            MenuItem("v", "Reserve book (queue)", _reserve_action),
            MenuItem("x", "Cancel reservation", _cancel_reservation_action),
            MenuItem("q", "Query (records/search/status)", lambda: _sub(build_query_menu())),
            MenuItem("p", "Change my password", _change_password_action),
        ],
        back_label=back_label,
        help_func=show_help,
    )


# ----- administrator: user management -----------------------------------------
@_admin_required
def _list_users_action():
    rows = [[u.student_id, u.name, "Administrator" if u.is_administrator else "Regular user",
             u.tel, u.create_time] for u in user_service.get_all_users()]
    print_table(["Student ID", "Name", "Role", "Contact", "Created"], rows)
    return None


@_admin_required
def _view_user_action():
    sid = ask_validated("Student ID (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        report(False, "User not found.")
        return None
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_administrator else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time}")
    print(f"  Updated    : {user.update_time}")
    return None


@_admin_required
def _add_user_action():
    sid = ask_validated("New student ID (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_validated("Name: ", validator.validate_name)
    if name is None:
        return None
    password = ask_validated("Initial password (6-20 characters, hidden): ",
                             validator.validate_password, secret=True)
    if password is None:
        return None
    tel = ask_validated("Contact (optional): ", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    role = ask_validated("Role (0 = regular user, 1 = administrator) [0]: ",
                         validator.validate_admin_flag, allow_empty=True)
    if role is None:
        return None
    is_admin = int(role) if role else 0
    ok, message = user_service.create_user(sid, name, password, tel or None, is_admin)
    report(ok, message)
    if ok:
        log_operation("ADMIN_USER_CREATE", _current_student_id(), f"created user {sid}")
    return None


@_admin_required
def _update_user_action():
    sid = ask_validated("Student ID to update (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return None
    if user_service.get_user_by_id(sid) is None:
        report(False, "User not found.")
        return None
    name = ask_validated("New name (Enter to keep): ", validator.validate_name, allow_empty=True)
    if name is None:
        return None
    password = ask_validated("New password (Enter to keep, hidden): ",
                             validator.validate_password, allow_empty=True, secret=True)
    if password is None:
        return None
    tel = ask_validated("New contact (Enter to keep): ", validator.validate_tel, allow_empty=True)
    if tel is None:
        return None
    ok, message = user_service.update_user(
        sid,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    report(ok, message)
    return None


@_admin_required
def _change_role_action():
    sid = ask_validated("Student ID whose role changes (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return None
    if sid == _current_student_id():
        report(False, "You cannot change your own role.")
        return None
    role = ask_validated("New role (0 = regular user, 1 = administrator): ", validator.validate_admin_flag)
    if role is None:
        return None
    if not confirm(f"Change the role of user {sid} to {'administrator' if role == '1' else 'regular user'}?"):
        print("Operation cancelled.")
        return None
    ok, message = user_service.set_admin_flag(sid, int(role))
    report(ok, message)
    return None


@_admin_required
def _delete_user_action():
    sid = ask_validated("Student ID to delete (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return None
    if sid == _current_student_id():
        report(False, "You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        report(False, "User not found.")
        return None
    if not confirm(f"Delete user {sid} ({user.name})? This cannot be undone."):
        print("Operation cancelled.")
        return None
    ok, message = user_service.delete_user(sid)
    report(ok, message)
    return None


def build_user_mgmt_menu() -> Menu:
    return Menu(
        "USER MANAGEMENT",
        [
            MenuItem("l", "List all users", _list_users_action),
            MenuItem("v", "View user details", _view_user_action),
            MenuItem("a", "Add user", _add_user_action),
            MenuItem("u", "Update user", _update_user_action),
            MenuItem("r", "Change user role (permission)", _change_role_action),
            MenuItem("d", "Delete user", _delete_user_action),
        ],
        back_label="Back",
        help_func=show_help,
    )


# ----- administrator: book management -----------------------------------------
@_admin_required
def _add_book_action():
    title = ask_validated("Book title (1-30 characters, 0 to cancel): ", validator.validate_book_name)
    if title is None:
        return None
    bid = ask_validated("Book ID (ISBN recommended, 1-30 characters): ", validator.validate_book_id)
    if bid is None:
        return None
    existing = book_service.get_book_by_id(bid)
    if existing is not None:
        print(f"  Book ID '{bid}' already exists: '{existing.book_name}' with {existing.num_storage} copies.")
        if not confirm("Merge the new copies into the existing record instead?"):
            print("Operation cancelled.")
            return None
        extra = ask_validated("Number of copies to add: ", _qty)
        if extra is None:
            return None
        ok, message = book_service.update_book(bid, num_storage=existing.num_storage + int(extra))
        report(ok, message)
        return None
    author = ask_validated("Author (1-20 characters): ", validator.validate_author)
    if author is None:
        return None
    category = ask_validated("Category (optional, up to 10 characters): ",
                             validator.validate_category, allow_empty=True)
    if category is None:
        return None
    publisher = ask_validated("Publisher (optional): ", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return None
    publish_time = ask_validated("Publication date YYYY-MM-DD (optional): ",
                                 validator.validate_optional_date, allow_empty=True)
    if publish_time is None:
        return None
    stock = ask_validated("Stock quantity (0 or more): ", _qty)
    if stock is None:
        return None
    ok, message = book_service.add_book(
        title, bid, author, category or None, publisher or None, publish_time or None, int(stock))
    report(ok, message)
    return None


@_admin_required
def _update_book_action():
    bid = ask_validated("Book ID to update (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        report(False, "Book not found.")
        return None
    _print_books([book])
    print("  Press Enter to keep the current value.")
    fields = {}
    title = ask_validated("New title: ", validator.validate_book_name, allow_empty=True)
    if title is None:
        return None
    if title:
        fields["book_name"] = title
    author = ask_validated("New author: ", validator.validate_author, allow_empty=True)
    if author is None:
        return None
    if author:
        fields["auth"] = author
    category = ask_validated("New category: ", validator.validate_category, allow_empty=True)
    if category is None:
        return None
    if category:
        fields["category"] = category
    publisher = ask_validated("New publisher: ", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return None
    if publisher:
        fields["publisher"] = publisher
    publish_time = ask_validated("New publication date (YYYY-MM-DD): ",
                                 validator.validate_optional_date, allow_empty=True)
    if publish_time is None:
        return None
    if publish_time:
        fields["publish_time"] = publish_time
    stock = ask_validated("New stock quantity: ", _qty, allow_empty=True)
    if stock is None:
        return None
    if stock != "":
        fields["num_storage"] = int(stock)
    if not fields:
        print("No changes were entered.")
        return None
    ok, message = book_service.update_book(bid, **fields)
    report(ok, message)
    return None


@_admin_required
def _delete_book_action():
    bid = ask_validated("Book ID to delete (0 to cancel): ", validator.validate_book_id)
    if bid is None:
        return None
    book = book_service.get_book_by_id(bid)
    if book is None:
        report(False, "Book not found.")
        return None
    if not confirm(f"Delete book '{book.book_name}' (ID {bid})? Books on loan or reserved cannot be deleted."):
        print("Operation cancelled.")
        return None
    ok, message = book_service.delete_book(bid)
    report(ok, message)
    return None


@_admin_required
def _list_books_action():
    _print_books(book_service.get_all_books())
    return None


def build_book_mgmt_menu() -> Menu:
    return Menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("a", "Add book", _add_book_action),
            MenuItem("u", "Update book", _update_book_action),
            MenuItem("d", "Delete book", _delete_book_action),
            MenuItem("s", "Search books", _search_action),
            MenuItem("l", "List all books", _list_books_action),
        ],
        back_label="Back",
        help_func=show_help,
    )


# ----- administrator: circulation management ----------------------------------
@_admin_required
def _active_loans_action():
    _print_loans(borrow_service.get_all_active_loans())
    return None


@_admin_required
def _overdue_action():
    loans = [loan for loan in borrow_service.get_all_active_loans() if loan["overdue"]]
    _print_loans(loans)
    return None


@_admin_required
def _reservations_action():
    print_table(["Student ID", "Book ID", "Title", "Queue number"],
                [[r["student_id"], r["book_id"], r["title"], r["queue_position"]]
                 for r in borrow_service.get_all_reservations()])
    return None


@_admin_required
def _all_records_action():
    print_table(["Student ID", "Book ID", "Title", "Borrowed", "Returned", "Status", "Queue"],
                [[r["student_id"], r["book_id"], r["title"], r["borrow_time"], r["return_time"],
                  r["status"], r["queue_position"] or "-"]
                 for r in borrow_service.get_all_circulation_records()])
    return None


def build_circulation_menu() -> Menu:
    return Menu(
        "CIRCULATION MANAGEMENT",
        [
            MenuItem("a", "Active loans", _active_loans_action),
            MenuItem("o", "Overdue loans", _overdue_action),
            MenuItem("r", "Reservation queues", _reservations_action),
            MenuItem("c", "All circulation records", _all_records_action),
        ],
        back_label="Back",
        help_func=show_help,
    )


# ----- administrator: statistics ----------------------------------------------
@_admin_required
def _summary_action():
    summary = stats_service.get_summary()
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Total stock copies   : {summary['total_copies']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['reservations']}")
    print("  Books with insufficient stock (fewer than 3 copies):")
    print_table(["Book ID", "Title", "Stock"],
                [[r["BookId"], r["BookName"], r["NumStorage"]] for r in summary["low_stock"]])
    print("  Circulation frequency (most circulated first):")
    print_table(["Book ID", "Title", "Circulations"],
                [[r["BookId"], r["BookName"], r["Times"]] for r in stats_service.get_circulation_frequency()])
    return None


@_admin_required
def _charts_action():
    paths = stats_service.generate_charts()
    if not paths:
        report(False, "No charts were generated (no data or a file write error).")
        return None
    for path in paths:
        print(f"  Chart saved: {path}")
    report(True, f"{len(paths)} chart(s) generated.")
    return None


@_admin_required
def _cleanup_charts_action():
    removed = chart_generator.cleanup_old_charts(CHART_RETENTION_DAYS)
    report(True, f"Removed {removed} chart file(s) older than {CHART_RETENTION_DAYS} days.")
    return None


def build_stats_menu() -> Menu:
    return Menu(
        "SYSTEM STATISTICS",
        [
            MenuItem("s", "Summary statistics", _summary_action),
            MenuItem("c", "Generate charts (PNG)", _charts_action),
            MenuItem("x", "Clean up old chart files", _cleanup_charts_action),
        ],
        back_label="Back",
        help_func=show_help,
    )


# ----- administrator: data import/export --------------------------------------
@_admin_required
def _export_users_csv_action():
    path = import_export_service.export_users_csv()
    report(path is not None, f"Users exported to {path}" if path else "User export failed.")
    return None


@_admin_required
def _export_users_json_action():
    path = import_export_service.export_users_json()
    report(path is not None, f"Users exported to {path}" if path else "User export failed.")
    return None


@_admin_required
def _export_books_json_action():
    path = import_export_service.export_books_json()
    report(path is not None, f"Books exported to {path}" if path else "Book export failed.")
    return None


@_admin_required
def _export_books_csv_action():
    path = import_export_service.export_books_csv()
    report(path is not None, f"Books exported to {path}" if path else "Book export failed.")
    return None


@_admin_required
def _import_books_action():
    path = ask("Path to a JSON or CSV file with books (Enter to cancel): ")
    if not path:
        return None
    ok, message = import_export_service.import_books(path)
    report(ok, message)
    return None


@_admin_required
def _import_users_action():
    path = ask("Path to a JSON or CSV file with users (Enter to cancel): ")
    if not path:
        return None
    ok, message = import_export_service.import_users(path)
    report(ok, message)
    return None


def build_data_menu() -> Menu:
    return Menu(
        "DATA IMPORT / EXPORT",
        [
            MenuItem("u", "Export users (CSV)", _export_users_csv_action),
            MenuItem("j", "Export users (JSON)", _export_users_json_action),
            MenuItem("b", "Export books (JSON)", _export_books_json_action),
            MenuItem("c", "Export books (CSV)", _export_books_csv_action),
            MenuItem("i", "Import books (JSON/CSV)", _import_books_action),
            MenuItem("m", "Import users (JSON/CSV)", _import_users_action),
        ],
        back_label="Back",
        help_func=show_help,
    )


# ----- administrator: backup and recovery -------------------------------------
@_admin_required
def _backup_now_action():
    path = backup_service.create_backup()
    report(path is not None, f"Backup created: {path}" if path else "Backup failed.")
    return None


@_admin_required
def _list_backups_action():
    backups = backup_service.list_backups()
    print_table(["#", "Backup file"], [[i, path] for i, path in enumerate(backups, 1)])
    return None


@_admin_required
def _restore_action():
    backups = backup_service.list_backups()
    if not backups:
        report(False, "No backup files found in data/backup.")
        return None
    _list_backups_action()
    choice = ask_validated("Backup number to restore (0 to cancel): ",
                           lambda v: (v.isdigit() and 1 <= int(v) <= len(backups),
                                      "Enter a number from the list."))
    if choice is None:
        return None
    path = backups[int(choice) - 1]
    if not confirm("Restoring overwrites the current database. Continue?"):
        print("Operation cancelled.")
        return None
    ok, message = backup_service.restore_backup(path)
    report(ok, message)
    return None


@_admin_required
def _start_auto_backup_action():
    started = backup_service.start_auto_backup()
    report(started, "Automatic daily backups started." if started else "Automatic backups are already running.")
    return None


@_admin_required
def _stop_auto_backup_action():
    stopped = backup_service.stop_auto_backup()
    report(stopped, "Automatic backups stopped." if stopped else "Automatic backups are not running.")
    return None


def build_backup_menu() -> Menu:
    return Menu(
        "BACKUP AND RECOVERY",
        [
            MenuItem("b", "Create backup now", _backup_now_action),
            MenuItem("l", "List backups", _list_backups_action),
            MenuItem("r", "Restore from backup", _restore_action),
            MenuItem("s", "Start automatic backups", _start_auto_backup_action),
            MenuItem("t", "Stop automatic backups", _stop_auto_backup_action),
        ],
        back_label="Back",
        help_func=show_help,
    )


# ----- administrator top-level menu -------------------------------------------
def build_admin_menu() -> Menu:
    return Menu(
        "ADMINISTRATOR MENU",
        [
            MenuItem("u", "User management", lambda: _sub(build_user_mgmt_menu())),
            MenuItem("k", "Book management", lambda: _sub(build_book_mgmt_menu())),
            MenuItem("c", "Circulation management", lambda: _sub(build_circulation_menu())),
            MenuItem("s", "System statistics", lambda: _sub(build_stats_menu())),
            MenuItem("e", "Data import / export", lambda: _sub(build_data_menu())),
            MenuItem("p", "Backup and recovery", lambda: _sub(build_backup_menu())),
            MenuItem("r", "Regular user functions", lambda: _sub(build_user_menu(back_label="Back"))),
            MenuItem("o", "Logout", lambda: LOGOUT),
        ],
        back_label="Logout",
        help_func=show_help,
    )
