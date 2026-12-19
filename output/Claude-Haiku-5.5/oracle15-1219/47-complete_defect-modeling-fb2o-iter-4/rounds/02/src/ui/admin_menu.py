"""Administrator menus: user management, circulation, statistics and data management."""
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.query_service import query_service
from services.user_service import user_service
from ui.account_flows import read_password, register_user_flow
from ui.book_menu import run_book_management
from ui.console import (
    Menu,
    admin_only,
    ask_value,
    confirm,
    ensure_admin,
    print_error,
    print_info,
    print_result,
    print_section,
    print_table,
    prompt,
)
from ui.help import show_help_menu
from ui.user_menu import run_user_menu
from utils.validators import validator
from utils.logger import log_operation
from utils.chart_generator import chart_generator
from config.settings import LOW_STOCK_THRESHOLD, LOAN_PERIOD_DAYS

USER_COLUMNS = [
    ("StudentId", "Student ID", 14),
    ("Name", "Name", 14),
    ("Role", "Role", 14),
    ("Tel", "Contact", 20),
    ("Created", "Created", 20),
]

LOAN_COLUMNS = [
    ("RecordId", "No.", 6),
    ("StudentId", "Student ID", 14),
    ("UserName", "Name", 12),
    ("BookId", "Book ID", 16),
    ("BookName", "Title", 22),
    ("BorrowTime", "Borrowed", 12),
    ("DueDate", "Due date", 12),
    ("Status", "Status", 10),
]


def _current_admin_id():
    user = auth_service.current_user
    return user.studentId if user else None


# ----- user management ------------------------------------------------------

@admin_only
def _list_users():
    rows = []
    for user in user_service.get_all_users():
        rows.append({
            "StudentId": user.studentId,
            "Name": user.name,
            "Role": "Administrator" if user.is_admin else "Regular",
            "Tel": user.tel,
            "Created": user.createTime,
        })
    print_table(rows, USER_COLUMNS)


@admin_only
def _view_user():
    sid = ask_value("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_section("USER DETAILS")
    print(f"  Student ID : {user.studentId}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_admin else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.createTime}")
    print(f"  Updated    : {user.updateTime}")


@admin_only
def _update_user():
    sid = ask_value("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_info("Leave a field blank to keep its current value.")
    name = ask_value(f"New name [{user.name}]: ", validator.validate_name, optional=True)
    tel = ask_value(f"New contact [{user.tel or '-'}]: ", validator.validate_tel, optional=True)
    password = None
    if confirm("Change this user's password?"):
        password = read_password("New password: ")
    print_result(user_service.update_user(user.studentId, name=name, password=password, tel=tel))


@admin_only
def _delete_user():
    sid = ask_value("Student ID to delete: ", validator.validate_student_id)
    if sid == _current_admin_id():
        print_error("You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    if not confirm(f"Permanently delete user {sid} ({user.name}) and their circulation history?"):
        print_info("Deletion cancelled.")
        return
    print_result(user_service.delete_user(sid))


@admin_only
def _change_role():
    sid = ask_value("Student ID: ", validator.validate_student_id)
    if sid == _current_admin_id():
        print_error("You cannot change your own privilege level while logged in.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    choice = prompt(f"New role for {sid} (1 = administrator, 0 = regular user): ")
    if choice not in ("0", "1"):
        print_error("Invalid role. Enter 1 or 0.")
        return
    if not confirm(f"Change {sid} to {'administrator' if choice == '1' else 'regular user'}?"):
        print_info("Change cancelled.")
        return
    print_result(user_service.set_user_role(sid, choice == "1"))


@admin_only
def _register_new_user():
    register_user_flow()


def run_user_management():
    if not ensure_admin():
        return
    Menu(
        "USER MANAGEMENT",
        [
            ("1", "ls", "List all users", _list_users),
            ("2", "vw", "View user details", _view_user),
            ("3", "up", "Update user information", _update_user),
            ("4", "dl", "Delete user", _delete_user),
            ("5", "rl", "Change privilege level", _change_role),
            ("6", "rg", "Register new user", _register_new_user),
        ],
        help_callback=show_help_menu,
        back_label="Back to administrator menu",
    ).run()


# ----- circulation management -----------------------------------------------

@admin_only
def _active_loans():
    print_table(query_service.get_active_loans(), LOAN_COLUMNS)


@admin_only
def _admin_borrow():
    sid = ask_value("Student ID: ", validator.validate_student_id)
    bid = ask_value("Book ID: ", validator.validate_book_id)
    print_result(borrow_service.borrow_book(sid, bid))


@admin_only
def _admin_return():
    sid = ask_value("Student ID: ", validator.validate_student_id)
    bid = ask_value("Book ID: ", validator.validate_book_id)
    print_result(borrow_service.return_book(sid, bid))


@admin_only
def _reservation_queue():
    bid = ask_value("Book ID: ", validator.validate_book_id)
    status = query_service.get_book_status(bid)
    if status is None:
        print_error("Book not found.")
        return
    print_section(f"RESERVATION QUEUE FOR {bid}")
    print_table(
        status["reservations"],
        [("BookingState", "Queue", 7), ("StudentId", "Student ID", 14), ("UserName", "Name", 12)],
    )


@admin_only
def _admin_cancel_reservation():
    sid = ask_value("Student ID: ", validator.validate_student_id)
    bid = ask_value("Book ID: ", validator.validate_book_id)
    print_result(borrow_service.cancel_reservation(sid, bid))


def run_circulation_management():
    if not ensure_admin():
        return
    Menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "al", "View all active loans", _active_loans),
            ("2", "bw", "Borrow book for a student", _admin_borrow),
            ("3", "rt", "Return book for a student", _admin_return),
            ("4", "rq", "View reservation queue", _reservation_queue),
            ("5", "cx", "Cancel a student's reservation", _admin_cancel_reservation),
        ],
        help_callback=show_help_menu,
        back_label="Back to administrator menu",
    ).run()


# ----- statistics -----------------------------------------------------------

@admin_only
def _overview():
    stats = query_service.get_statistics()
    if stats is None:
        print_error("Statistics are unavailable due to a database error.")
        return
    print_section("SYSTEM OVERVIEW")
    print(f"  Total books        : {stats['total_books']}")
    print(f"  Total users        : {stats['total_users']}")
    print(f"  Current loans      : {stats['active_loans']}")
    print(f"  Overdue loans      : {stats['overdue_loans']} (loan period {LOAN_PERIOD_DAYS} days)")
    print(f"  Reservations       : {stats['reservations']}")


@admin_only
def _low_stock():
    stats = query_service.get_statistics()
    if stats is None:
        print_error("Statistics are unavailable due to a database error.")
        return
    print_section(f"INSUFFICIENT STOCK (fewer than {LOW_STOCK_THRESHOLD} copies)")
    print_table(stats["low_stock"], [("BookId", "Book ID", 16), ("BookName", "Title", 30), ("NumStorage", "Stock", 8)])


@admin_only
def _frequency():
    stats = query_service.get_statistics()
    if stats is None:
        print_error("Statistics are unavailable due to a database error.")
        return
    print_section("CIRCULATION FREQUENCY (most circulated first)")
    print_table(
        stats["circulation_frequency"],
        [("BookId", "Book ID", 16), ("BookName", "Title", 30), ("times", "Circulations", 12)],
    )


@admin_only
def _generate_charts():
    bar = chart_generator.generate_circulation_bar_chart()
    pie = chart_generator.generate_loan_status_pie_chart()
    removed = chart_generator.clean_old_charts()
    print_result((bar is not None, f"Bar chart saved to {bar}" if bar else "Bar chart not generated (no data or matplotlib missing)."))
    print_result((pie is not None, f"Pie chart saved to {pie}" if pie else "Pie chart not generated (no data or matplotlib missing)."))
    if removed:
        print_info(f"Removed {removed} outdated chart file(s).")


def run_statistics():
    if not ensure_admin():
        return
    Menu(
        "SYSTEM STATISTICS",
        [
            ("1", "ov", "System overview", _overview),
            ("2", "lo", "Insufficient stock list", _low_stock),
            ("3", "cf", "Circulation frequency", _frequency),
            ("4", "ch", "Generate charts (PNG)", _generate_charts),
        ],
        help_callback=show_help_menu,
        back_label="Back to administrator menu",
    ).run()


# ----- data management ------------------------------------------------------

@admin_only
def _export_users():
    print_result(data_io_service.export_users_csv())


@admin_only
def _export_books():
    print_result(data_io_service.export_books_json())


@admin_only
def _import_users():
    path = prompt("Path to a user file (.json or .csv): ")
    if not path:
        print_error("File path cannot be empty.")
        return
    print_result(data_io_service.import_users(path))


@admin_only
def _backup_now():
    path = backup_service.create_backup()
    if path:
        print_info(f"Backup created: {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")


@admin_only
def _list_backups():
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")


@admin_only
def _restore_backup():
    backups = backup_service.list_backups()
    if not backups:
        print_error("No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = prompt("Enter the backup number to restore: ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print_error("Invalid selection.")
        return
    if not confirm("This will overwrite the current database. Continue?"):
        print_info("Restore cancelled.")
        return
    print_result(backup_service.restore_backup(backups[int(choice) - 1]))


def run_data_management():
    if not ensure_admin():
        return
    Menu(
        "DATA EXPORT, IMPORT AND BACKUP",
        [
            ("1", "eu", "Export users (CSV, no passwords)", _export_users),
            ("2", "eb", "Export books (JSON)", _export_books),
            ("3", "iu", "Import users (JSON/CSV)", _import_users),
            ("4", "bk", "Create backup now", _backup_now),
            ("5", "lb", "List backups", _list_backups),
            ("6", "rs", "Restore from backup", _restore_backup),
        ],
        help_callback=show_help_menu,
        back_label="Back to administrator menu",
    ).run()


# ----- administrator main menu ---------------------------------------------

def run_admin_menu():
    """Show the administrator menu."""
    if not ensure_admin():
        return
    log_operation("admin_menu", auth_service.current_user, "administrator menu opened")
    Menu(
        "ADMINISTRATOR MENU",
        [
            ("1", "um", "User management", run_user_management),
            ("2", "bm", "Book management", run_book_management),
            ("3", "cm", "Circulation management", run_circulation_management),
            ("4", "ss", "System statistics", run_statistics),
            ("5", "dm", "Data export/import and backup", run_data_management),
            ("6", "uf", "Regular user functions", run_user_menu),
        ],
        help_callback=show_help_menu,
        back_label="Logout",
    ).run()
