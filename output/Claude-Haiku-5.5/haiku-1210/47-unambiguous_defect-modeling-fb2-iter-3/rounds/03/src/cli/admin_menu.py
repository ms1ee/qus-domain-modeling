"""Administrator menus: user, book, circulation, statistics and data management."""
from cli.common_actions import (
    action_book_details,
    action_borrow,
    action_register,
    action_return,
    action_search,
)
from cli.console import (
    ask,
    ask_validated,
    confirm,
    pause,
    print_book_detail,
    print_books,
    print_error,
    print_header,
    print_info,
    print_section,
    print_success,
    print_user_detail,
    print_users,
)
from cli.help_menu import show_help
from cli.menu import BACK, EXIT, Menu, MenuItem
from cli.user_menu import run_user_menu
from config.settings import FILE_PATHS
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.circulation_utils import due_date_of, is_overdue
from services.data_service import data_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _sub(runner):
    """Wrap a sub-menu so that returning BACK only leaves the sub-menu."""

    def _inner():
        result = runner()
        return EXIT if result == EXIT else None

    return _inner


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()


def _ask_optional_update(label, check, allow_clear=False):
    """Returns (ok, value): value None keeps the current value, '' clears it."""
    hint = "Enter to keep"
    if allow_clear:
        hint += ", '-' to clear"
    while True:
        raw = ask(f"{label} [{hint}]")
        if raw == "":
            return True, None
        if allow_clear and raw == "-":
            return True, ""
        ok, err = check(raw)
        if ok:
            return True, raw
        print_error(err)


# ---------------------------------------------------------------- user management
def _list_users():
    print_header("All Users")
    print_users(user_service.get_all_users())
    pause()


def _view_user():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
    else:
        print_header("User Details")
        print_user_detail(user)
        loans = borrow_service.get_user_history(sid)
        if loans is not None:
            print(f"  Borrowed now  : {len(loans['borrowed'])}")
            print(f"  Reservations  : {len(loans['reserved'])}")
    pause()


def _update_user():
    sid = ask_validated("Student ID of user to update", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print_user_detail(user)
    ok_name, name = _ask_optional_update("New name", validator.validate_name)
    ok_pwd, password = _ask_optional_update("New password", validator.validate_password)
    ok_tel, tel = _ask_optional_update("New contact", validator.validate_tel, allow_clear=True)
    kwargs = {"name": name, "password": password, "tel": tel}
    if all(v is None for v in kwargs.values()):
        print_info("No changes were entered.")
        pause()
        return
    ok, msg = user_service.update_user(sid, **kwargs)
    _report(ok, msg)


def _delete_user():
    sid = ask_validated("Student ID of user to delete", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print_user_detail(user)
    if not confirm(f"Permanently delete user {sid}?"):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, msg = user_service.delete_user(sid)
    _report(ok, msg)


def _change_privilege():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print_info(f"Current role of {sid}: {user.role_name}")
    answer = ask("New role: 1 = Administrator, 0 = Regular User")
    if answer not in ("0", "1"):
        print_error("Enter 1 or 0.")
        pause()
        return
    if not confirm(f"Change role of {sid} to {'Administrator' if answer == '1' else 'Regular User'}?"):
        print_info("Change cancelled.")
        pause()
        return
    ok, msg = user_service.set_user_privilege(sid, answer == "1")
    _report(ok, msg)


def run_user_management():
    menu = Menu(
        "User Management",
        [
            MenuItem("1", "Register new user", action_register, "a"),
            MenuItem("2", "List all users", _list_users, "l"),
            MenuItem("3", "View user details", _view_user, "v"),
            MenuItem("4", "Update user information", _update_user, "u"),
            MenuItem("5", "Delete user", _delete_user, "d"),
            MenuItem("6", "Change user privilege", _change_privilege, "p"),
            MenuItem("0", "Back to admin menu", lambda: BACK, "b"),
        ],
        help_callback=show_help,
    )
    return menu.run()


# ---------------------------------------------------------------- book management
def _add_book():
    print_header("Add Book")
    title = ask_validated("Book title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return
    book_id = ask_validated("Book ID (letters, digits, hyphens)", validator.validate_book_id)
    if book_id is None:
        return
    author = ask_validated("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return
    category = ask_validated("Category (1-10 characters)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_validated("Publisher (1-30 characters)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_validated("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
    if publish_time is None:
        return
    stock = ask_validated("Stock quantity (non-negative integer)", validator.validate_stock)
    if stock is None:
        return
    ok, msg = book_service.add_book(
        book_name=title,
        book_id=book_id,
        auth=author,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock,
    )
    _report(ok, msg)


def _update_book():
    book_id = ask_validated("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    print_book_detail(book)
    _, title = _ask_optional_update("New title", validator.validate_book_name)
    _, author = _ask_optional_update("New author", validator.validate_author)
    _, category = _ask_optional_update("New category", validator.validate_category, allow_clear=True)
    _, publisher = _ask_optional_update("New publisher", validator.validate_publisher, allow_clear=True)
    _, publish_time = _ask_optional_update("New publication date", validator.validate_date, allow_clear=True)
    _, stock = _ask_optional_update("New stock quantity", validator.validate_stock)
    values = [title, author, category, publisher, publish_time, stock]
    if all(v is None for v in values):
        print_info("No changes were entered.")
        pause()
        return
    ok, msg = book_service.update_book(
        book_id,
        book_name=title,
        auth=author,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=stock,
    )
    _report(ok, msg)


def _delete_book():
    book_id = ask_validated("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        pause()
        return
    print_book_detail(book)
    if not confirm(f"Permanently delete book {book_id}?"):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, msg = book_service.delete_book(book_id)
    _report(ok, msg)


def _list_books():
    print_header("All Books")
    print_books(book_service.get_all_books())
    pause()


def run_book_management():
    menu = Menu(
        "Book Management",
        [
            MenuItem("1", "Add book", _add_book, "a"),
            MenuItem("2", "Update book", _update_book, "u"),
            MenuItem("3", "Delete book", _delete_book, "d"),
            MenuItem("4", "Search books", action_search, "s"),
            MenuItem("5", "View book details", action_book_details, "v"),
            MenuItem("6", "List all books", _list_books, "l"),
            MenuItem("0", "Back to admin menu", lambda: BACK, "b"),
        ],
        help_callback=show_help,
    )
    return menu.run()


# ---------------------------------------------------------------- circulation management
def _active_loans():
    rows = borrow_service.get_all_active_loans()
    print_header("Active Loans")
    if not rows:
        print_info("No active loans.")
    for r in rows:
        status = "OVERDUE" if is_overdue(r["BorrowTime"]) else "on time"
        print(
            f"  {r['StudentId']:<14}{r['BookId']:<14}{r['BookName']:<26}"
            f"borrowed {r['BorrowTime']}  due {due_date_of(r['BorrowTime'])}  [{status}]"
        )
    pause()


def _reservations():
    rows = borrow_service.get_all_reservations()
    print_header("Reservation Queues")
    if not rows:
        print_info("No active reservations.")
    current_book = None
    for r in rows:
        if r["BookId"] != current_book:
            current_book = r["BookId"]
            print_section(f"{r['BookId']} - {r['BookName']}")
        print(f"  #{r['BookingState']}  {r['StudentId']}")
    pause()


def _borrow_for_user():
    sid = ask_validated("Reader student ID", validator.validate_student_id)
    if sid is None:
        return
    action_borrow(sid)


def _return_for_user():
    sid = ask_validated("Reader student ID", validator.validate_student_id)
    if sid is None:
        return
    action_return(sid)


def run_circulation_management():
    menu = Menu(
        "Circulation Management",
        [
            MenuItem("1", "List active loans (overdue flagged)", _active_loans, "l"),
            MenuItem("2", "View reservation queues", _reservations, "r"),
            MenuItem("3", "Borrow a book for a reader", _borrow_for_user, "w"),
            MenuItem("4", "Return a book for a reader", _return_for_user, "e"),
            MenuItem("0", "Back to admin menu", lambda: BACK, "b"),
        ],
        help_callback=show_help,
    )
    return menu.run()


# ---------------------------------------------------------------- statistics
def _summary():
    summary = statistics_service.get_summary()
    print_header("System Statistics")
    if summary is None:
        print_error("Statistics are unavailable due to a database error.")
        pause()
        return
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Current loans        : {summary['current_loans']}")
    print(f"  Current reservations : {summary['current_reservations']}")
    print_section("Books with insufficient stock (stock < 3)")
    if not summary["low_stock_books"]:
        print("  None.")
    for b in summary["low_stock_books"]:
        print(f"  {b.bookName:<30} stock: {b.numStorage}")
    print_section("Circulation frequency (most circulated first)")
    freq = statistics_service.get_circulation_frequency()
    if not freq:
        print("  No books registered.")
    for r in freq:
        print(f"  {r['bookName']:<30} {r['times']}")
    pause()


def _charts():
    paths = statistics_service.generate_charts()
    print_header("Statistical Charts")
    if not paths:
        print_info("No chart was generated (no data, or matplotlib is unavailable).")
    for path in paths:
        print_success(f"Saved: {path}")
    removed = chart_generator.cleanup_old_charts(max_age_days=7)
    if removed:
        print_info(f"Removed {removed} outdated chart file(s).")
    pause()


def run_statistics_menu():
    menu = Menu(
        "System Statistics",
        [
            MenuItem("1", "Summary and circulation frequency", _summary, "s"),
            MenuItem("2", "Generate statistical charts (PNG)", _charts, "c"),
            MenuItem("0", "Back to admin menu", lambda: BACK, "b"),
        ],
        help_callback=show_help,
    )
    return menu.run()


# ---------------------------------------------------------------- data management
def _export_users():
    path = ask("Output file path (Enter for default in data/export)")
    ok, msg = data_service.export_users_csv(path or None)
    _report(ok, msg)


def _export_books():
    path = ask("Output file path (Enter for default in data/export)")
    ok, msg = data_service.export_books_json(path or None)
    _report(ok, msg)


def _import_books():
    path = ask("Path to book file (.json or .csv)")
    if not path:
        print_error("A file path is required.")
        pause()
        return
    ok, msg = data_service.import_books(path)
    _report(ok, msg)


def _import_users():
    path = ask("Path to user file (.json or .csv)")
    if not path:
        print_error("A file path is required.")
        pause()
        return
    ok, msg = data_service.import_users(path)
    _report(ok, msg)


def _backup():
    ok, msg = data_service.backup_database()
    _report(ok, msg)


def _list_backups():
    print_header("Available Backups")
    backups = data_service.list_backups()
    if not backups:
        print_info(f"No backups found in {FILE_PATHS['backup_dir']}.")
    for path in backups:
        print(f"  {path}")
    pause()


def _restore():
    backups = data_service.list_backups()
    print_header("Restore Database")
    if not backups:
        print_info("No backups available.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = ask("Enter the backup number (or a full file path)")
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice
    if not path:
        return
    if not confirm("Restoring replaces the current database. Continue?"):
        print_info("Restore cancelled.")
        pause()
        return
    ok, msg = data_service.restore_database(path)
    _report(ok, msg)


def run_data_management():
    menu = Menu(
        "Data Import / Export / Backup",
        [
            MenuItem("1", "Export users to CSV", _export_users, "u"),
            MenuItem("2", "Export books to JSON", _export_books, "j"),
            MenuItem("3", "Import books (JSON or CSV)", _import_books, "i"),
            MenuItem("4", "Import users (JSON or CSV)", _import_users, "m"),
            MenuItem("5", "Back up database now", _backup, "k"),
            MenuItem("6", "Restore database from backup", _restore, "r"),
            MenuItem("7", "List backup files", _list_backups, "g"),
            MenuItem("0", "Back to admin menu", lambda: BACK, "b"),
        ],
        help_callback=show_help,
    )
    return menu.run()


# ---------------------------------------------------------------- admin main menu
def run_admin_menu():
    """Show the administrator menu for the logged-in admin. Returns BACK or EXIT."""
    from services.auth_service import auth_service

    admin = auth_service.current_user
    if admin is None or not admin.is_admin:
        print_error("Administrator permission is required.")
        pause()
        return BACK
    menu = Menu(
        f"Administrator Menu - {admin.name} ({admin.studentId})",
        [
            MenuItem("1", "User management", _sub(run_user_management), "u"),
            MenuItem("2", "Book management", _sub(run_book_management), "k"),
            MenuItem("3", "Circulation management", _sub(run_circulation_management), "c"),
            MenuItem("4", "System statistics and charts", _sub(run_statistics_menu), "t"),
            MenuItem("5", "Data import/export and backup", _sub(run_data_management), "e"),
            MenuItem("6", "Regular user functions", _sub(run_user_menu), "f"),
            MenuItem("0", "Logout", lambda: BACK, "b"),
        ],
        help_callback=show_help,
    )
    return menu.run()
