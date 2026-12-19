"""Administrator menus: user management, circulation, statistics and data tools."""
import os

from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.book_menu import BookMenu
from ui.console import (EXIT, Menu, MenuItem, ask, ask_password, collect, confirm, pause,
                        print_table, report)
from ui.help import HELP_ADMIN
from ui.user_menu import UserFunctionsMenu
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("Contact", "Contact"), ("Created", "Created")]
LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
                ("Overdue", "Overdue")]
QUEUE_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Queue", "Position"),
                 ("StudentId", "Student ID"), ("Name", "Name")]


def _require_admin():
    if not auth_service.is_admin():
        print("  ! Permission denied: administrator privileges are required.")
        pause()
        return False
    return True


def _validate_role(value):
    return (value in ("1", "2"), "Please enter 1 (regular user) or 2 (administrator).")


def _validate_index(count):
    def validate(value):
        ok = value.isdigit() and 1 <= int(value) <= count
        return ok, "Please enter a number from the list."
    return validate


class UserManagementMenu:
    """Administrator user management: list, add, update, delete and change role."""

    def __init__(self):
        self.menu = Menu("USER MANAGEMENT", [
            MenuItem("1", "l", "List all users", self.list_users),
            MenuItem("2", "a", "Add a user", self.add_user),
            MenuItem("3", "u", "Update user information", self.update_user),
            MenuItem("4", "d", "Delete a user", self.delete_user),
            MenuItem("5", "r", "Change user role (permission)", self.change_role),
        ], back_label="Back", help_text="Administrators manage user accounts here.")

    def run(self):
        if not _require_admin():
            return None
        return self.menu.run()

    def list_users(self):
        rows = [{"StudentId": u.student_id, "Name": u.name, "Role": u.role_name,
                 "Contact": u.tel or "-", "Created": u.create_time or "-"}
                for u in user_service.get_all_users()]
        print_table(rows, USER_COLUMNS)
        pause()
        return None

    def add_user(self):
        values = collect([
            ("sid", "New student ID", validator.validate_student_id, False),
            ("name", "Name", validator.validate_name, False),
            ("tel", "Contact (optional)", validator.validate_tel, True),
        ])
        if values is None:
            return None
        password = ask_password("Initial password (6-40 characters)", validator.validate_password)
        if password is None:
            return None
        role = ask("Role: 1 = regular user, 2 = administrator", _validate_role)
        if role is None:
            return None
        report(user_service.admin_create_user(values["sid"], values["name"], password,
                                              values["tel"] or None, is_admin=1 if role == "2" else 0))
        pause()
        return None

    def update_user(self):
        sid = ask("Student ID to update", validator.validate_student_id)
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print("  ! User not found.")
            pause()
            return None
        print(f"  Current: {user.name} | {user.role_name} | contact: {user.tel or '-'}")
        print("  Press Enter to keep a value; type '-' to clear the contact.")
        values = collect([
            ("name", "New name", None, True),
            ("tel", "New contact", None, True),
        ])
        if values is None:
            return None
        new_password = ask_password("New password (leave blank to keep)",
                                    validator.validate_password, optional=True)
        if new_password is None:
            return None
        tel = values["tel"]
        tel_arg = None if tel == "" else ("" if tel == "-" else tel)
        report(user_service.update_user(sid, name=values["name"] or None,
                                        password=new_password or None, tel=tel_arg))
        pause()
        return None

    def delete_user(self):
        sid = ask("Student ID to delete", validator.validate_student_id)
        if sid is None:
            return None
        if sid == auth_service.current_user.student_id:
            print("  ! You cannot delete the account you are logged in with.")
            pause()
            return None
        if not confirm(f"Delete user '{sid}' permanently?"):
            print("  Deletion cancelled.")
            pause()
            return None
        report(user_service.delete_user(sid))
        pause()
        return None

    def change_role(self):
        sid = ask("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        role = ask("New role: 1 = regular user, 2 = administrator", _validate_role)
        if role is None:
            return None
        if sid == auth_service.current_user.student_id and role == "1":
            print("  ! You cannot remove your own administrator privileges.")
            pause()
            return None
        if not confirm(f"Change the role of '{sid}'?"):
            print("  Operation cancelled.")
            pause()
            return None
        report(user_service.set_user_role(sid, role == "2"))
        pause()
        return None


class CirculationMenu:
    """Administrator circulation oversight and borrow/return on behalf of users."""

    def __init__(self):
        self.menu = Menu("CIRCULATION MANAGEMENT", [
            MenuItem("1", "l", "View active loans", self.active_loans),
            MenuItem("2", "o", "View overdue loans", self.overdue_loans),
            MenuItem("3", "v", "View reservation queues", self.queues),
            MenuItem("4", "b", "Borrow a book for a user", self.borrow_for_user),
            MenuItem("5", "r", "Return a book for a user", self.return_for_user),
        ], back_label="Back", help_text="Circulation oversight and on-behalf transactions.")

    def run(self):
        if not _require_admin():
            return None
        return self.menu.run()

    def active_loans(self):
        print_table(borrow_service.get_all_active_loans(), LOAN_COLUMNS)
        pause()
        return None

    def overdue_loans(self):
        print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)
        pause()
        return None

    def queues(self):
        print_table(borrow_service.get_reservation_queue(), QUEUE_COLUMNS)
        pause()
        return None

    def borrow_for_user(self):
        values = collect([
            ("sid", "Student ID", validator.validate_student_id, False),
            ("bid", "Book ID", validator.validate_book_id, False),
        ])
        if values is not None:
            report(borrow_service.borrow_book(values["sid"], values["bid"]))
            pause()
        return None

    def return_for_user(self):
        values = collect([
            ("sid", "Student ID", validator.validate_student_id, False),
            ("bid", "Book ID", validator.validate_book_id, False),
        ])
        if values is not None:
            report(borrow_service.return_book(values["sid"], values["bid"]))
            pause()
        return None


class StatisticsMenu:
    """System statistics, low-stock list, circulation frequency and charts."""

    def __init__(self):
        self.menu = Menu("SYSTEM STATISTICS", [
            MenuItem("1", "s", "Summary (totals, loans, reservations)", self.summary),
            MenuItem("2", "w", "Books with low stock (< 5)", self.low_stock),
            MenuItem("3", "f", "Circulation frequency ranking", self.frequency),
            MenuItem("4", "c", "Generate statistical charts (PNG)", self.charts),
        ], back_label="Back", help_text="Statistics are computed from the database.")

    def run(self):
        if not _require_admin():
            return None
        return self.menu.run()

    def summary(self):
        data = statistics_service.get_summary() or {}
        labels = [("total_books", "Total books"), ("total_copies", "Total copies"),
                  ("total_users", "Total users"), ("active_loans", "Current loans"),
                  ("reservations", "Current reservations")]
        for key, label in labels:
            print(f"  {label:<22}: {data.get(key, 0)}")
        pause()
        return None

    def low_stock(self):
        rows = statistics_service.low_stock_books() or []
        print_table([{"Title": r["BookName"], "BookId": r["BookId"], "Stock": r["NumStorage"]}
                     for r in rows],
                    [("Title", "Book title"), ("BookId", "Book ID"), ("Stock", "Stock")])
        pause()
        return None

    def frequency(self):
        rows = statistics_service.circulation_frequency() or []
        print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"),
                           ("TimesBorrowed", "Times borrowed")])
        pause()
        return None

    def charts(self):
        paths = statistics_service.generate_charts() or []
        if not paths:
            print("  ! No charts were generated (no data or an error occurred).")
        for path in paths:
            print(f"  Chart saved: {path}")
        pause()
        return None


class DataMenu:
    """Backup, restore, and user data import/export."""

    def __init__(self):
        self.menu = Menu("DATA BACKUP, RESTORE AND IMPORT/EXPORT", [
            MenuItem("1", "e", "Export users to CSV", self.export_users),
            MenuItem("2", "i", "Import users (JSON/CSV)", self.import_users),
            MenuItem("3", "b", "Create a backup now", self.backup),
            MenuItem("4", "r", "Restore from a backup", self.restore),
        ], back_label="Back", help_text="Backups are stored in data/backup.")

    def run(self):
        if not _require_admin():
            return None
        return self.menu.run()

    def export_users(self):
        path = import_export_service.export_users_csv()
        print(f"  Users exported to: {path}" if path else "  ! Export failed (see logs).")
        pause()
        return None

    def import_users(self):
        path = ask("Path to a .json or .csv file")
        if path is not None:
            report(import_export_service.import_users(path))
            pause()
        return None

    def backup(self):
        path = backup_service.create_backup()
        print(f"  Backup created: {path}" if path else "  ! Backup failed (see logs).")
        pause()
        return None

    def restore(self):
        backups = backup_service.list_backups()
        if not backups:
            print("  No backup files were found in data/backup.")
            pause()
            return None
        for number, path in enumerate(backups, start=1):
            print(f"  [{number}] {os.path.basename(path)}")
        choice = ask("Backup number to restore", _validate_index(len(backups)))
        if choice is None:
            return None
        if not confirm("Restoring overwrites the current database. Continue?"):
            print("  Restore cancelled.")
            pause()
            return None
        ok = backup_service.restore_backup(backups[int(choice) - 1])
        print("  [OK] Database restored." if ok else "  [ERROR] Restore failed (see logs).")
        pause()
        return None


class AdminMenu:
    """Top-level administrator menu."""

    def __init__(self):
        admin = auth_service.current_user
        self.admin = admin
        self.menu = Menu(f"ADMINISTRATOR MENU - {admin.name if admin else ''}", [
            MenuItem("1", "u", "User management", lambda: UserManagementMenu().run()),
            MenuItem("2", "b", "Book management", lambda: BookMenu(is_admin=True).run()),
            MenuItem("3", "c", "Circulation management", lambda: CirculationMenu().run()),
            MenuItem("4", "s", "System statistics and charts", lambda: StatisticsMenu().run()),
            MenuItem("5", "d", "Data backup, restore and import/export", lambda: DataMenu().run()),
            MenuItem("6", "r", "Regular user functions (borrow/return/query)",
                     lambda: UserFunctionsMenu(admin).run()),
        ], back_label="Logout (return to main menu)", help_text=HELP_ADMIN)

    def run(self):
        if not _require_admin():
            return None
        return self.menu.run()
