"""Administrator menus: user management, circulation, statistics and data management."""

import os

from cli import console
from cli.book_menu import BookMenu
from cli.help_text import run_help_menu, show_function_help
from cli.user_menu import UserMenu
from config.settings import DATA_DIR, EXPORT_DIR
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.validators import validator


def _require_admin():
    if not auth_service.is_admin():
        console.print_message(False, "Permission denied: administrator rights are required.")
        return False
    return True


def _ask_student_id(prompt="Student ID"):
    return console.ask_validated(prompt, validator.validate_student_id)


class AdminMenu:
    def __init__(self, admin):
        self.admin = admin

    def run(self):
        if not _require_admin():
            return
        console.run_menu(
            f"Administrator Menu - {self.admin.name}",
            [
                ("1", "User management"),
                ("2", "Book management"),
                ("3", "Circulation management"),
                ("4", "System statistics"),
                ("5", "Data management (backup / import / export)"),
                ("6", "Regular user functions"),
                ("7", "Help"),
            ],
            {
                "1": lambda: UserManagementMenu().run(),
                "2": lambda: BookMenu().run(),
                "3": lambda: CirculationMenu().run(),
                "4": lambda: StatisticsMenu().run(),
                "5": lambda: DataMenu().run(),
                "6": lambda: UserMenu(self.admin).run(),
                "7": run_help_menu,
            },
            help_callback=run_help_menu,
        )


class UserManagementMenu:
    def run(self):
        if not _require_admin():
            return
        console.run_menu(
            "User Management",
            [
                ("1", "List all users"),
                ("2", "View user details"),
                ("3", "Add a user"),
                ("4", "Update user information"),
                ("5", "Delete a user"),
                ("6", "Change user role (permission)"),
            ],
            {
                "1": self.list_users,
                "2": self.view_user,
                "3": self.add_user,
                "4": self.update_user,
                "5": self.delete_user,
                "6": self.change_role,
            },
            help_callback=show_function_help,
        )

    def list_users(self):
        users = user_service.get_all_users()
        console.print_subtitle(f"{len(users)} user(s)")
        console.print_table(
            ["Student ID", "Name", "Role", "Contact", "Created"],
            [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"] for u in users],
        )
        console.pause()

    def view_user(self):
        user = user_service.get_user_by_id(_ask_student_id())
        if user is None:
            console.print_message(False, "User not found.")
            return
        print(f"  Student ID : {user.student_id}")
        print(f"  Name       : {user.name}")
        print(f"  Role       : {user.role_name}")
        print(f"  Contact    : {user.tel or '-'}")
        print(f"  Created    : {user.create_time or '-'}")
        print(f"  Updated    : {user.update_time or '-'}")
        console.pause()

    def add_user(self):
        sid = _ask_student_id()
        name = console.ask_validated("Name (max 20 characters)", validator.validate_name)
        password = console.ask_password("Initial password (6-40 characters)", validator.validate_password)
        tel = console.ask_validated("Contact (optional)", validator.validate_tel, required=False)
        flag = console.ask_validated("Administrator? (1 = administrator, 0 = regular user)",
                                     validator.validate_admin_flag)
        ok, message = user_service.create_user(sid, name, password, tel, int(flag))
        console.print_message(ok, message)

    def update_user(self):
        sid = _ask_student_id()
        if user_service.get_user_by_id(sid) is None:
            console.print_message(False, "User not found.")
            return
        print("  Leave a field empty to keep its current value.")
        name = console.ask_validated("New name", validator.validate_name, required=False)
        password = console.ask_password("New password (Enter to keep)", validator.validate_password,
                                        allow_empty=True)
        tel = console.ask_validated("New contact", validator.validate_tel, required=False)
        ok, message = user_service.update_user(sid, name=name, password=password, tel=tel)
        console.print_message(ok, message)

    def delete_user(self):
        sid = _ask_student_id()
        user = user_service.get_user_by_id(sid)
        if user is None:
            console.print_message(False, "User not found.")
            return
        if not console.confirm(f"Delete user {user.name} ({sid}) and their past records?"):
            console.print_message(False, "Deletion cancelled.")
            return
        ok, message = user_service.delete_user(sid)
        console.print_message(ok, message)

    def change_role(self):
        sid = _ask_student_id()
        flag = console.ask_validated("New role (1 = administrator, 0 = regular user)",
                                     validator.validate_admin_flag)
        ok, message = user_service.set_user_role(sid, flag == "1")
        console.print_message(ok, message)


class CirculationMenu:
    def run(self):
        if not _require_admin():
            return
        console.run_menu(
            "Circulation Management",
            [
                ("1", "Active loans"),
                ("2", "Overdue loans"),
                ("3", "Reservation queue"),
                ("4", "Process a return"),
                ("5", "Cancel a reservation"),
            ],
            {
                "1": self.active_loans,
                "2": self.overdue_loans,
                "3": self.reservations,
                "4": self.process_return,
                "5": self.cancel_reservation,
            },
            help_callback=show_function_help,
        )

    def _print_loans(self, loans):
        console.print_subtitle(f"{len(loans)} loan(s)")
        console.print_table(
            ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due date", "Status"],
            [[l["StudentId"], l["student_name"], l["BookId"], l["title"], l["BorrowTime"],
              l["due_date"], "OVERDUE" if l["overdue"] else "On loan"] for l in loans],
        )
        console.pause()

    def active_loans(self):
        self._print_loans(borrow_service.list_active_loans())

    def overdue_loans(self):
        self._print_loans(borrow_service.list_overdue_loans())

    def reservations(self):
        queue = borrow_service.list_reservations()
        console.print_subtitle(f"{len(queue)} reservation(s)")
        console.print_table(
            ["Book ID", "Title", "Queue", "Student ID", "Name", "Requested"],
            [[r["BookId"], r["title"], r["queue_number"], r["StudentId"], r["student_name"], r["requested"]]
             for r in queue],
        )
        console.pause()

    def process_return(self):
        sid = _ask_student_id()
        bid = console.ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.return_book(sid, bid)
        console.print_message(ok, message)

    def cancel_reservation(self):
        sid = _ask_student_id()
        bid = console.ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.cancel_reservation(sid, bid)
        console.print_message(ok, message)


class StatisticsMenu:
    def run(self):
        if not _require_admin():
            return
        console.run_menu(
            "System Statistics",
            [
                ("1", "Overview (totals, loans, reservations)"),
                ("2", "Books with insufficient stock"),
                ("3", "Circulation frequency ranking"),
                ("4", "Generate statistical charts (PNG)"),
                ("5", "Clear outdated chart files"),
            ],
            {
                "1": self.overview,
                "2": self.low_stock,
                "3": self.frequency,
                "4": self.charts,
                "5": self.clear_charts,
            },
            help_callback=show_function_help,
        )

    def overview(self):
        s = stats_service.get_summary()
        console.print_subtitle("Overview")
        print(f"  Total book titles   : {s['total_books']}")
        print(f"  Total copies        : {s['total_copies']}")
        print(f"  Total users         : {s['total_users']}")
        print(f"  Current loans       : {s['active_loans']}")
        print(f"  Overdue loans       : {s['overdue_loans']}")
        print(f"  Current reservations: {s['reservations']}")
        print(f"  Low-stock books     : {s['low_stock_count']}")
        console.pause()

    def low_stock(self):
        books = stats_service.get_low_stock_books()
        console.print_subtitle("Books with stock below 5")
        console.print_table(
            ["Book ID", "Title", "Stock quantity", "Available now"],
            [[b["book_id"], b["title"], b["stock"], b["available"]] for b in books],
        )
        console.pause()

    def frequency(self):
        rows = stats_service.get_circulation_frequency()
        console.print_subtitle("Circulation frequency (highest first)")
        console.print_table(
            ["Rank", "Book ID", "Title", "Times borrowed"],
            [[i, r["book_id"], r["title"], r["times"]] for i, r in enumerate(rows, start=1)],
        )
        console.pause()

    def charts(self):
        paths = stats_service.generate_charts()
        if not paths:
            console.print_message(False, "No chart data is available yet.")
            return
        for path in paths:
            console.print_message(True, f"Chart saved: {path}")
        console.pause()

    def clear_charts(self):
        removed = stats_service.clear_old_charts()
        console.print_message(True, f"Removed {removed} outdated chart file(s).")


class DataMenu:
    def run(self):
        if not _require_admin():
            return
        console.run_menu(
            "Data Management",
            [
                ("1", "Back up the database now"),
                ("2", "List backup files"),
                ("3", "Restore database from backup"),
                ("4", "Export users (CSV or JSON)"),
                ("5", "Export books (CSV or JSON)"),
                ("6", "Import users (JSON or CSV)"),
                ("7", "Import books (JSON or CSV)"),
                ("8", "Start periodic automatic backups"),
            ],
            {
                "1": self.backup_now,
                "2": self.list_backups,
                "3": self.restore,
                "4": self.export_users,
                "5": self.export_books,
                "6": self.import_users,
                "7": self.import_books,
                "8": self.start_auto_backup,
            },
            help_callback=show_function_help,
        )

    def backup_now(self):
        path = backup_service.create_backup()
        if path:
            console.print_message(True, f"Backup created: {path}")
        else:
            console.print_message(False, "Backup failed. See logs/system.log for details.")

    def list_backups(self):
        backups = backup_service.list_backups()
        console.print_table(["Backup file"], [[os.path.basename(p)] for p in backups])
        console.pause()

    def restore(self):
        backups = backup_service.list_backups()
        if not backups:
            console.print_message(False, "No backup files were found.")
            return
        path = console.ask_text("Backup file path", default=backups[-1])
        if not console.confirm("Restore from this backup? Current data will be replaced "
                               "(a safety backup is created first)."):
            console.print_message(False, "Restore cancelled.")
            return
        ok = backup_service.restore_backup(path)
        console.print_message(ok, "Database restored from backup." if ok
                              else "Restore failed. Check the file and logs/system.log.")

    def export_users(self):
        path = console.ask_text("Export file path (.csv or .json)", default=os.path.join(EXPORT_DIR, "users.csv"))
        ok, message = data_io_service.export_users(path)
        console.print_message(ok, message)

    def export_books(self):
        path = console.ask_text("Export file path (.csv or .json)", default=os.path.join(EXPORT_DIR, "books.json"))
        ok, message = data_io_service.export_books(path)
        console.print_message(ok, message)

    def import_users(self):
        path = console.ask_text("Import file path (.json or .csv)", default=os.path.join(DATA_DIR, "sample_data.json"))
        ok, message = data_io_service.import_users(path)
        console.print_message(ok, message)

    def import_books(self):
        path = console.ask_text("Import file path (.json or .csv)", default=os.path.join(DATA_DIR, "sample_data.json"))
        ok, message = data_io_service.import_books(path)
        console.print_message(ok, message)

    def start_auto_backup(self):
        from config.settings import AUTO_BACKUP_INTERVAL_HOURS

        if backup_service.start_auto_backup(AUTO_BACKUP_INTERVAL_HOURS):
            console.print_message(True, f"Automatic backups started (every {AUTO_BACKUP_INTERVAL_HOURS} hours).")
        else:
            console.print_message(False, "Automatic backups are already running.")
