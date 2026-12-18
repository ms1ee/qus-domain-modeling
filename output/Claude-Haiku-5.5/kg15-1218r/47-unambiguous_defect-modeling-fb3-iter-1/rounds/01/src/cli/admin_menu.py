"""Administrator menus: user, book, circulation, statistics, data, backup and logs."""
from cli.book_flows import (add_book_flow, book_status_flow, delete_book_flow,
                            search_books_flow, update_book_flow)
from cli.console import (Menu, Option, ask_new_password, ask_valid, confirm, pause,
                         print_table, prompt_password, show_result)
from cli.user_menu import run_user_menu
from config.settings import APP_NAME, FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.logger import log_error
from utils.validators import validator


def _any_path_check(_value):
    return True, ""


def _admin_name():
    user = auth_service.current_user
    return user.name if user else ""


# ---------- User management ----------

def register_account_flow():
    print("\n--- New Account Registration ---")
    student_id = ask_valid("Student ID (4-10 letters/digits): ", validator.validate_student_id)
    name = ask_valid("Name: ", validator.validate_name)
    password = ask_new_password()
    tel = ask_valid("Contact (phone/email, optional): ", validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, msg)
    pause()


def list_users_flow():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"]
                 for u in users])
    print(f"Total users: {len(users)}")
    pause()


def view_user_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
    else:
        print(f"\nStudent ID : {user.student_id}\nName       : {user.name}")
        print(f"Role       : {user.role_name}\nContact    : {user.tel or '-'}")
        print(f"Created    : {user.create_time or '-'}\nUpdated    : {user.update_time or '-'}")
    pause()


def update_user_flow():
    sid = ask_valid("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        pause()
        return
    name = ask_valid(f"New name [{user.name}] (Enter to keep): ", validator.validate_name, optional=True)
    tel = ask_valid("New contact (Enter to keep): ", validator.validate_tel, optional=True)
    password = None
    if confirm("Reset this user's password?"):
        password = ask_new_password()
    ok, msg = user_service.update_user(sid, name=name or None, password=password, tel=tel or None)
    show_result(ok, msg)
    pause()


def change_role_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        pause()
        return
    target_admin = not user.is_administrator
    target_name = "Administrator" if target_admin else "Regular User"
    if not confirm(f"Change role of {sid} from {user.role_name} to {target_name}?"):
        show_result(False, "Role change cancelled.")
        pause()
        return
    ok, msg = user_service.set_user_role(sid, target_admin)
    show_result(ok, msg)
    pause()


def delete_user_flow():
    sid = ask_valid("Student ID to delete: ", validator.validate_student_id)
    if auth_service.current_user and auth_service.current_user.student_id == sid:
        show_result(False, "You cannot delete the account you are logged in with.")
        pause()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        pause()
        return
    if not confirm(f"Permanently delete user {sid} ({user.name})?"):
        show_result(False, "Deletion cancelled.")
        pause()
        return
    ok, msg = user_service.delete_user(sid)
    show_result(ok, msg)
    pause()


def user_management_menu():
    Menu("USER MANAGEMENT", [
        Option("List all users", list_users_flow, "l"),
        Option("View user details", view_user_flow, "v"),
        Option("Register new user", register_account_flow, "a"),
        Option("Update user information", update_user_flow, "u"),
        Option("Change user role (permissions)", change_role_flow, "p"),
        Option("Delete user", delete_user_flow, "d"),
    ]).run()


# ---------- Book management ----------

def book_management_menu():
    Menu("BOOK MANAGEMENT", [
        Option("Search books", search_books_flow, "s"),
        Option("Add book", add_book_flow, "a"),
        Option("Update book", update_book_flow, "u"),
        Option("Delete book", delete_book_flow, "d"),
        Option("Book status and circulation", book_status_flow, "t"),
    ]).run()


# ---------- Circulation management ----------

def _student_and_book():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    return sid, bid


def admin_borrow_flow():
    sid, bid = _student_and_book()
    ok, msg = borrow_service.borrow_book(sid, bid)
    show_result(ok, msg)
    pause()


def admin_return_flow():
    sid, bid = _student_and_book()
    ok, msg = borrow_service.return_book(sid, bid)
    show_result(ok, msg)
    pause()


def admin_reserve_flow():
    sid, bid = _student_and_book()
    ok, msg = borrow_service.reserve_book(sid, bid)
    show_result(ok, msg)
    pause()


def overdue_flow():
    rows = stats_service.get_overdue_loans()
    print_table(["Student ID", "Book ID", "Title", "Borrowed on"],
                [[r["StudentId"], r["BookId"], r["BookName"], r["BorrowTime"]] for r in rows])
    print(f"Overdue loans: {len(rows)}")
    pause()


def active_loans_flow():
    rows = stats_service.get_active_loans()
    print_table(["Student ID", "Book ID", "Title", "Borrowed on"],
                [[r["StudentId"], r["BookId"], r["BookName"], r["BorrowTime"]] for r in rows])
    print(f"Active loans: {len(rows)}")
    pause()


def circulation_menu():
    Menu("CIRCULATION MANAGEMENT", [
        Option("Borrow a book for a student", admin_borrow_flow, "o"),
        Option("Return a book for a student", admin_return_flow, "r"),
        Option("Reserve a book for a student", admin_reserve_flow, "v"),
        Option("Overdue loans", overdue_flow, "w"),
        Option("Active loans", active_loans_flow, "e"),
    ]).run()


# ---------- Statistics ----------

def overview_flow():
    s = stats_service.get_summary()
    print(f"\nTotal book titles : {s['total_books']}")
    print(f"Total copies      : {s['total_copies']}")
    print(f"Available copies  : {s['available_copies']}")
    print(f"Total users       : {s['total_users']}")
    print(f"Current loans     : {s['active_loans']}")
    print(f"Reservations      : {s['reservations']}")
    print(f"Overdue loans     : {s['overdue_loans']}")
    pause()


def low_stock_flow():
    rows = stats_service.get_low_stock_books()
    print_table(["Book ID", "Title", "Current stock"],
                [[r["book_id"], r["title"], r["stock"]] for r in rows])
    pause()


def frequency_flow():
    rows = stats_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Circulation count"],
                [[i, r["book_id"], r["title"], r["times"]] for i, r in enumerate(rows, 1)])
    pause()


def charts_flow():
    paths = stats_service.generate_charts()
    if paths:
        show_result(True, "Charts saved:")
        for path in paths:
            print(f"  {path}")
    else:
        show_result(False, "No chart data available or chart generation failed.")
    removed = chart_generator.cleanup_old_charts(max_age_days=30)
    if removed:
        print(f"Removed {removed} outdated chart file(s).")
    pause()


def statistics_menu():
    Menu("SYSTEM STATISTICS", [
        Option("Overview (totals, loans, reservations)", overview_flow, "o"),
        Option("Low-stock books (fewer than 3 copies)", low_stock_flow, "l"),
        Option("Circulation frequency ranking", frequency_flow, "f"),
        Option("Generate statistical charts (PNG)", charts_flow, "g"),
    ]).run()


# ---------- Data import / export ----------

def export_users_flow():
    path = ask_valid("Output CSV path (Enter for default): ", _any_path_check, optional=True)
    result = data_service.export_users_csv(path or None)
    show_result(result is not None, f"User data exported to {result}" if result else
                "Export failed. Check the path and permissions.")
    pause()


def export_books_flow():
    path = ask_valid("Output JSON path (Enter for default): ", _any_path_check, optional=True)
    result = data_service.export_books_json(path or None)
    show_result(result is not None, f"Book data exported to {result}" if result else
                "Export failed. Check the path and permissions.")
    pause()


def import_users_flow():
    path = ask_valid("Path to user file (JSON or CSV): ", validator_text_check)
    ok, msg = data_service.import_users(path)
    show_result(ok, msg)
    pause()


def import_books_flow():
    path = ask_valid("Path to book file (JSON or CSV): ", validator_text_check)
    ok, msg = data_service.import_books(path)
    show_result(ok, msg)
    pause()


def validator_text_check(value):
    if not value.strip():
        return False, "A file path is required."
    return True, ""


def data_menu():
    Menu("DATA IMPORT / EXPORT", [
        Option("Export user data (CSV)", export_users_flow, "u"),
        Option("Export book data (JSON)", export_books_flow, "k"),
        Option("Import users (JSON or CSV)", import_users_flow, "i"),
        Option("Import books (JSON or CSV)", import_books_flow, "n"),
    ]).run()


# ---------- Backup and recovery ----------

def create_backup_flow():
    path = backup_manager.create_backup()
    show_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See logs.")
    pause()


def list_backups_flow():
    backups = backup_manager.list_backups()
    print_table(["Backup file"], [[b] for b in backups])
    pause()


def restore_backup_flow():
    backups = backup_manager.list_backups()
    if not backups:
        show_result(False, "No backup files found in data/backup.")
        pause()
        return
    print_table(["#", "Backup file"], [[i, b] for i, b in enumerate(backups, 1)])
    choice = ask_valid("Backup number to restore: ", _backup_number_check(len(backups)))
    selected = backups[int(choice) - 1]
    print("WARNING: restoring replaces the current database (a safety backup is made first).")
    if not confirm("Restore the selected backup?"):
        show_result(False, "Restore cancelled.")
        pause()
        return
    ok = backup_manager.restore_backup(selected)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. See logs.")
    pause()


def _backup_number_check(count):
    def check(value):
        if value.isdigit() and 1 <= int(value) <= count:
            return True, ""
        return False, f"Enter a number between 1 and {count}."
    return check


def backup_menu():
    Menu("BACKUP AND RECOVERY", [
        Option("Create backup now", create_backup_flow, "c"),
        Option("List backups", list_backups_flow, "l"),
        Option("Restore from backup", restore_backup_flow, "r"),
    ]).run()


# ---------- Logs ----------

def view_logs_flow():
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as fh:
            lines = fh.readlines()[-30:]
        print("\n".join(line.rstrip() for line in lines) or "(log is empty)")
    except FileNotFoundError:
        show_result(False, "No log file has been created yet.")
    except PermissionError:
        show_result(False, "Permission denied while reading the log file.")
    except OSError as exc:
        log_error("VIEW_LOG", str(exc))
        show_result(False, "The log file could not be read.")
    pause()


# ---------- Admin main menu ----------

def build_admin_menu():
    return Menu(f"ADMINISTRATOR MENU - {_admin_name()} ({APP_NAME})", [
        Option("User management", user_management_menu, "u"),
        Option("Book management", book_management_menu, "k"),
        Option("Circulation management", circulation_menu, "l"),
        Option("System statistics", statistics_menu, "s"),
        Option("Data import / export", data_menu, "d"),
        Option("Backup and recovery", backup_menu, "p"),
        Option("Regular user functions", run_user_menu, "f"),
        Option("System log viewer", view_logs_flow, "g"),
    ])


def run_admin_menu():
    build_admin_menu().run()
