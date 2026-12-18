"""Administrator menus: users, books, circulation, statistics, data and backups."""
from dataclasses import asdict

from cli.book_views import BOOK_COLUMNS, print_book_detail, print_books, search_books_interactive, show_book_status
from cli.console import (
    CANCEL_TOKEN,
    ask,
    ask_field,
    ask_new_password,
    ask_secret_field,
    confirm,
    pause,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    report,
)
from cli.help_menu import show_help
from cli.menu import Menu, MenuItem
from cli.user_menu import UserMenu
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator

USER_COLUMNS = [
    ("student_id", "Student ID"),
    ("name", "Name"),
    ("role", "Role"),
    ("tel", "Contact"),
    ("create_time", "Created"),
]
LOAN_COLUMNS = [
    ("LoanId", "Loan"),
    ("StudentId", "Student ID"),
    ("StudentName", "Name"),
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BorrowTime", "Borrowed"),
    ("ReturnTime", "Returned"),
]
QUEUE_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("BookingState", "Queue #"),
    ("StudentId", "Student ID"),
    ("StudentName", "Name"),
]
STOCK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock"), ("NumCanBorrow", "Available")]
FREQUENCY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated")]


def _user_rows(users):
    return [
        {
            "student_id": u.student_id,
            "name": u.name,
            "role": "Administrator" if u.is_admin else "Regular",
            "tel": u.tel or "",
            "create_time": u.create_time or "",
        }
        for u in users
    ]


def _current_id():
    user = auth_service.current_user
    return user.student_id if user else None


class UserManagementMenu:
    def __init__(self):
        self.menu = Menu(
            "USER MANAGEMENT",
            [
                MenuItem("1", "a", "Add user account", self.add_user),
                MenuItem("2", "l", "List all users", self.list_users),
                MenuItem("3", "v", "View user details", self.view_user),
                MenuItem("4", "e", "Update user information", self.update_user),
                MenuItem("5", "d", "Delete user account", self.delete_user),
                MenuItem("6", "p", "Set user privilege level", self.set_privilege),
            ],
            exit_shortcut="b",
        )

    def run(self):
        self.menu.run()

    def add_user(self):
        print_header("Add User Account")
        sid = ask_field("Student ID (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return
        name = ask_field("Name", validator.validate_name)
        if name is None:
            return
        password = ask_new_password()
        if password is None:
            return
        tel = ask_field("Contact (optional)", validator.validate_tel, optional=True)
        if tel is None:
            return
        is_admin = confirm("Grant administrator privileges?")
        ok, message = user_service.add_user(sid, name, password, tel or None, 1 if is_admin else 0)
        report(ok, message)
        pause()

    def list_users(self):
        print_header("All Users")
        print_table(_user_rows(user_service.get_all_users()), USER_COLUMNS)
        pause()

    def view_user(self):
        print_header("User Details")
        sid = ask_field("Student ID (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
        else:
            print(f"  Student ID : {user.student_id}")
            print(f"  Name       : {user.name}")
            print(f"  Role       : {'Administrator' if user.is_admin else 'Regular user'}")
            print(f"  Contact    : {user.tel or '-'}")
            print(f"  Created    : {user.create_time or '-'}")
            print(f"  Updated    : {user.update_time or '-'}")
        pause()

    def update_user(self):
        print_header("Update User")
        sid = ask_field("Student ID to update (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return
        if user_service.get_user_by_id(sid) is None:
            print_error("User not found.")
            pause()
            return
        name = ask_field("New name (Enter to keep)", validator.validate_name, optional=True)
        if name is None:
            return
        password = ask_secret_field("New password (Enter to keep)", validator.validate_password, optional=True)
        if password is None:
            return
        tel = ask_field("New contact (Enter to keep)", validator.validate_tel, optional=True)
        if tel is None:
            return
        ok, message = user_service.update_user(
            sid, name=name or None, password=password or None, tel=tel or None
        )
        report(ok, message)
        pause()

    def delete_user(self):
        print_header("Delete User")
        sid = ask_field("Student ID to delete (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            pause()
            return
        if sid == _current_id():
            print_error("You cannot delete the account you are logged in with.")
            pause()
            return
        if not confirm(f"Permanently delete account '{user.name}' ({sid}) and its history?"):
            print_info("Deletion cancelled.")
            pause()
            return
        ok, message = user_service.delete_user(sid)
        report(ok, message)
        pause()

    def set_privilege(self):
        print_header("Set Privilege Level")
        sid = ask_field("Student ID (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            pause()
            return
        if sid == _current_id():
            print_error("You cannot change your own privilege level.")
            pause()
            return
        print_info(f"Current level: {'Administrator' if user.is_admin else 'Regular user'}")
        choice = ask("New level - 1: Administrator, 0: Regular user (/back to cancel): ").strip()
        if choice.lower() == CANCEL_TOKEN:
            return
        if choice not in ("0", "1"):
            print_error("Please enter 1 or 0.")
            pause()
            return
        if not confirm("Apply this privilege change?"):
            print_info("Change cancelled.")
            pause()
            return
        ok, message = user_service.set_permission(sid, choice == "1")
        report(ok, message)
        pause()


class BookManagementMenu:
    def __init__(self):
        self.menu = Menu(
            "BOOK MANAGEMENT",
            [
                MenuItem("1", "a", "Add a book", self.add_book),
                MenuItem("2", "l", "List all books", self.list_books),
                MenuItem("3", "s", "Search books", search_books_interactive),
                MenuItem("4", "u", "Update book information", self.update_book),
                MenuItem("5", "d", "Delete a book", self.delete_book),
                MenuItem("6", "i", "Book status and circulation", show_book_status),
            ],
            exit_shortcut="b",
        )

    def run(self):
        self.menu.run()

    def add_book(self):
        print_header("Add a Book")
        title = ask_field("Title (1-30 characters)", validator.validate_book_name)
        if title is None:
            return
        book_id = ask_field("Book ID (letters, digits, hyphens)", validator.validate_book_id)
        if book_id is None:
            return
        author = ask_field("Author (1-20 characters)", validator.validate_author)
        if author is None:
            return
        category = ask_field("Category (optional, max 10)", validator.validate_category, optional=True)
        if category is None:
            return
        publisher = ask_field("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
        if publisher is None:
            return
        publish_time = ask_field("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
        if publish_time is None:
            return
        stock = ask_field("Stock quantity (non-negative integer)", validator.validate_non_negative_int)
        if stock is None:
            return
        ok, message = book_service.add_book(
            title, book_id, author, category or None, publisher or None, publish_time or None, stock
        )
        report(ok, message)
        pause()

    def list_books(self):
        print_header("All Books")
        print_books(book_service.get_all_books())
        pause()

    def update_book(self):
        print_header("Update Book")
        book_id = ask_field("Book ID to update (/back to cancel)", validator.validate_book_id)
        if book_id is None:
            return
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            pause()
            return
        print_book_detail(book)
        print_info("Press Enter to keep the current value.")
        title = ask_field("New title", validator.validate_book_name, optional=True)
        if title is None:
            return
        author = ask_field("New author", validator.validate_author, optional=True)
        if author is None:
            return
        category = ask_field("New category", validator.validate_category, optional=True)
        if category is None:
            return
        publisher = ask_field("New publisher", validator.validate_publisher, optional=True)
        if publisher is None:
            return
        publish_time = ask_field("New publication date", validator.validate_date, optional=True)
        if publish_time is None:
            return
        stock = ask_field("New stock quantity", validator.validate_non_negative_int, optional=True)
        if stock is None:
            return
        changes = {}
        if title:
            changes["book_name"] = title
        if author:
            changes["auth"] = author
        if category:
            changes["category"] = category
        if publisher:
            changes["publisher"] = publisher
        if publish_time:
            changes["publish_time"] = publish_time
        if stock:
            changes["num_storage"] = stock
        if not changes:
            print_info("No changes were entered.")
            pause()
            return
        ok, message = book_service.update_book(book_id, **changes)
        report(ok, message)
        pause()

    def delete_book(self):
        print_header("Delete a Book")
        book_id = ask_field("Book ID to delete (/back to cancel)", validator.validate_book_id)
        if book_id is None:
            return
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            pause()
            return
        if not confirm(f"Delete '{book.book_name}' ({book_id})? This cannot be undone."):
            print_info("Deletion cancelled.")
            pause()
            return
        ok, message = book_service.delete_book(book_id)
        report(ok, message)
        pause()


class CirculationMenu:
    def __init__(self):
        self.menu = Menu(
            "CIRCULATION MANAGEMENT",
            [
                MenuItem("1", "a", "Active loans", self.active_loans),
                MenuItem("2", "o", "Overdue loans", self.overdue_loans),
                MenuItem("3", "q", "Reservation queue", self.reservation_queue),
                MenuItem("4", "r", "Return a book for a user", self.return_for_user),
                MenuItem("5", "c", "Cancel a reservation for a user", self.cancel_for_user),
            ],
            exit_shortcut="b",
        )

    def run(self):
        self.menu.run()

    def active_loans(self):
        print_header("Active Loans")
        print_table(borrow_service.get_active_loans(), LOAN_COLUMNS)
        pause()

    def overdue_loans(self):
        print_header("Overdue Loans")
        print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)
        pause()

    def reservation_queue(self):
        print_header("Reservation Queue")
        print_table(borrow_service.get_reservation_queue(), QUEUE_COLUMNS)
        pause()

    def return_for_user(self):
        print_header("Return a Book")
        sid = ask_field("Student ID (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return
        bid = ask_field("Book ID (/back to cancel)", validator.validate_book_id)
        if bid is None:
            return
        ok, message = borrow_service.return_book(sid, bid)
        report(ok, message)
        pause()

    def cancel_for_user(self):
        print_header("Cancel a Reservation")
        sid = ask_field("Student ID (/back to cancel)", validator.validate_student_id)
        if sid is None:
            return
        bid = ask_field("Book ID (/back to cancel)", validator.validate_book_id)
        if bid is None:
            return
        ok, message = borrow_service.cancel_reservation(sid, bid)
        report(ok, message)
        pause()


class StatisticsMenu:
    def __init__(self):
        self.menu = Menu(
            "SYSTEM STATISTICS",
            [
                MenuItem("1", "s", "Summary", self.summary),
                MenuItem("2", "l", "Low-stock books", self.low_stock),
                MenuItem("3", "f", "Circulation frequency", self.frequency),
                MenuItem("4", "c", "Generate charts (PNG)", self.charts),
            ],
            exit_shortcut="b",
        )

    def run(self):
        self.menu.run()

    def summary(self):
        print_header("System Summary")
        data = stats_service.get_summary()
        if data is None:
            print_error("Statistics are unavailable. Please try again.")
        else:
            labels = [
                ("Total book titles", "total_titles"),
                ("Total copies", "total_copies"),
                ("Copies available", "available_copies"),
                ("Reservation requests", "reserved_requests"),
                ("Registered users", "total_users"),
                ("Current loans", "current_loans"),
                ("Current reservations", "current_reservations"),
            ]
            for label, key in labels:
                print(f"  {label:<24}: {data[key]}")
        pause()

    def low_stock(self):
        print_header("Books with Insufficient Stock (less than 5 copies)")
        print_table(stats_service.get_low_stock_books(), STOCK_COLUMNS)
        pause()

    def frequency(self):
        print_header("Circulation Frequency")
        print_table(stats_service.get_circulation_frequency(), FREQUENCY_COLUMNS)
        pause()

    def charts(self):
        print_header("Generate Charts")
        paths = stats_service.generate_charts()
        removed = chart_generator.cleanup_old_charts()
        if paths:
            for path in paths:
                print_success(f"Chart saved: {path}")
        else:
            print_info("No chart could be generated (no data or matplotlib unavailable).")
        if removed:
            print_info(f"Removed {removed} outdated chart file(s).")
        pause()


class DataMenu:
    def __init__(self):
        self.menu = Menu(
            "DATA IMPORT / EXPORT",
            [
                MenuItem("1", "a", "Export users (CSV)", self.export_users_csv),
                MenuItem("2", "b", "Export users (JSON)", self.export_users_json),
                MenuItem("3", "c", "Export books (JSON)", self.export_books_json),
                MenuItem("4", "d", "Export books (CSV)", self.export_books_csv),
                MenuItem("5", "u", "Import users (JSON/CSV)", self.import_users),
                MenuItem("6", "k", "Import books (JSON/CSV)", self.import_books),
            ],
            exit_shortcut="x",
        )

    def run(self):
        self.menu.run()

    @staticmethod
    def _report_export(path):
        if path:
            print_success(f"Exported to {path}")
        else:
            print_error("Export failed. Check the destination folder permissions and try again.")
        pause()

    def export_users_csv(self):
        print_header("Export Users (CSV)")
        self._report_export(data_io_service.export_users_csv())

    def export_users_json(self):
        print_header("Export Users (JSON)")
        self._report_export(data_io_service.export_users_json())

    def export_books_json(self):
        print_header("Export Books (JSON)")
        self._report_export(data_io_service.export_books_json())

    def export_books_csv(self):
        print_header("Export Books (CSV)")
        self._report_export(data_io_service.export_books_csv())

    def import_users(self):
        print_header("Import Users")
        path = ask_field("Path to .json or .csv file (/back to cancel)", validator.validate_file_path)
        if path is None:
            return
        ok, message = data_io_service.import_users(path)
        report(ok, message)
        pause()

    def import_books(self):
        print_header("Import Books")
        path = ask_field("Path to .json or .csv file (/back to cancel)", validator.validate_file_path)
        if path is None:
            return
        ok, message = data_io_service.import_books(path)
        report(ok, message)
        pause()


class BackupMenu:
    def __init__(self):
        self.menu = Menu(
            "BACKUP AND RECOVERY",
            [
                MenuItem("1", "c", "Create backup now", self.create_backup),
                MenuItem("2", "l", "List backups", self.list_backups),
                MenuItem("3", "r", "Restore from backup", self.restore_backup),
                MenuItem("4", "a", "Start automatic backups", self.start_auto),
            ],
            exit_shortcut="b",
        )

    def run(self):
        self.menu.run()

    def create_backup(self):
        print_header("Create Backup")
        path = backup_service.create_backup()
        if path:
            print_success(f"Backup saved to {path}")
        else:
            print_error("Backup failed. Check the backup folder permissions.")
        pause()

    def list_backups(self):
        print_header("Available Backups")
        backups = backup_service.list_backups()
        if not backups:
            print_info("No backups found in data/backup.")
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
        auto = "running" if backup_service.is_auto_backup_running() else "not running"
        print_info(f"Automatic backups are {auto}.")
        pause()

    def restore_backup(self):
        print_header("Restore Backup")
        backups = backup_service.list_backups()
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
        entry = ask_field("Backup number or full file path (/back to cancel)", validator.validate_file_path)
        if entry is None:
            return
        path = entry
        if entry.isdigit():
            index = int(entry)
            if not 1 <= index <= len(backups):
                print_error("Invalid backup number.")
                pause()
                return
            path = backups[index - 1]
        if not confirm("Restoring replaces the current database (a safety copy is made first). Continue?"):
            print_info("Restore cancelled.")
            pause()
            return
        ok, message = backup_service.restore_backup(path)
        report(ok, message)
        pause()

    def start_auto(self):
        print_header("Automatic Backups")
        if backup_service.start_auto_backup():
            print_success(f"Automatic backups started (every {backup_service.interval_hours} hours).")
        else:
            print_info("Automatic backups are already running.")
        pause()


class AdminMenu:
    def __init__(self):
        self.menu = Menu(
            "ADMINISTRATOR MENU",
            [
                MenuItem("1", "u", "User management", UserManagementMenu().run),
                MenuItem("2", "k", "Book management", BookManagementMenu().run),
                MenuItem("3", "c", "Circulation management", CirculationMenu().run),
                MenuItem("4", "s", "System statistics and charts", StatisticsMenu().run),
                MenuItem("5", "d", "Data import / export", DataMenu().run),
                MenuItem("6", "p", "Backup and recovery", BackupMenu().run),
                MenuItem("7", "r", "Regular user functions", lambda: UserMenu(
                    exit_label="Back to administrator menu").run()),
                MenuItem("8", "h", "Help", show_help),
            ],
            exit_label="Logout",
            exit_shortcut="x",
        )

    def run(self):
        self.menu.run()
