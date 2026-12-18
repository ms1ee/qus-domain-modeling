"""Administrator menus: user, book, circulation, statistics and data management."""
import os

from config import settings
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.book_views import (print_books, search_books_interactive, show_book_detail)
from ui.console import (Menu, MenuItem, ask, ask_validated, confirm, print_banner,
                        print_message, print_section, print_table, wait_for_enter)
from ui.user_menu import UserMenu, register_user_interactive
from utils.chart_generator import chart_generator
from utils.validators import validator


def _strip_path(raw):
    return raw.strip().strip('"').strip("'") if raw else raw


def _opt(value):
    """Convert an optional form answer: '' (skipped) -> None."""
    return None if value is None or value == "" else value


class AdminMenu:
    def __init__(self):
        self.menu = Menu(
            "ADMINISTRATOR MENU",
            [
                MenuItem("User management", lambda: UserManagementMenu().run(), "u"),
                MenuItem("Book management", lambda: BookManagementMenu().run(), "k"),
                MenuItem("Circulation management", lambda: CirculationMenu().run(), "c"),
                MenuItem("System statistics", lambda: StatisticsMenu().run(), "s"),
                MenuItem("Data management (import/export/backup)", lambda: DataManagementMenu().run(), "d"),
                MenuItem("Regular user functions", lambda: UserMenu().run(), "f"),
            ],
            back_label="Logout",
        )

    def run(self):
        return self.menu.run()


# ---------------------------------------------------------------- users
class UserManagementMenu:
    def __init__(self):
        self.menu = Menu("USER MANAGEMENT", [
            MenuItem("List all users", self.list_users, "l"),
            MenuItem("View user details", self.view_user, "v"),
            MenuItem("Add user", register_user_interactive, "a"),
            MenuItem("Update user", self.update_user, "m"),
            MenuItem("Delete user", self.delete_user, "x"),
            MenuItem("Change user role (permission)", self.change_role, "p"),
        ])

    def run(self):
        return self.menu.run()

    @staticmethod
    def _ask_sid():
        return ask_validated("Student ID", validator.validate_student_id)

    def list_users(self):
        users = user_service.get_all_users()
        print_table(users, ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"],
                    ["Student ID", "Name", "Admin", "Contact", "Created"])
        wait_for_enter()

    def view_user(self):
        sid = self._ask_sid()
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_message(False, "User not found.")
        else:
            print_section("User details")
            print(f"  Student ID : {user['StudentId']}")
            print(f"  Name       : {user['Name']}")
            print(f"  Role       : {'Administrator' if user['IsAdmin'] else 'Regular user'}")
            print(f"  Contact    : {user['tel'] or '-'}")
            print(f"  Created    : {user['CreateTime']}")
            print(f"  Updated    : {user['UpdateTime']}")
        wait_for_enter()
        return None

    def update_user(self):
        sid = self._ask_sid()
        if sid is None:
            return None
        if user_service.get_user_by_id(sid) is None:
            print_message(False, "User not found.")
            wait_for_enter()
            return None
        print("Leave a field blank to keep its current value.")
        name = ask_validated("New name", validator.validate_name, optional=True)
        if name is None:
            return None
        tel = ask_validated("New contact", validator.validate_tel, optional=True)
        if tel is None:
            return None
        password = ask_validated("New password", validator.validate_password, optional=True)
        if password is None:
            return None
        ok, msg = user_service.update_user(sid, name=_opt(name), tel=_opt(tel),
                                           password=_opt(password))
        print_message(ok, msg)
        wait_for_enter()
        return None

    def delete_user(self):
        sid = self._ask_sid()
        if sid is None:
            return None
        if user_service.get_user_by_id(sid) is None:
            print_message(False, "User not found.")
            wait_for_enter()
            return None
        if not confirm(f"Are you sure you want to permanently delete user '{sid}'?"):
            print("Deletion cancelled.")
            wait_for_enter()
            return None
        ok, msg = user_service.delete_user(sid)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def change_role(self):
        sid = self._ask_sid()
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_message(False, "User not found.")
            wait_for_enter()
            return None
        current = "Administrator" if user["IsAdmin"] else "Regular user"
        print(f"Current role of '{sid}': {current}")
        choice = ask("New role - 1: Administrator, 0: Regular user (Enter to cancel): ")
        if choice is None or choice == "":
            return None
        if choice not in ("0", "1"):
            print_message(False, "Role must be 1 or 0.")
            wait_for_enter()
            return None
        if not confirm(f"Change role of '{sid}' to {'Administrator' if choice == '1' else 'Regular user'}?"):
            print("Change cancelled.")
            wait_for_enter()
            return None
        ok, msg = user_service.set_user_role(sid, choice == "1")
        print_message(ok, msg)
        wait_for_enter()
        return None


# ---------------------------------------------------------------- books
class BookManagementMenu:
    def __init__(self):
        self.menu = Menu("BOOK MANAGEMENT", [
            MenuItem("Add book", self.add_book, "a"),
            MenuItem("Update book", self.update_book, "u"),
            MenuItem("Delete book", self.delete_book, "x"),
            MenuItem("Search books", search_books_interactive, "s"),
            MenuItem("Book details and status", show_book_detail, "d"),
        ])

    def run(self):
        return self.menu.run()

    def add_book(self):
        print_banner("ADD BOOK")
        title = ask_validated("Book title (1-30)", validator.validate_book_name)
        if title is None:
            return None
        bid = ask_validated("Book ID (1-30, ISBN recommended)", validator.validate_book_id)
        if bid is None:
            return None
        author = ask_validated("Author (1-20)", validator.validate_author)
        if author is None:
            return None
        category = ask_validated("Category (1-10)", validator.validate_category, optional=True)
        if category is None:
            return None
        publisher = ask_validated("Publisher (1-30)", validator.validate_publisher, optional=True)
        if publisher is None:
            return None
        publish_time = ask_validated("Publication date (YYYY-MM-DD)", validator.validate_date,
                                     optional=True)
        if publish_time is None:
            return None
        stock = ask_validated("Stock quantity (0 or more)",
                              lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                              optional=True)
        if stock is None:
            return None
        ok, msg = book_service.add_book(title, bid, author, _opt(category), _opt(publisher),
                                        _opt(publish_time), stock or 0)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def update_book(self):
        bid = ask_validated("Book ID to update", validator.validate_book_id)
        if bid is None:
            return None
        book = book_service.get_book_by_id(bid)
        if book is None:
            print_message(False, "Book not found.")
            wait_for_enter()
            return None
        print_books([book])
        print("Leave a field blank to keep its current value.")
        title = ask_validated("New title", validator.validate_book_name, optional=True)
        if title is None:
            return None
        author = ask_validated("New author", validator.validate_author, optional=True)
        if author is None:
            return None
        category = ask_validated("New category", validator.validate_category, optional=True)
        if category is None:
            return None
        publisher = ask_validated("New publisher", validator.validate_publisher, optional=True)
        if publisher is None:
            return None
        publish_time = ask_validated("New publication date", validator.validate_date, optional=True)
        if publish_time is None:
            return None
        stock = ask_validated("New stock quantity",
                              lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                              optional=True)
        if stock is None:
            return None
        ok, msg = book_service.update_book(
            bid, book_name=_opt(title), auth=_opt(author), category=_opt(category),
            publisher=_opt(publisher), publish_time=_opt(publish_time),
            num_storage=_opt(stock))
        print_message(ok, msg)
        wait_for_enter()
        return None

    def delete_book(self):
        bid = ask_validated("Book ID to delete", validator.validate_book_id)
        if bid is None:
            return None
        book = book_service.get_book_by_id(bid)
        if book is None:
            print_message(False, "Book not found.")
            wait_for_enter()
            return None
        if not confirm(f"Permanently delete '{book['BookName']}' (ID {bid})? Its loan history will be removed"):
            print("Deletion cancelled.")
            wait_for_enter()
            return None
        ok, msg = book_service.delete_book(bid)
        print_message(ok, msg)
        wait_for_enter()
        return None


# ---------------------------------------------------------------- circulation
class CirculationMenu:
    def __init__(self):
        self.menu = Menu("CIRCULATION MANAGEMENT", [
            MenuItem("View active loans", self.view_loans, "l"),
            MenuItem("View reservation queues", self.view_queues, "q"),
            MenuItem("Borrow book for a student", lambda: self._for_student("borrow"), "b"),
            MenuItem("Return book for a student", lambda: self._for_student("return"), "r"),
            MenuItem("Reserve book for a student", lambda: self._for_student("reserve"), "e"),
            MenuItem("Cancel a reservation", lambda: self._for_student("cancel"), "c"),
        ])

    def run(self):
        return self.menu.run()

    def view_loans(self):
        loans = stats_service.get_active_loans()
        print_table(loans, ["StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Status"],
                    ["Student ID", "Book ID", "Title", "Borrowed On", "Due Date", "Status"])
        wait_for_enter()
        return None

    def view_queues(self):
        queue = stats_service.get_reservation_queue()
        print_table(queue, ["BookId", "BookName", "QueuePosition", "StudentId"],
                    ["Book ID", "Title", "Queue #", "Student ID"])
        wait_for_enter()
        return None

    def _for_student(self, action):
        sid = ask_validated("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        bid = ask_validated("Book ID", validator.validate_book_id)
        if bid is None:
            return None
        if action == "borrow":
            ok, msg = borrow_service.borrow_book(sid, bid)
        elif action == "return":
            ok, msg = borrow_service.return_book(sid, bid)
        elif action == "reserve":
            ok, msg = borrow_service.reserve_book(sid, bid)
        else:
            ok, msg = borrow_service.cancel_reservation(sid, bid)
        print_message(ok, msg)
        wait_for_enter()
        return None


# ---------------------------------------------------------------- statistics
class StatisticsMenu:
    def __init__(self):
        self.menu = Menu("SYSTEM STATISTICS", [
            MenuItem("System overview", self.overview, "o"),
            MenuItem("Low stock books (fewer than 3 copies)", self.low_stock, "l"),
            MenuItem("Circulation frequency ranking", self.frequency, "f"),
            MenuItem("Generate statistical charts (PNG)", self.charts, "g"),
        ])

    def run(self):
        return self.menu.run()

    def overview(self):
        data = stats_service.get_overview()
        print_section("System overview")
        if data is None:
            print_message(False, "Statistics are unavailable right now.")
        else:
            print(f"  Book titles       : {data['total_titles']}")
            print(f"  Total copies      : {data['total_copies']}")
            print(f"  Registered users  : {data['total_users']}")
            print(f"  Current loans     : {data['active_loans']}")
            print(f"  Reservations      : {data['reservations']}")
        wait_for_enter()
        return None

    def low_stock(self):
        books = stats_service.get_low_stock_books()
        print_section(f"Books with stock below {settings.LOW_STOCK_THRESHOLD}")
        print_table(books, ["BookName", "BookId", "NumStorage"],
                    ["Title", "Book ID", "Current Stock"])
        wait_for_enter()
        return None

    def frequency(self):
        rows = stats_service.get_circulation_frequency()
        print_section("Circulation frequency (most borrowed first)")
        print_table(rows, ["BookName", "BookId", "Times"], ["Title", "Book ID", "Times Borrowed"])
        wait_for_enter()
        return None

    def charts(self):
        paths = chart_generator.generate_all_charts()
        if not paths:
            print_message(False, "No chart data available or charts could not be saved.")
        else:
            print_message(True, f"{len(paths)} chart(s) saved:")
            for path in paths:
                print(f"  {path}")
        wait_for_enter()
        return None


# ---------------------------------------------------------------- data
class DataManagementMenu:
    def __init__(self):
        self.menu = Menu("DATA MANAGEMENT", [
            MenuItem("Export users to CSV", self.export_users, "u"),
            MenuItem("Export books to JSON", self.export_books, "b"),
            MenuItem("Import users (JSON/CSV)", self.import_users, "i"),
            MenuItem("Import books (JSON/CSV)", self.import_books, "m"),
            MenuItem("Back up database now", self.backup, "k"),
            MenuItem("Restore database from backup", self.restore, "r"),
            MenuItem("View recent system log", self.view_log, "l"),
        ])

    def run(self):
        return self.menu.run()

    def export_users(self):
        path = data_service.export_users_csv()
        print_message(path is not None, f"Users exported to {path}" if path else "Export failed.")
        wait_for_enter()
        return None

    def export_books(self):
        path = data_service.export_books_json()
        print_message(path is not None, f"Books exported to {path}" if path else "Export failed.")
        wait_for_enter()
        return None

    def _ask_file(self):
        raw = ask("Path to .json or .csv file (Enter to cancel): ")
        if not raw:
            return None
        return _strip_path(raw)

    def import_users(self):
        path = self._ask_file()
        if not path:
            return None
        ok, msg = data_service.import_users(path)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def import_books(self):
        path = self._ask_file()
        if not path:
            return None
        ok, msg = data_service.import_books(path)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def backup(self):
        path = backup_service.backup_database()
        print_message(path is not None, f"Backup created: {path}" if path else "Backup failed.")
        wait_for_enter()
        return None

    def restore(self):
        backups = backup_service.list_backups()
        print_section("Available backups")
        if backups:
            for index, path in enumerate(backups, start=1):
                print(f"  [{index}] {os.path.basename(path)}")
        else:
            print("  (no backups found in data/backup)")
        raw = ask("Backup number or full file path (Enter to cancel): ")
        if not raw:
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(backups):
            path = backups[int(raw) - 1]
        else:
            path = _strip_path(raw)
        if not confirm("Restoring replaces all current data. Continue?"):
            print("Restore cancelled.")
            wait_for_enter()
            return None
        ok, msg = backup_service.restore_database(path)
        print_message(ok, msg)
        wait_for_enter()
        return None

    def view_log(self):
        path = settings.FILE_PATHS["log_file"]
        print_section(f"Recent entries from {path}")
        try:
            with open(path, encoding="utf-8") as handle:
                lines = handle.readlines()[-30:]
            for line in lines:
                print(line.rstrip())
            if not lines:
                print("(log is empty)")
        except FileNotFoundError:
            print_message(False, "Log file does not exist yet.")
        except PermissionError:
            print_message(False, "Permission denied while reading the log file.")
        except OSError as exc:
            print_message(False, f"Could not read the log file: {exc}")
        wait_for_enter()
        return None
