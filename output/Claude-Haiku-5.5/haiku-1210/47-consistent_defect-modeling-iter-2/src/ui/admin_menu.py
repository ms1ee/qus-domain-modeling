"""Administrator menus: users, books, circulation, statistics, import/export and backup."""
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.actions import (
    BOOK_HEADERS,
    LOAN_HEADERS,
    ask_book_fields,
    book_row,
    do_book_status,
    do_borrow,
    do_reserve,
    do_return,
    do_search_books,
    loan_row,
    prompt_registration,
    require_admin,
    show_circulation_records,
)
from ui.console import (
    confirm,
    print_error,
    print_info,
    print_result,
    print_success,
    print_table,
    print_title,
    prompt_value,
    read_input,
)
from ui.menu import Menu, MenuItem
from ui.user_menu import run_user_menu
from utils.backup_manager import backup_manager
from utils.validators import validator


def run_admin_menu():
    """Top-level administrator menu."""
    if not require_admin():
        return
    user = auth_service.current_user
    menu = Menu(
        f"ADMINISTRATOR MENU - {user.name} ({user.student_id})",
        [
            MenuItem("1", "User management", run_user_management, "u"),
            MenuItem("2", "Book management", run_book_management, "k"),
            MenuItem("3", "Circulation management", run_circulation_management, "c"),
            MenuItem("4", "System statistics and charts", run_statistics, "t"),
            MenuItem("5", "Data import / export", run_import_export, "i"),
            MenuItem("6", "Backup and recovery", run_backup, "p"),
            MenuItem("7", "Regular user functions", run_user_menu, "r"),
        ],
        back_label="Logout",
    )
    menu.run()


# ----- user management ---------------------------------------------------
def _list_users():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel or "", u.create_time or ""] for u in users])


def _add_user():
    info = prompt_registration()
    if info is None:
        return
    student_id, name, password, tel = info
    success, message = user_service.register_user(student_id, name, password, tel)
    print_result(success, message)
    if success and read_input("Grant administrator privileges to this user? (y/N): ").lower() in ("y", "yes"):
        ok, msg = user_service.set_user_role(student_id, True)
        print_result(ok, msg)


def _update_user():
    student_id = prompt_value("Student ID to update: ", validator.validate_student_id)
    if student_id is None:
        return
    if user_service.get_user_by_id(student_id) is None:
        print_error(f"User '{student_id}' does not exist.")
        return
    print_info("Leave a field blank to keep its current value.")
    name = prompt_value("New name: ", validator.validate_name, allow_empty=True)
    if name is None:
        return
    password = prompt_value("New password: ", validator.validate_password, allow_empty=True, secret=True)
    if password is None:
        return
    tel = prompt_value("New contact: ", validator.validate_tel, allow_empty=True)
    if tel is None:
        return
    success, message = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    print_result(success, message)


def _change_role():
    student_id = prompt_value("Student ID: ", validator.validate_student_id)
    if student_id is None:
        return
    answer = read_input("Make this user an administrator? (y = admin, n = regular user): ").lower()
    if answer not in ("y", "yes", "n", "no"):
        print_error("Please answer y or n.")
        return
    success, message = user_service.set_user_role(student_id, answer in ("y", "yes"))
    print_result(success, message)


def _delete_user():
    student_id = prompt_value("Student ID to delete: ", validator.validate_student_id)
    if student_id is None:
        return
    if auth_service.current_user and auth_service.current_user.student_id == student_id:
        print_error("You cannot delete the account you are currently logged in with.")
        return
    if user_service.get_user_by_id(student_id) is None:
        print_error(f"User '{student_id}' does not exist.")
        return
    if not confirm(f"Delete user '{student_id}' permanently?"):
        print_info("Deletion cancelled.")
        return
    success, message = user_service.delete_user(student_id)
    print_result(success, message)


def run_user_management():
    if not require_admin():
        return
    Menu("USER MANAGEMENT", [
        MenuItem("1", "List all users", _list_users, "l"),
        MenuItem("2", "Add user", _add_user, "a"),
        MenuItem("3", "Update user information", _update_user, "e"),
        MenuItem("4", "Change user role (permission)", _change_role, "g"),
        MenuItem("5", "Delete user", _delete_user, "d"),
    ], back_label="Back to administrator menu").run()


# ----- book management ---------------------------------------------------
def _list_books():
    books = book_service.get_all_books()
    print_table(BOOK_HEADERS, [book_row(b) for b in books])


def _add_book():
    values = ask_book_fields()
    if values is None:
        return
    success, message = book_service.add_book(
        book_name=values["book_name"],
        book_id=values["book_id"],
        auth=values["author"],
        category=values.get("category"),
        publisher=values.get("publisher"),
        publish_time=values.get("publish_time"),
        num_storage=values["num_storage"],
    )
    print_result(success, message)


def _update_book():
    book_id = prompt_value("Book ID to update: ", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error(f"Book ID '{book_id}' does not exist.")
        return
    values = ask_book_fields(current=book)
    if values is None:
        return
    if not values:
        print_info("No changes entered.")
        return
    success, message = book_service.update_book(book_id, **values)
    print_result(success, message)


def _delete_book():
    book_id = prompt_value("Book ID to delete: ", validator.validate_book_id)
    if book_id is None:
        return
    if book_service.get_book_by_id(book_id) is None:
        print_error(f"Book ID '{book_id}' does not exist.")
        return
    if not confirm(f"Delete book '{book_id}'? This cannot be undone."):
        print_info("Deletion cancelled.")
        return
    success, message = book_service.delete_book(book_id)
    print_result(success, message)


def run_book_management():
    if not require_admin():
        return
    Menu("BOOK MANAGEMENT", [
        MenuItem("1", "List all books", _list_books, "l"),
        MenuItem("2", "Add book", _add_book, "a"),
        MenuItem("3", "Update book information", _update_book, "e"),
        MenuItem("4", "Delete book", _delete_book, "d"),
        MenuItem("5", "Search books", do_search_books, "s"),
        MenuItem("6", "Book status details", do_book_status, "t"),
    ], back_label="Back to administrator menu").run()


# ----- circulation management --------------------------------------------
def _for_student(action):
    def runner():
        student_id = prompt_value("Student ID: ", validator.validate_student_id)
        if student_id is None:
            return
        action(student_id)
    return runner


def _active_loans():
    loans = borrow_service.list_active_loans()
    print_table(LOAN_HEADERS, [loan_row(loan) for loan in loans])


def _reservation_queue():
    entries = borrow_service.list_reservations()
    print_table(["Queue", "Student ID", "Book ID", "Title", "Requested"],
                [[e.booking_state, e.student_id, e.book_id, e.book_name or "", e.borrow_time]
                 for e in entries])


def run_circulation_management():
    if not require_admin():
        return
    Menu("CIRCULATION MANAGEMENT", [
        MenuItem("1", "Borrow a book for a student", _for_student(do_borrow), "b"),
        MenuItem("2", "Return a book for a student", _for_student(do_return), "r"),
        MenuItem("3", "Reserve a book for a student", _for_student(do_reserve), "v"),
        MenuItem("4", "Student circulation records", _for_student(show_circulation_records), "m"),
        MenuItem("5", "All active loans", _active_loans, "l"),
        MenuItem("6", "Reservation queues", _reservation_queue, "w"),
    ], back_label="Back to administrator menu").run()


# ----- statistics ----------------------------------------------------------
def _summary():
    summary = stats_service.get_summary()
    if summary is None:
        print_error("Statistics are unavailable due to a database error.")
        return
    print_title("SYSTEM SUMMARY")
    print(f"Total books         : {summary['total_books']}")
    print(f"Total users         : {summary['total_users']}")
    print(f"Current loans       : {summary['active_loans']}")
    print(f"Current reservations: {summary['active_reservations']}")


def _insufficient_stock():
    items = stats_service.get_insufficient_stock()
    print_table(["Book ID", "Title", "Current stock"],
                [[i["book_id"], i["book_name"], i["stock"]] for i in items])


def _circulation_frequency():
    items = stats_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Times borrowed"],
                [[rank, i["book_id"], i["book_name"], i["times"]]
                 for rank, i in enumerate(items, start=1)])


def _generate_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print_info("No data available for charts.")
        return
    for path in paths:
        print_success(f"Chart saved: {path}")


def run_statistics():
    if not require_admin():
        return
    Menu("SYSTEM STATISTICS", [
        MenuItem("1", "System summary", _summary, "s"),
        MenuItem("2", "Books with insufficient stock", _insufficient_stock, "i"),
        MenuItem("3", "Circulation frequency ranking", _circulation_frequency, "f"),
        MenuItem("4", "Generate statistical charts (PNG)", _generate_charts, "c"),
    ], back_label="Back to administrator menu").run()


# ----- import / export -----------------------------------------------------
def _export_users():
    path = import_export_service.export_users_csv()
    if path:
        print_success(f"Users exported to {path}")
    else:
        print_error("Export failed. Check the file permissions and logs/system.log.")


def _export_books():
    path = import_export_service.export_books_json()
    if path:
        print_success(f"Books exported to {path}")
    else:
        print_error("Export failed. Check the file permissions and logs/system.log.")


def _import_file(importer):
    def runner():
        path = prompt_value("Path to .json or .csv file: ", validator.validate_file_path)
        if path is None:
            return
        success, message = importer(path)
        print_result(success, message)
    return runner


def run_import_export():
    if not require_admin():
        return
    Menu("DATA IMPORT / EXPORT", [
        MenuItem("1", "Export users (CSV, no passwords)", _export_users, "u"),
        MenuItem("2", "Export books (JSON)", _export_books, "k"),
        MenuItem("3", "Import users (JSON or CSV)", _import_file(import_export_service.import_users), "i"),
        MenuItem("4", "Import books (JSON or CSV)", _import_file(import_export_service.import_books), "j"),
    ], back_label="Back to administrator menu").run()


# ----- backup ----------------------------------------------------------------
def _create_backup():
    path = backup_manager.create_backup()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. Check logs/system.log.")


def _list_backups():
    backups = backup_manager.list_backups()
    print_info(f"Backup directory: {FILE_PATHS['backup_dir']}")
    print_table(["Backup file"], [[b] for b in backups])


def _restore_backup():
    _list_backups()
    path = prompt_value("Backup file path to restore: ", validator.validate_file_path)
    if path is None:
        return
    if not confirm("Restoring overwrites the current database (a safety backup is made first)."):
        print_info("Restore cancelled.")
        return
    if backup_manager.restore_backup(path):
        print_success("Database restored successfully.")
    else:
        print_error("Restore failed: the file is missing or is not a valid backup.")


def _backup_status():
    state = "running" if backup_manager.is_periodic_running() else "stopped"
    print_info(f"Periodic automatic backup is {state}.")


def run_backup():
    if not require_admin():
        return
    Menu("BACKUP AND RECOVERY", [
        MenuItem("1", "Create backup now", _create_backup, "c"),
        MenuItem("2", "List backups", _list_backups, "l"),
        MenuItem("3", "Restore from backup", _restore_backup, "r"),
        MenuItem("4", "Periodic backup status", _backup_status, "s"),
    ], back_label="Back to administrator menu").run()
