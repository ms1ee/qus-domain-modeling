"""Administrator menu: user management, circulation management, statistics and data management."""
import os

from cli.actions import print_books
from cli.book_menu import BookMenu
from cli.io_utils import Menu, MenuItem, ask, ask_secret, ask_update, confirm, print_table
from cli.user_menu import UserMenu
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.logger import log_error
from utils.validators import validator


def _admin_only(func):
    def wrapper():
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            return
        func()
    return wrapper


def _report(result):
    ok, message = result
    print(("[OK] " if ok else "[ERROR] ") + message)


# ----- user management ------------------------------------------------------
@_admin_only
def list_users():
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, u.role, u.tel or "-", u.create_time or "-"] for u in users],
    )


@_admin_only
def create_user_flow():
    sid = ask("Student ID", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_secret("Initial password", validator.validate_password)
    tel = ask("Contact (optional)", validator.validate_contact, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(("[OK] " if ok else "[ERROR] ") + message)
    if ok and confirm("Grant administrator privileges to this user?"):
        _report(user_service.set_privilege(sid, True))


@_admin_only
def view_user_flow():
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"Student ID : {user.student_id}\nName       : {user.name}\nRole       : {user.role}\n"
          f"Contact    : {user.tel or '-'}\nCreated    : {user.create_time or '-'}\nUpdated    : {user.update_time or '-'}")


@_admin_only
def update_user_flow():
    sid = ask("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    name = ask_update("New name", validator.validate_name)
    password = None
    new_password = ask_secret("New password (Enter keeps current)", validator.validate_password, optional=True)
    if new_password:
        password = new_password
    tel = ask_update("New contact", validator.validate_contact)
    _report(user_service.update_user(sid, name=name, password=password, tel=tel))


@_admin_only
def delete_user_flow():
    sid = ask("Student ID to delete", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print("User not found.")
        return
    if not confirm(f"Permanently delete user '{sid}'? This cannot be undone."):
        print("Deletion cancelled.")
        return
    _report(user_service.delete_user(sid))


@_admin_only
def change_privilege_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if auth_service.current_user and sid == auth_service.current_user.student_id:
        print("Error: you cannot change your own privilege level.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    target = not bool(user.is_admin)
    label = "administrator" if target else "regular user"
    if not confirm(f"Change the role of '{sid}' to {label}?"):
        print("Change cancelled.")
        return
    _report(user_service.set_privilege(sid, target))


class _UserManagementMenu:
    def run(self):
        Menu(
            "User Management",
            [
                MenuItem("1", "List all users", list_users, "l"),
                MenuItem("2", "Create a user", create_user_flow, "c"),
                MenuItem("3", "View user details", view_user_flow, "v"),
                MenuItem("4", "Update user information", update_user_flow, "e"),
                MenuItem("5", "Delete a user", delete_user_flow, "d"),
                MenuItem("6", "Change user privilege level", change_privilege_flow, "p"),
            ],
        ).run()


# ----- circulation management -----------------------------------------------
@_admin_only
def active_loans():
    loans = borrow_service.get_all_active_loans()
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Overdue"],
        [[l["StudentId"], l["Name"], l["BookId"], l["BookName"], l["BorrowTime"],
          l["due_date"], "YES" if l["overdue"] else "no"] for l in loans],
    )


@_admin_only
def reservation_queue():
    queue = borrow_service.get_reservation_queue()
    print_table(
        ["Book ID", "Title", "Queue #", "Student ID", "Name"],
        [[q["BookId"], q["BookName"], q["BookingState"], q["StudentId"], q["Name"]] for q in queue],
    )


@_admin_only
def cancel_reservation_flow():
    sid = ask("Student ID of the reservation", validator.validate_student_id)
    bid = ask("Book ID", validator.validate_book_id)
    _report(borrow_service.cancel_reservation(sid, bid))


class _CirculationMenu:
    def run(self):
        Menu(
            "Circulation Management",
            [
                MenuItem("1", "View active loans", active_loans, "l"),
                MenuItem("2", "View reservation queue", reservation_queue, "q"),
                MenuItem("3", "Cancel a reservation", cancel_reservation_flow, "x"),
            ],
        ).run()


# ----- statistics -----------------------------------------------------------
@_admin_only
def overview_stats():
    data = stats_service.get_overview()
    print(f"Total books        : {data['total_books']}")
    print(f"Total copies       : {data['total_copies']}")
    print(f"Total users        : {data['total_users']}")
    print(f"Current loans      : {data['active_loans']}")
    print(f"Reservations       : {data['reservations']}")


@_admin_only
def low_stock_stats():
    rows = stats_service.get_low_stock_books()
    print_table(["Title", "Book ID", "Current stock"],
                [[r["BookName"], r["BookId"], r["NumStorage"]] for r in rows])


@_admin_only
def frequency_stats():
    rows = stats_service.get_circulation_frequency()
    print_table(["Book ID", "Title", "Circulation count"],
                [[r["BookId"], r["BookName"], r["times"]] for r in rows])


@_admin_only
def generate_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print("No charts were generated (no data or matplotlib unavailable).")
    for path in paths:
        print(f"Chart saved: {path}")


@_admin_only
def cleanup_charts():
    removed = chart_generator.cleanup_old_charts(days=30)
    print(f"Removed {removed} chart file(s) older than 30 days.")


class _StatisticsMenu:
    def run(self):
        Menu(
            "System Statistics",
            [
                MenuItem("1", "Overview (books, users, loans, reservations)", overview_stats, "o"),
                MenuItem("2", "Low-stock books (fewer than 3 copies)", low_stock_stats, "w"),
                MenuItem("3", "Circulation frequency ranking", frequency_stats, "r"),
                MenuItem("4", "Generate statistical charts (PNG)", generate_charts, "g"),
                MenuItem("5", "Clean up old chart files", cleanup_charts, "c"),
            ],
        ).run()


# ----- data management ------------------------------------------------------
@_admin_only
def export_users_flow():
    default_path = os.path.join(FILE_PATHS["export_dir"], "users.csv")
    path = ask(f"Export path (.csv or .json, Enter for {default_path})", optional=True) or default_path
    _report(user_service.export_users(path))


@_admin_only
def import_users_flow():
    path = ask("Path to a JSON or CSV user file", validator.validate_contact)
    _report(user_service.import_users(path))


@_admin_only
def backup_now():
    path = backup_manager.backup_database()
    if path:
        print(f"[OK] Backup created: {path}")
    else:
        print("[ERROR] Backup failed. See messages and logs.")


@_admin_only
def restore_backup_flow():
    backups = backup_manager.list_backups()
    if backups:
        for index, path in enumerate(backups, 1):
            print(f"  [{index}] {os.path.basename(path)}")
    else:
        print("No backups found in data/backup.")
    choice = ask("Enter a backup number or a full path to a backup file")
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice
    if not confirm("Restore the database from this backup? Current data will be replaced "
                   "(a safety backup is made first)."):
        print("Restore cancelled.")
        return
    if backup_manager.restore_database(path):
        print("[OK] Database restored successfully.")
    else:
        print("[ERROR] Restore failed. See messages above and the log file.")


@_admin_only
def view_logs():
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
    except FileNotFoundError:
        print("No log file found yet.")
        return
    except PermissionError:
        print("Permission denied when reading the log file.")
        return
    except OSError as exc:
        log_error("VIEW_LOGS", str(exc))
        print("The log file could not be read.")
        return
    print("\n--- Last 20 log entries ---")
    for line in lines:
        print(line.rstrip())


class _DataMenu:
    def run(self):
        Menu(
            "Data Management",
            [
                MenuItem("1", "Export user data (CSV)", export_users_flow, "u"),
                MenuItem("2", "Export book data (JSON)", lambda: _export_books(), "k"),
                MenuItem("3", "Import user data (JSON/CSV)", import_users_flow, "m"),
                MenuItem("4", "Import book data (JSON/CSV)", lambda: _import_books(), "i"),
                MenuItem("5", "Backup database now", backup_now, "b2"),
                MenuItem("6", "Restore database from backup", restore_backup_flow, "r"),
                MenuItem("7", "View system log", view_logs, "l"),
            ],
        ).run()


def _export_books():
    from cli.book_menu import export_books_flow

    export_books_flow()


def _import_books():
    from cli.book_menu import import_books_flow

    import_books_flow()


class AdminMenu:
    def run(self):
        if not auth_service.is_admin():
            print("Permission denied: administrator privileges are required.")
            return
        user = auth_service.current_user
        Menu(
            f"Administrator Menu - {user.name} ({user.student_id})",
            [
                MenuItem("1", "User management", lambda: _UserManagementMenu().run(), "u"),
                MenuItem("2", "Book management", lambda: BookMenu().run(), "k"),
                MenuItem("3", "Circulation management", lambda: _CirculationMenu().run(), "c"),
                MenuItem("4", "System statistics", lambda: _StatisticsMenu().run(), "t"),
                MenuItem("5", "Data management (import/export/backup/logs)", lambda: _DataMenu().run(), "d"),
                MenuItem("6", "Regular user functions", lambda: UserMenu().run(), "p"),
            ],
            allow_back=True,
            back_label="Logout (back to main menu)",
        ).run()
