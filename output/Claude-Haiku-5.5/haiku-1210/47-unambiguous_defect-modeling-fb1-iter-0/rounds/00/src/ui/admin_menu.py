"""Administrator menus: user, book, circulation, statistics, data and backup management."""
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from services.book_service import book_service
from ui.book_views import book_status_flow, search_books_menu, list_all_books
from ui.console import (
    admin_required,
    ask,
    ask_password,
    confirm,
    pause,
    print_book_detail,
    print_header,
    print_table,
    run_menu,
)
from ui.forms import ask_book_details, ask_new_user_details, not_empty
from ui.user_menu import user_menu
from utils.chart_generator import chart_generator
from utils.validators import validator


def _current_id():
    user = auth_service.current_user
    return user.student_id if user else None


# ----- user management ---------------------------------------------------------
@admin_required
def list_users():
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time] for u in users],
    )
    pause()


@admin_required
def add_user():
    details = ask_new_user_details()
    if details is None:
        return
    ok, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"])
    print(f"  {message}")
    if ok and confirm("Grant administrator role to this new user?"):
        _, role_message = user_service.set_user_role(details["student_id"], True)
        print(f"  {role_message}")
    pause()


@admin_required
def update_user():
    sid = ask("Student ID of the user", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    print(f"  Current: {user.name}, contact {user.tel or '-'}, role {user.role_name}")
    name = ask("New name (leave empty to keep)", validator.validate_name, optional=True)
    if name is None:
        return
    tel = ask("New contact (leave empty to keep)", validator.validate_tel, optional=True)
    if tel is None:
        return
    password = ask_password("New password (leave empty to keep)", validator.validate_password, optional=True)
    if password is None:
        return
    ok, message = user_service.update_user_info(
        sid, name=name or None, tel=tel or None, password=password or None)
    print(f"  {message}")
    pause()


@admin_required
def change_role():
    sid = ask("Student ID of the user", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    new_role = "Regular User" if user.is_admin else "Administrator"
    if not confirm(f"Change role of {user.name} ({sid}) from {user.role_name} to {new_role}?"):
        print("  Cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(sid, not user.is_admin)
    print(f"  {message}")
    pause()


@admin_required
def delete_user():
    sid = ask("Student ID of the user to delete", validator.validate_student_id)
    if sid is None:
        return
    if sid == _current_id():
        print("  You cannot delete your own account while logged in.")
        pause()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    if not confirm(f"Delete user {user.name} ({sid})? Their history records will also be removed."):
        print("  Cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(sid)
    print(f"  {message}")
    pause()


@admin_required
def user_management_menu():
    run_menu("USER MANAGEMENT", [
        ("l", "List all users", list_users),
        ("a", "Add user", add_user),
        ("u", "Update user information", update_user),
        ("r", "Change user role", change_role),
        ("d", "Delete user", delete_user),
    ], back_label="Back")


# ----- book management ---------------------------------------------------------
@admin_required
def add_book_flow():
    details = ask_book_details()
    if details is None:
        return
    ok, message = book_service.add_book(**details)
    print(f"  {message}")
    pause()


@admin_required
def update_book_flow():
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print_book_detail(book)
    print("  Leave a field empty to keep it. Type '-' to clear category or publisher.")
    title = ask("New title", validator.validate_book_name, optional=True)
    if title is None:
        return
    author = ask("New author", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask("New category", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask("New publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask("New publication date YYYY-MM-DD", validator.validate_date, optional=True)
    if publish_time is None:
        return
    stock = ask("New stock quantity", validator.validate_non_negative_int, optional=True)
    if stock is None:
        return

    def _clearable(value):
        if value == "":
            return None
        if value == "-":
            return ""
        return value

    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=_clearable(category),
        publisher=_clearable(publisher),
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    print(f"  {message}")
    pause()


@admin_required
def delete_book_flow():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print_book_detail(book)
    if not confirm(f"Permanently delete '{book.book_name}' ({book_id})? This cannot be undone."):
        print("  Cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    print(f"  {message}")
    pause()


@admin_required
def book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        ("a", "Add book", add_book_flow),
        ("u", "Update book", update_book_flow),
        ("d", "Delete book", delete_book_flow),
        ("s", "Search books", search_books_menu),
        ("l", "List all books", list_all_books),
        ("t", "Book status", book_status_flow),
    ], back_label="Back")


# ----- circulation management --------------------------------------------------
@admin_required
def list_loans():
    loans = borrow_service.get_active_loans()
    if loans is None:
        print("  Loans could not be loaded. See the system log.")
    else:
        print_table(
            ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
            [[l["student_id"], l["name"], l["book_id"], l["book_name"], l["borrow_time"],
              l["due_date"], "OVERDUE" if l["overdue"] else "On time"] for l in loans],
        )
    pause()


@admin_required
def list_reservations():
    rows = borrow_service.get_reservations()
    if rows is None:
        print("  Reservations could not be loaded. See the system log.")
    else:
        print_table(
            ["Book ID", "Title", "Student ID", "Name", "Queue number"],
            [[r["BookId"], r["BookName"], r["StudentId"], r["Name"], r["BookingState"]] for r in rows],
        )
    pause()


@admin_required
def return_on_behalf():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(sid, book_id)
    print(f"  {message}")
    pause()


@admin_required
def circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        ("l", "Active loans", list_loans),
        ("r", "Reservation queue", list_reservations),
        ("o", "Return a book on behalf of a user", return_on_behalf),
    ], back_label="Back")


# ----- statistics --------------------------------------------------------------
@admin_required
def show_summary():
    summary = stats_service.get_summary()
    if summary is None:
        print("  Statistics could not be loaded. See the system log.")
    else:
        print_header("SYSTEM SUMMARY")
        print(f"  Total books          : {summary['total_books']}")
        print(f"  Total copies (stock) : {summary['total_copies']}")
        print(f"  Total users          : {summary['total_users']}")
        print(f"  Current loans        : {summary['active_loans']}")
        print(f"  Current reservations : {summary['active_reservations']}")
    pause()


@admin_required
def show_low_stock():
    rows = stats_service.get_low_stock_books()
    if rows is None:
        print("  Statistics could not be loaded. See the system log.")
    else:
        print_table(["Title", "Book ID", "Stock"],
                    [[r["BookName"], r["BookId"], r["NumStorage"]] for r in rows])
    pause()


@admin_required
def show_frequency():
    rows = stats_service.get_circulation_frequency()
    if rows is None:
        print("  Statistics could not be loaded. See the system log.")
    else:
        print_table(
            ["Rank", "Book ID", "Title", "Circulation count"],
            [[index, r["BookId"], r["BookName"], r["frequency"]] for index, r in enumerate(rows, start=1)],
        )
    pause()


@admin_required
def generate_charts():
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("  No chart could be generated (there may be no data yet).")
    for path in paths:
        print(f"  Saved: {path}")
    pause()


@admin_required
def view_system_log(lines=30):
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            content = handle.readlines()[-lines:]
        print_header(f"LAST {lines} LOG LINES")
        for line in content:
            print("  " + line.rstrip())
    except FileNotFoundError:
        print("  No log file has been created yet.")
    except OSError as exc:
        print(f"  Cannot read the log file: {exc}")
    pause()


@admin_required
def statistics_menu():
    run_menu("SYSTEM STATISTICS", [
        ("m", "Summary", show_summary),
        ("w", "Low-stock books", show_low_stock),
        ("f", "Circulation frequency", show_frequency),
        ("c", "Generate charts (PNG)", generate_charts),
        ("g", "View system log", view_system_log),
    ], back_label="Back")


# ----- data import / export ----------------------------------------------------
def _report_export(path):
    if path:
        print(f"  Exported to: {path}")
    else:
        print("  Export failed. See the system log for details.")
    pause()


@admin_required
def export_users_csv():
    _report_export(data_io_service.export_users("csv"))


@admin_required
def export_users_json():
    _report_export(data_io_service.export_users("json"))


@admin_required
def export_books_json():
    _report_export(data_io_service.export_books("json"))


@admin_required
def export_books_csv():
    _report_export(data_io_service.export_books("csv"))


@admin_required
def import_books_flow():
    path = ask("Path to a JSON or CSV book file", not_empty)
    if path is None:
        return
    ok, message = data_io_service.import_books(path)
    print(f"  {message}")
    pause()


@admin_required
def import_users_flow():
    path = ask("Path to a JSON or CSV user file", not_empty)
    if path is None:
        return
    ok, message = data_io_service.import_users(path)
    print(f"  {message}")
    pause()


@admin_required
def data_menu():
    run_menu("DATA IMPORT / EXPORT", [
        ("e", "Export users (CSV)", export_users_csv),
        ("j", "Export users (JSON)", export_users_json),
        ("k", "Export books (JSON)", export_books_json),
        ("c", "Export books (CSV)", export_books_csv),
        ("i", "Import books (JSON/CSV)", import_books_flow),
        ("m", "Import users (JSON/CSV)", import_users_flow),
    ], back_label="Back")


# ----- backup and recovery -----------------------------------------------------
@admin_required
def backup_now():
    path = backup_service.backup_database()
    print(f"  Backup created: {path}" if path else "  Backup failed. See the system log.")
    pause()


@admin_required
def list_backups():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found.")
    for path in backups:
        print(f"  {path}")
    pause()


@admin_required
def restore_flow():
    path = ask("Path to the backup file (library_backup_*.db)", not_empty)
    if path is None:
        return
    if not confirm("Restoring replaces the current database. Continue?"):
        print("  Cancelled.")
        pause()
        return
    ok, message = backup_service.restore_database(path)
    print(f"  {message}")
    pause()


@admin_required
def backup_menu():
    run_menu("BACKUP AND RECOVERY", [
        ("n", "Backup now", backup_now),
        ("l", "List backups", list_backups),
        ("r", "Restore from backup", restore_flow),
    ], back_label="Back")


# ----- top-level administrator menu --------------------------------------------
@admin_required
def admin_menu():
    user = auth_service.current_user
    run_menu(f"ADMINISTRATOR MENU - {user.name}", [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics", statistics_menu),
        ("d", "Data import / export", data_menu),
        ("p", "Backup and recovery", backup_menu),
        ("x", "Regular user functions", user_menu),
    ], back_label="Log out")
