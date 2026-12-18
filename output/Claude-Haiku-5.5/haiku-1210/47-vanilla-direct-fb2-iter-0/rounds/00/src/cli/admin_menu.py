"""Administrator menus: user management, circulation, statistics, data management and the admin root."""
import os
from collections import deque

from cli.book_menu import BookManagementMenu, show_book_status
from cli.console import (
    ask_password, ask_text, confirm, ask_int, print_book_details, print_error, print_info,
    print_section, print_success, print_table,
)
from cli.menu import Menu, MenuItem, require_admin
from cli.user_menu import UserMenu
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.circulation_service import circulation_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.validators import validator


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def _role_label(user):
    return "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular"


class UserManagementMenu:
    def __init__(self):
        self.menu = Menu("USER MANAGEMENT", [
            MenuItem(1, "l", "List all users", self.list_users),
            MenuItem(2, "v", "View user details", self.view_user),
            MenuItem(3, "a", "Add a user", self.add_user),
            MenuItem(4, "e", "Update user information", self.update_user),
            MenuItem(5, "p", "Set user permission (role)", self.set_role),
            MenuItem(6, "d", "Delete a user", self.delete_user),
        ], help_topic="admin")

    def run(self):
        if not require_admin():
            return False
        return self.menu.run()

    @staticmethod
    def _validate_new_student_id(raw):
        ok, error = validator.validate_student_id(raw)
        if not ok:
            return ok, error
        if user_service.get_user_by_id(raw) is not None:
            return False, "This student ID is already registered."
        return True, ""

    def list_users(self):
        if not require_admin():
            return
        users = user_service.get_all_users()
        rows = [[u["StudentId"], u["Name"], _role_label(u), u["tel"], u["CreateTime"]] for u in users]
        print_table(["Student ID", "Name", "Role", "Contact", "Created"], rows)
        print_info(f"Total: {len(users)} user(s)")

    def view_user(self):
        if not require_admin():
            return
        student_id = ask_text("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(student_id)
        if user is None:
            print_error(f"No user found with student ID '{student_id}'.")
            return
        circulation = circulation_service.get_user_circulation(student_id)
        print_section("User details")
        print_info(f"  Student ID   : {user['StudentId']}")
        print_info(f"  Name         : {user['Name']}")
        print_info(f"  Role         : {_role_label(user)}")
        print_info(f"  Contact      : {user['tel'] or '-'}")
        print_info(f"  Created      : {user['CreateTime']}")
        print_info(f"  Updated      : {user['UpdateTime']}")
        print_info(f"  Books on loan: {len(circulation['borrowed'])}")
        print_info(f"  Reservations : {len(circulation['reserved'])}")

    def add_user(self):
        if not require_admin():
            return
        print_section("Add a new user")
        student_id = ask_text("Student ID (unique)", self._validate_new_student_id)
        name = ask_text("Name (1-20 characters)", validator.validate_name)
        password = ask_password("Password (6-32 characters)", validator.validate_password, confirm=True)
        tel = ask_text("Contact (optional)", validator.validate_contact, optional=True)
        ok, message = user_service.register_user(student_id, name, password, tel)
        if ok and confirm("Grant administrator privileges to this user?"):
            ok2, message2 = user_service.set_user_role(student_id, True)
            message += f" {message2}"
            ok = ok and ok2
        _report(ok, message)

    def update_user(self):
        if not require_admin():
            return
        student_id = ask_text("Student ID to update", validator.validate_student_id)
        if user_service.get_user_by_id(student_id) is None:
            print_error(f"No user found with student ID '{student_id}'.")
            return
        print_info("Press Enter to keep the current value of a field.")
        name = ask_text("New name", validator.validate_name, optional=True)
        password = ask_password("New password", validator.validate_password, optional=True)
        tel = ask_text("New contact", validator.validate_contact, optional=True)
        if password is not None and password != "":
            confirm_again = ask_password("Confirm new password", validator.validate_password)
            if confirm_again != password:
                print_error("Passwords do not match. No changes were made.")
                return
        ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
        _report(ok, message)

    def set_role(self):
        if not require_admin():
            return
        student_id = ask_text("Student ID", validator.validate_student_id)
        if user_service.get_user_by_id(student_id) is None:
            print_error(f"No user found with student ID '{student_id}'.")
            return
        make_admin = confirm("Grant administrator privileges? (n = regular user)")
        ok, message = user_service.set_user_role(student_id, make_admin)
        _report(ok, message)

    def delete_user(self):
        if not require_admin():
            return
        student_id = ask_text("Student ID to delete", validator.validate_student_id)
        if auth_service.current_user and auth_service.current_user["StudentId"] == student_id:
            print_error("You cannot delete the account that is currently logged in.")
            return
        user = user_service.get_user_by_id(student_id)
        if user is None:
            print_error(f"No user found with student ID '{student_id}'.")
            return
        print_info(f"  User: {user['Name']} ({user['StudentId']}), role: {_role_label(user)}")
        if not confirm(f"Are you sure you want to delete user '{student_id}'? This cannot be undone"):
            print_info("Deletion cancelled.")
            return
        ok, message = user_service.delete_user(student_id)
        _report(ok, message)


class CirculationManagementMenu:
    def __init__(self):
        self.menu = Menu("CIRCULATION MANAGEMENT", [
            MenuItem(1, "l", "View all active loans", self.active_loans),
            MenuItem(2, "o", "View overdue loans", self.overdue_loans),
            MenuItem(3, "n", "View all reservation queues", self.reservations),
            MenuItem(4, "t", "Book status & reservation queue", show_book_status),
        ], help_topic="circulation")

    def run(self):
        if not require_admin():
            return False
        return self.menu.run()

    @staticmethod
    def _loan_rows(loans):
        return [[r["StudentId"], r["UserName"], r["BookId"], r["BookName"], r["BorrowTime"],
                 r["DueDate"], "OVERDUE" if r["Overdue"] else "On time"] for r in loans]

    def active_loans(self):
        if not require_admin():
            return
        loans = circulation_service.get_active_loans()
        print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due date", "Status"],
                    self._loan_rows(loans))
        print_info(f"Total active loans: {len(loans)}")

    def overdue_loans(self):
        if not require_admin():
            return
        loans = circulation_service.get_overdue_loans()
        print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due date", "Status"],
                    self._loan_rows(loans))
        print_info(f"Overdue loans: {len(loans)}")

    def reservations(self):
        if not require_admin():
            return
        rows = circulation_service.get_all_reservations()
        table = [[r["BookId"], r["BookName"], r["BookingState"], r["StudentId"], r["UserName"],
                  r["BorrowTime"]] for r in rows]
        print_table(["Book ID", "Title", "Queue #", "Student ID", "Name", "Requested"], table)


class StatisticsMenu:
    def __init__(self):
        self.menu = Menu("SYSTEM STATISTICS", [
            MenuItem(1, "s", "System summary", self.summary),
            MenuItem(2, "l", "Low-stock books (fewer than 3 copies)", self.low_stock),
            MenuItem(3, "f", "Circulation frequency ranking", self.frequency),
            MenuItem(4, "c", "Generate statistical charts (PNG)", self.charts),
        ], help_topic="statistics")

    def run(self):
        if not require_admin():
            return False
        return self.menu.run()

    def summary(self):
        if not require_admin():
            return
        data = statistics_service.get_summary()
        print_section("System summary")
        print_info(f"  Total book titles   : {data['total_books']}")
        print_info(f"  Total book copies   : {data['total_copies']}")
        print_info(f"  Copies available    : {data['available_copies']}")
        print_info(f"  Total users         : {data['total_users']}")
        print_info(f"  Current loans       : {data['active_loans']}")
        print_info(f"  Current reservations: {data['reservations']}")

    def low_stock(self):
        if not require_admin():
            return
        rows = statistics_service.get_low_stock_books()
        print_table(["Book ID", "Title", "Stock"], [[r["BookId"], r["BookName"], r["NumStorage"]] for r in rows])
        print_info(f"Books with insufficient stock: {len(rows)}")

    def frequency(self):
        if not require_admin():
            return
        rows = statistics_service.get_circulation_frequency()
        table = [[index, r["BookId"], r["BookName"], r["Frequency"]] for index, r in enumerate(rows, start=1)]
        print_table(["Rank", "Book ID", "Title", "Circulations"], table)

    def charts(self):
        if not require_admin():
            return
        paths = statistics_service.generate_charts()
        if not paths:
            print_error("No charts were generated (no data, or matplotlib is unavailable).")
            return
        for path in paths:
            print_success(f"Chart saved: {path}")


class DataManagementMenu:
    def __init__(self):
        self.menu = Menu("DATA IMPORT/EXPORT & BACKUP", [
            MenuItem(1, "u", "Export users (CSV or JSON)", self.export_users),
            MenuItem(2, "b", "Export books (JSON or CSV)", self.export_books),
            MenuItem(3, "i", "Import users (JSON or CSV)", self.import_users),
            MenuItem(4, "k", "Import books (JSON or CSV)", self.import_books),
            MenuItem(5, "a", "Back up database now", self.backup),
            MenuItem(6, "r", "Restore database from backup", self.restore),
            MenuItem(7, "g", "View system log (last 20 lines)", self.view_log),
        ], help_topic="data")

    def run(self):
        if not require_admin():
            return False
        return self.menu.run()

    @staticmethod
    def _ask_path(prompt, default):
        raw = ask_text(f"{prompt} [default: {default}]", optional=True)
        return raw or default

    @staticmethod
    def _ask_import_path():
        return ask_text("File to import (.json or .csv)", lambda v: (bool(v), "A file path is required."))

    def export_users(self):
        if not require_admin():
            return
        path = self._ask_path("Export file path", os.path.join(FILE_PATHS["export_dir"], "users.csv"))
        ok, message = data_io_service.export_users(path)
        _report(ok, message)

    def export_books(self):
        if not require_admin():
            return
        path = self._ask_path("Export file path", os.path.join(FILE_PATHS["export_dir"], "books.json"))
        ok, message = data_io_service.export_books(path)
        _report(ok, message)

    def import_users(self):
        if not require_admin():
            return
        path = self._ask_import_path()
        ok, message = data_io_service.import_users(path)
        _report(ok, message)

    def import_books(self):
        if not require_admin():
            return
        path = self._ask_import_path()
        ok, message = data_io_service.import_books(path)
        _report(ok, message)

    def backup(self):
        if not require_admin():
            return
        path = backup_service.backup_database()
        if path:
            print_success(f"Backup created: {path}")
        else:
            print_error("Backup failed. Check the log for details.")

    def restore(self):
        if not require_admin():
            return
        backups = backup_service.list_backups()
        if not backups:
            print_info("No backup files found in " + FILE_PATHS["backup_dir"])
            return
        print_section("Available backups (newest first)")
        for index, path in enumerate(backups, start=1):
            print_info(f"  {index}. {os.path.basename(path)}")
        choice = ask_int("Backup number to restore", 1, len(backups))
        print_info("Warning: restoring replaces all current data. A safety backup is made first.")
        if not confirm("Are you sure you want to restore this backup?"):
            print_info("Restore cancelled.")
            return
        ok = backup_service.restore_database(backups[choice - 1])
        if ok:
            print_success("Database restored successfully.")
        else:
            print_error("Restore failed. The backup may be invalid. See the log for details.")

    def view_log(self):
        if not require_admin():
            return
        try:
            with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
                lines = deque(handle, maxlen=20)
        except FileNotFoundError:
            print_info("No log file exists yet.")
            return
        except PermissionError:
            print_error("Permission denied when reading the log file.")
            return
        except OSError:
            print_error("The log file could not be read.")
            return
        print_section("Recent system log entries")
        for line in lines:
            print_info(line.rstrip())


class AdminMenu:
    def __init__(self):
        self.menu = Menu("ADMINISTRATOR MENU", [
            MenuItem(1, "u", "User management", UserManagementMenu().run),
            MenuItem(2, "b", "Book management", BookManagementMenu().run),
            MenuItem(3, "c", "Circulation management", CirculationManagementMenu().run),
            MenuItem(4, "s", "System statistics", StatisticsMenu().run),
            MenuItem(5, "d", "Data import/export & backup", DataManagementMenu().run),
            MenuItem(6, "r", "Regular user functions",
                     lambda: UserMenu(back_label="Back to administrator menu").run()),
            MenuItem(7, "o", "Logout", self.logout),
        ], back_label="Back to main menu (logs out)", help_topic="admin")

    def run(self):
        if not require_admin():
            return False
        return self.menu.run()

    @staticmethod
    def logout():
        auth_service.logout()
        print_success("You have been logged out.")
        return True
