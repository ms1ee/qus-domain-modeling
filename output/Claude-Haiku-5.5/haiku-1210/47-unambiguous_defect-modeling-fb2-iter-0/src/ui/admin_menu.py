"""Administrator menus: user, book, circulation, statistics, data and backup management."""
from config.settings import BACKUP_DIR  # noqa: F401  (documented location of backups)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.book_service import book_service
from services.io_service import io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui import forms, user_menu
from ui.console import (
    MenuExit,
    ask_valid,
    confirm,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    prompt,
    run_menu,
)
from utils.validators import validator


def _require(permission: str) -> bool:
    if not auth_service.has_permission(permission):
        print_error("You do not have permission to perform this operation.")
        return False
    return True


def _actor() -> str:
    return auth_service.actor_id()


def _report(ok: bool, message: str) -> None:
    (print_success if ok else print_error)(message)


# ----- user management ------------------------------------------------------
def list_users_flow() -> None:
    forms.print_user_list(user_service.get_all_users())


def search_users_flow() -> None:
    keyword = ask_valid("Keyword (student ID or name)", validator.validate_search_keyword)
    if keyword is None:
        return
    forms.print_user_list(user_service.search_users(keyword))


def edit_user_flow() -> None:
    sid = forms.prompt_student_id("Student ID to edit")
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_info(f"Current: name={user.name}, contact={user.tel or '-'}")
    name = ask_valid("New name", validator.validate_name, optional=True)
    if name is None:
        return
    password = ask_valid("New password", validator.validate_password, optional=True, secret=True)
    if password is None:
        return
    tel = ask_valid("New contact", validator.validate_tel, optional=True)
    if tel is None:
        return
    _report(*user_service.update_user(sid, name=name or None,
                                      password=password or None, tel=tel or None))


def delete_user_flow() -> None:
    sid = forms.prompt_student_id("Student ID to delete")
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    if not confirm(f"Delete user '{user.name}' ({sid})?"):
        print_info("Deletion cancelled.")
        return
    _report(*user_service.delete_user(sid, acting_student_id=_actor()))


def change_permission_flow() -> None:
    sid = forms.prompt_student_id("Student ID")
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_info(f"Current role: {'Administrator' if user.is_admin_user else 'Regular user'}")
    choice = prompt("Set role: 1 = Administrator, 2 = Regular user [0 = cancel]: ")
    if choice == "0":
        return
    if choice not in ("1", "2"):
        print_error("Invalid choice.")
        return
    make_admin = choice == "1"
    if not confirm(f"Change role of '{sid}' to {'Administrator' if make_admin else 'Regular user'}?"):
        print_info("Cancelled.")
        return
    _report(*user_service.set_admin_flag(sid, make_admin, acting_student_id=_actor()))


def user_management_menu() -> None:
    if not _require("user_manage"):
        return
    run_menu("User Management", [
        ("l", "List all users", list_users_flow),
        ("s", "Search users", search_users_flow),
        ("a", "Add user (registration)", forms.register_form),
        ("e", "Edit user information", edit_user_flow),
        ("d", "Delete user", delete_user_flow),
        ("p", "Change permission level", change_permission_flow),
    ], back_label="Back")


# ----- book management ------------------------------------------------------
def list_books_flow() -> None:
    forms.print_book_list(book_service.get_all_books())


def view_book_flow() -> None:
    bid = forms.prompt_book_id()
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error("Book not found.")
        return
    forms.print_book_detail(book)


def book_management_menu() -> None:
    if not _require("book_manage"):
        return
    run_menu("Book Management", [
        ("l", "List all books", list_books_flow),
        ("s", "Search books", forms.search_books_interactive),
        ("v", "View book details", view_book_flow),
        ("a", "Add book", forms.add_book_form),
        ("e", "Edit book", forms.update_book_form),
        ("d", "Delete book", forms.delete_book_form),
    ], back_label="Back")


# ----- circulation management -----------------------------------------------
def active_loans_flow() -> None:
    print_table(borrow_service.list_active_loans(), forms.RECORD_COLUMNS)


def reservation_queues_flow() -> None:
    print_table(borrow_service.list_reservation_queues(), forms.RECORD_COLUMNS)


def _student_and_book():
    sid = forms.prompt_student_id("Student ID")
    if sid is None:
        return None, None
    bid = forms.prompt_book_id()
    if bid is None:
        return None, None
    return sid, bid


def borrow_for_user_flow() -> None:
    sid, bid = _student_and_book()
    if sid:
        _report(*borrow_service.borrow_book(sid, bid))


def return_for_user_flow() -> None:
    sid, bid = _student_and_book()
    if sid:
        _report(*borrow_service.return_book(sid, bid))


def cancel_for_user_flow() -> None:
    sid, bid = _student_and_book()
    if sid:
        _report(*borrow_service.cancel_reservation(sid, bid))


def circulation_menu() -> None:
    if not _require("circulation_manage"):
        return
    run_menu("Circulation Management", [
        ("l", "Active loans (with overdue status)", active_loans_flow),
        ("q", "Reservation queues", reservation_queues_flow),
        ("b", "Borrow a book for a user", borrow_for_user_flow),
        ("r", "Return a book for a user", return_for_user_flow),
        ("c", "Cancel a reservation for a user", cancel_for_user_flow),
    ], back_label="Back")


# ----- statistics -----------------------------------------------------------
def totals_flow() -> None:
    rows = [{"Item": key, "Count": value} for key, value in stats_service.get_totals().items()]
    print_table(rows, [("Item", "Item"), ("Count", "Count")])


def low_stock_flow() -> None:
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("CurrentStock", "Current stock")])


def frequency_flow() -> None:
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Circulations")])


def charts_flow() -> None:
    paths = stats_service.generate_charts()
    if not paths:
        print_error("No chart could be generated (no data or a file error occurred).")
        return
    for path in paths:
        print_success(f"Chart saved: {path}")


def statistics_menu() -> None:
    if not _require("statistics"):
        return
    run_menu("System Statistics", [
        ("t", "Overall totals", totals_flow),
        ("w", "Low stock books (fewer than 3)", low_stock_flow),
        ("f", "Circulation frequency ranking", frequency_flow),
        ("g", "Generate statistical charts (PNG)", charts_flow),
    ], back_label="Back")


# ----- data import / export -------------------------------------------------
def export_users_flow() -> None:
    path = io_service.export_users("csv")
    _report(path is not None, f"User data exported to {path}" if path else
            "Export failed. Check the file permissions and the log.")


def export_books_flow() -> None:
    path = io_service.export_books("json")
    _report(path is not None, f"Book data exported to {path}" if path else
            "Export failed. Check the file permissions and the log.")


def import_users_flow() -> None:
    path = ask_valid("Path to user file (.json or .csv)", validator.validate_file_path)
    if path is None:
        return
    _report(*io_service.import_users(path))


def import_books_flow() -> None:
    path = ask_valid("Path to book file (.json or .csv)", validator.validate_file_path)
    if path is None:
        return
    _report(*io_service.import_books(path))


def data_menu() -> None:
    if not _require("data_export"):
        return
    run_menu("Data Import / Export", [
        ("u", "Export user data (CSV)", export_users_flow),
        ("b", "Export book data (JSON)", export_books_flow),
        ("i", "Import user data (JSON or CSV)", import_users_flow),
        ("j", "Import book data (JSON or CSV)", import_books_flow),
    ], back_label="Back")


# ----- backup and recovery --------------------------------------------------
def create_backup_flow() -> None:
    path = backup_service.create_backup()
    _report(path is not None, f"Backup created: {path}" if path else
            "Backup failed. See the log for details.")


def list_backups_flow() -> None:
    backups = backup_service.list_backups()
    if not backups:
        print_info(f"No backups found in {BACKUP_DIR}.")
        return
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")


def restore_backup_flow() -> None:
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backups available to restore.")
        return
    list_backups_flow()
    choice = prompt("Select a backup number to restore [0 = cancel]: ")
    if choice == "0" or not choice.isdigit():
        print_info("Cancelled.")
        return
    index = int(choice)
    if not 1 <= index <= len(backups):
        print_error("Invalid backup number.")
        return
    if not confirm("Restoring replaces the current data (a safety copy is saved first)."):
        print_info("Restore cancelled.")
        return
    _report(*backup_service.restore_backup(backups[index - 1]))


def auto_backup_status_flow() -> None:
    state = "running" if backup_service.is_auto_backup_running() else "stopped"
    print_info(f"Automatic backup is {state}; interval {backup_service.interval} seconds.")


def backup_menu() -> None:
    if not _require("data_export"):
        return
    run_menu("Backup and Recovery", [
        ("c", "Create backup now", create_backup_flow),
        ("l", "List backups", list_backups_flow),
        ("r", "Restore from backup", restore_backup_flow),
        ("a", "Automatic backup status", auto_backup_status_flow),
    ], back_label="Back")


# ----- top-level administrator menu -----------------------------------------
def logout_flow() -> None:
    raise MenuExit()


def run_admin_menu() -> None:
    """Show the administrator menu. Requires a logged-in administrator."""
    admin = auth_service.current_user
    if admin is None or not admin.is_admin_user:
        print_error("Administrator access required.")
        return
    run_menu(f"Administrator Menu - {admin.name}", [
        ("u", "User management", user_management_menu),
        ("b", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics and charts", statistics_menu),
        ("e", "Data import / export", data_menu),
        ("k", "Backup and recovery", backup_menu),
        ("p", "Personal functions (regular user menu)", user_menu.run_user_menu),
        ("o", "Logout", logout_flow),
    ], back_label="Logout")
