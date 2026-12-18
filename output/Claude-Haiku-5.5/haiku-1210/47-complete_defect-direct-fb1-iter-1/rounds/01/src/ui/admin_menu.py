"""Administrator menus: user, book, circulation, statistics and data management."""
import os

from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from services.auth_service import auth_service
from ui.base_menu import Menu, MenuItem
from ui.common import (
    current_student_id,
    guard,
    prompt_book_id,
    prompt_student_id,
    print_books,
    require_admin,
    search_books_interactive,
    show_book_details,
    show_loans,
)
from ui.console import (
    ask,
    ask_change,
    ask_password,
    confirm,
    print_error,
    print_info,
    print_result,
    print_section,
    print_success,
    print_table,
)
from ui.user_menu import UserMenu
from utils.logger import read_recent_logs
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]


def _with_role(users):
    for user in users:
        try:
            is_admin = int(user.get("IsAdmin") or 0) == 1
        except (TypeError, ValueError):
            is_admin = False
        user["Role"] = "Administrator" if is_admin else "Regular user"
    return users


def _is_self(student_id):
    current = auth_service.current_user
    return bool(current) and str(current.get("StudentId")) == str(student_id)


class UserManagementMenu:
    def __init__(self):
        self.menu = Menu("USER MANAGEMENT", [
            MenuItem("List all users", guard(self.list_users, True), "l"),
            MenuItem("Add new user", guard(self.add_user, True), "a"),
            MenuItem("View user details", guard(self.view_user, True), "v"),
            MenuItem("Update user information", guard(self.update_user, True), "u"),
            MenuItem("Delete user (confirmation required)", guard(self.delete_user, True), "d"),
            MenuItem("Change user privilege level", guard(self.change_privilege, True), "p"),
        ])

    def run(self):
        if require_admin():
            self.menu.run()

    def list_users(self):
        print_table(_with_role(user_service.get_all_users()), USER_COLUMNS)

    def add_user(self):
        print_section("Add new user")
        sid = prompt_student_id()
        name = ask("Name: ", check=validator.validate_name)
        password = ask_password("Password: ", check=validator.validate_password)
        if ask_password("Confirm password: ") != password:
            print_error("Passwords do not match.")
            return
        tel = ask("Contact (phone or email, optional): ", check=validator.validate_contact, allow_empty=True)
        print_result(*user_service.register_user(sid, name, password, tel or None))

    def view_user(self):
        sid = prompt_student_id()
        user = user_service.get_user_by_id(sid)
        if not user:
            print_error("User not found.")
            return
        _with_role([user])
        print_section(f"User details: {user['StudentId']}")
        for label, key in (("Student ID", "StudentId"), ("Name", "Name"), ("Role", "Role"),
                           ("Contact", "tel"), ("Created", "CreateTime"), ("Updated", "UpdateTime")):
            value = user.get(key)
            print(f"  {label:<11}: {'-' if value in (None, '') else value}")
        history = borrow_service.get_user_history(sid)
        print(f"  Borrowing     : {len(history['borrowing'])} | Reservations: {len(history['reservations'])}"
              f" | Returned records: {len(history['returned'])}")

    def update_user(self):
        sid = prompt_student_id("Student ID to update")
        user = user_service.get_user_by_id(sid)
        if not user:
            print_error("User not found.")
            return
        print_info("Press Enter to keep the current value.")
        name = ask_change("Name", user["Name"], validator.validate_name)
        password = ask_password("New password (Enter = keep): ", check=validator.validate_password,
                                allow_empty=True)
        tel = ask_change("Contact", user["tel"], validator.validate_contact, clearable=True)
        print_result(*user_service.update_user(sid, name=name, password=password, tel=tel))

    def delete_user(self):
        sid = prompt_student_id()
        if _is_self(sid):
            print_error("You cannot delete the account you are logged in with.")
            return
        if not user_service.get_user_by_id(sid):
            print_error("User not found.")
            return
        if not confirm(f"Permanently delete user '{sid}' and all of their circulation history?"):
            print_info("Deletion cancelled.")
            return
        print_result(*user_service.delete_user(sid))

    def change_privilege(self):
        sid = prompt_student_id()
        if _is_self(sid):
            print_error("You cannot change your own privilege level.")
            return
        user = user_service.get_user_by_id(sid)
        if not user:
            print_error("User not found.")
            return
        _with_role([user])
        flag = ask(f"New role (1 = Administrator, 0 = Regular user) [current: {user['Role']}]: ",
                   check=validator.validate_admin_flag)
        make_admin = flag == "1"
        if not confirm(f"Change '{sid}' to {'Administrator' if make_admin else 'Regular user'}?"):
            print_info("Change cancelled.")
            return
        print_result(*user_service.set_admin_flag(sid, make_admin))


class BookManagementMenu:
    def __init__(self):
        self.menu = Menu("BOOK MANAGEMENT", [
            MenuItem("Add new book", guard(self.add_book, True), "a"),
            MenuItem("Update book information", guard(self.update_book, True), "u"),
            MenuItem("Delete book (confirmation required)", guard(self.delete_book, True), "d"),
            MenuItem("Search books (multi-condition)", guard(self.search, True), "s"),
            MenuItem("View book status", guard(self.status, True), "v"),
            MenuItem("List all books", guard(self.list_books, True), "l"),
        ])

    def run(self):
        if require_admin():
            self.menu.run()

    def add_book(self):
        print_section("Add new book (optional fields may be left empty)")
        book_id = ask("Book ID (ISBN recommended): ", check=validator.validate_book_id)
        title = ask("Title: ", check=validator.validate_book_name)
        author = ask("Author: ", check=validator.validate_author)
        category = ask("Category (optional): ", check=validator.validate_category, allow_empty=True)
        publisher = ask("Publisher (optional): ", check=validator.validate_publisher, allow_empty=True)
        publish_time = ask("Publication date YYYY-MM-DD (optional): ",
                           check=validator.validate_optional_date, allow_empty=True)
        stock = ask("Stock quantity (Enter = 0): ",
                    check=lambda value: validator.validate_non_negative_int(value, "Stock quantity"),
                    allow_empty=True) or "0"
        print_result(*book_service.add_book(title, book_id, author, category or None,
                                            publisher or None, publish_time or None, int(stock)))

    def update_book(self):
        bid = prompt_book_id("Book ID to update")
        book = book_service.get_book_by_id(bid)
        if not book:
            print_error("Book not found.")
            return
        print_info("Press Enter to keep a value. Type '-' to clear an optional field.")
        title = ask_change("Title", book["BookName"], validator.validate_book_name)
        author = ask_change("Author", book["Auth"], validator.validate_author)
        category = ask_change("Category", book["Category"], validator.validate_category, clearable=True)
        publisher = ask_change("Publisher", book["Publisher"], validator.validate_publisher, clearable=True)
        publish_time = ask_change("Publication date", book["PublishTime"], validator.validate_date,
                                  clearable=True)
        stock = ask_change("Total stock", book["NumStorage"],
                           lambda value: validator.validate_non_negative_int(value, "Stock quantity"))
        print_result(*book_service.update_book(bid, book_name=title, auth=author, category=category,
                                               publisher=publisher, publish_time=publish_time,
                                               num_storage=stock))

    def delete_book(self):
        bid = prompt_book_id()
        book = book_service.get_book_by_id(bid)
        if not book:
            print_error("Book not found.")
            return
        print_info(f"Book to delete: '{book['BookName']}' ({book['BookId']})")
        if not confirm("Permanently delete this book and its circulation history?"):
            print_info("Deletion cancelled.")
            return
        print_result(*book_service.delete_book(bid))

    def search(self):
        search_books_interactive()

    def status(self):
        show_book_details(prompt_book_id())

    def list_books(self):
        print_books(book_service.get_all_books())


class CirculationMenu:
    def __init__(self):
        self.menu = Menu("CIRCULATION MANAGEMENT", [
            MenuItem("View all active loans", guard(self.active_loans, True), "l"),
            MenuItem("View overdue loans", guard(self.overdue_loans, True), "o"),
            MenuItem("View reservation queues", guard(self.queues, True), "e"),
            MenuItem("Process return for a user", guard(self.return_for_user, True), "r"),
            MenuItem("Borrow a book for a user", guard(self.borrow_for_user, True), "w"),
        ])

    def run(self):
        if require_admin():
            self.menu.run()

    def active_loans(self):
        show_loans(borrow_service.get_active_loans())

    def overdue_loans(self):
        show_loans([row for row in borrow_service.get_active_loans() if row["overdue"]])

    def queues(self):
        print_table(borrow_service.get_reservation_queues(), [
            ("BookId", "Book ID"), ("BookName", "Title"), ("QueueNo", "Queue No."),
            ("StudentId", "Student ID"), ("Name", "Name"),
        ])

    def return_for_user(self):
        sid = prompt_student_id("Student ID")
        bid = prompt_book_id()
        print_result(*borrow_service.return_book(sid, bid))

    def borrow_for_user(self):
        sid = prompt_student_id("Student ID")
        bid = prompt_book_id()
        print_result(*borrow_service.borrow_book(sid, bid))


class StatisticsMenu:
    def __init__(self):
        self.menu = Menu("SYSTEM STATISTICS", [
            MenuItem("Overview (totals, loans, reservations)", guard(self.overview, True), "o"),
            MenuItem("Books with insufficient stock", guard(self.low_stock, True), "s"),
            MenuItem("Circulation frequency ranking", guard(self.frequency, True), "f"),
            MenuItem("Generate statistical charts (PNG)", guard(self.charts, True), "c"),
        ])

    def run(self):
        if require_admin():
            self.menu.run()

    def overview(self):
        data = stats_service.get_overview()
        print_section("Overview")
        print(f"  Total books          : {data['total_books']}")
        print(f"  Total users          : {data['total_users']}")
        print(f"  Current loans        : {data['current_loans']}")
        print(f"  Current reservations : {data['current_reservations']}")
        print(f"  Total copies         : {data['total_copies']}")
        print(f"  Available copies     : {data['available_copies']}")

    def low_stock(self):
        print_table(stats_service.get_low_stock_books(), [
            ("BookId", "Book ID"), ("BookName", "Title"),
            ("NumCanBorrow", "Current stock"), ("NumStorage", "Total stock"),
        ])

    def frequency(self):
        print_table(stats_service.get_circulation_frequency(), [
            ("BookId", "Book ID"), ("BookName", "Title"), ("times", "Times circulated"),
        ])

    def charts(self):
        paths = stats_service.generate_charts()
        if not paths:
            print_error("No charts were generated (no data, or matplotlib is unavailable).")
            return
        for path in paths:
            print_success(f"Chart saved: {path}")


class DataMenu:
    def __init__(self):
        self.menu = Menu("DATA MANAGEMENT", [
            MenuItem("Export users (CSV)", guard(self.export_users, True), "x"),
            MenuItem("Export books (JSON)", guard(self.export_books, True), "y"),
            MenuItem("Import users (JSON or CSV)", guard(self.import_users, True), "i"),
            MenuItem("Import books (JSON or CSV)", guard(self.import_books, True), "m"),
            MenuItem("Create database backup now", guard(self.backup, True), "k"),
            MenuItem("Restore database from backup", guard(self.restore, True), "t"),
        ])

    def run(self):
        if require_admin():
            print_info("Automatic backups run every 24 hours while the program is running; "
                       "files are stored in data/backup.")
            self.menu.run()

    @staticmethod
    def _file_path():
        return ask("File path (.json or .csv): ").strip('"\'')

    def export_users(self):
        print_result(*data_service.export_users_csv())

    def export_books(self):
        print_result(*data_service.export_books_json())

    def import_users(self):
        print_result(*data_service.import_users(self._file_path()))

    def import_books(self):
        print_result(*data_service.import_books(self._file_path()))

    def backup(self):
        path = backup_service.create_backup()
        if path:
            print_success(f"Backup created: {path}")
        else:
            print_error("Backup failed. See the system log for details.")

    def restore(self):
        backups = backup_service.list_backups()
        if not backups:
            print_info("No backup files were found in data/backup.")
            return
        print_section("Available backups (newest first)")
        for number, path in enumerate(backups, start=1):
            print(f"  {number}. {os.path.basename(path)}")
        choice = ask("Enter a backup number: ")
        if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
            print_error("Invalid selection.")
            return
        print_info("Restoring replaces ALL current data. A safety backup is created first.")
        if not confirm("Restore the database from this backup?"):
            print_info("Restore cancelled.")
            return
        print_result(*backup_service.restore_backup(backups[int(choice) - 1]))


class LogViewer:
    @staticmethod
    def show():
        if not require_admin():
            return
        lines = read_recent_logs(40)
        print_section("Recent system log entries")
        if not lines:
            print_info("The log is empty or could not be read.")
        for line in lines:
            print(line)


class AdminMenu:
    """Main administrator menu."""

    def __init__(self):
        self.menu = Menu("ADMINISTRATOR MENU", [
            MenuItem("User management", UserManagementMenu().run, "u", submenu=True),
            MenuItem("Book management", BookManagementMenu().run, "k", submenu=True),
            MenuItem("Circulation management", CirculationMenu().run, "c", submenu=True),
            MenuItem("System statistics and charts", StatisticsMenu().run, "s", submenu=True),
            MenuItem("Data management (import/export/backup)", DataMenu().run, "d", submenu=True),
            MenuItem("Regular user functions", lambda: UserMenu().run(), "p", submenu=True),
            MenuItem("System logs", LogViewer.show, "g"),
        ])

    def run(self):
        if not require_admin():
            return
        self.menu.run()


__all__ = ["current_student_id", "print_success"]
