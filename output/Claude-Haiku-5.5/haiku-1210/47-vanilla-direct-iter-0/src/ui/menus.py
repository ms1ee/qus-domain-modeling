"""Multi-level command-line menus: main -> administrator/user -> function menus."""

import functools
import os
from dataclasses import dataclass
from typing import Callable, List, Optional

from config.database_mode import db_mode_manager
from config.settings import BORROW_LIMITS, DEFAULT_ADMIN, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.console import CancelOperation, ask, confirm, pause, print_header, print_table, read_password
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, read_recent_logs
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Publish Date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("DueDate", "Due"), ("Overdue", "Overdue")]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No."),
                       ("BorrowTime", "Reserved On")]
PAST_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("ReturnTime", "Returned")]
USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"), ("tel", "Contact")]


def admin_only(func: Callable) -> Callable:
    """Permission check executed before every administrator-only operation."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: administrator rights are required for this action.")
            return None
        return func(*args, **kwargs)
    return wrapper


@dataclass
class MenuItem:
    label: str
    shortcut: str
    action: Callable[[], None]
    exits: bool = False  # True: leaving this menu after the action


class Menu:
    """Generic numbered menu with shortcut keys. '0', 'back' or 'exit' returns to the parent."""

    BACK_WORDS = ("0", "back", "exit")

    def __init__(self, title: str, items: List[MenuItem], back_label: str = "Back") -> None:
        self.title = title
        self.items = items
        self.back_label = back_label

    def render(self) -> None:
        print()
        print("=" * 64)
        print(f" {self.title}")
        print("=" * 64)
        for number, item in enumerate(self.items, start=1):
            print(f"  {number:>2}. {item.label:<32} [{item.shortcut}]")
        print(f"   0. {self.back_label}")

    def find(self, choice: str) -> Optional[MenuItem]:
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(self.items):
                return self.items[index - 1]
            return None
        for item in self.items:
            if item.shortcut == choice:
                return item
        return None

    @staticmethod
    def execute(item: MenuItem) -> None:
        try:
            item.action()
        except CancelOperation:
            print("Operation cancelled.")
        except (EOFError, KeyboardInterrupt):
            raise
        except DatabaseError as exc:
            print(f"Database error: {exc}")
        except Exception as exc:  # keep the program running
            log_error("MENU", f"{item.label}: {exc!r}")
            print("An unexpected error occurred. The operation was not completed (see logs/system.log).")

    def run(self) -> None:
        while True:
            self.render()
            choice = input("Select (number or shortcut key): ").strip().lower()
            if choice in self.BACK_WORDS:
                return
            item = self.find(choice)
            if item is None:
                print("Invalid option. Enter a number or a shortcut key shown in the menu.")
                continue
            self.execute(item)
            if item.exits:
                return


class MenuScreen:
    """Base class for menu screens; subclasses build their items."""

    def __init__(self, title: str, items: List[MenuItem], back_label: str = "Back") -> None:
        self.menu = Menu(title, items, back_label)

    def run(self) -> None:
        self.menu.run()


# ----- shared helpers -----

def _print_history(student_id: str) -> None:
    history = borrow_service.get_user_history(student_id)
    print_header(f"Circulation Records - {student_id}")
    print("\n[Currently borrowed]")
    print_table(history["current"], LOAN_COLUMNS)
    print("\n[Reservations]")
    print_table(history["reservations"], RESERVATION_COLUMNS)
    print("\n[Past records (returned)]")
    print_table(history["past"], PAST_COLUMNS)


def _search_books_interactive() -> None:
    print_header("Search Books (fill any conditions; Enter skips a condition)")
    title = ask("Title keyword (fuzzy match)", validator.validate_keyword, required=False)
    author = ask("Author (exact match)", validator.validate_author, required=False)
    category = ask("Category (exact match)", validator.validate_category, required=False)
    book_id = ask("Book ID (exact match)", validator.validate_book_id, required=False)
    publisher = ask("Publisher (exact match)", validator.validate_publisher, required=False)
    results = book_service.search_books(title=title, author=author, category=category,
                                        book_id=book_id, publisher=publisher)
    print(f"\n{len(results)} book(s) found:")
    print_table(results, BOOK_COLUMNS)
    pause()


def _show_book_status(book_id: str) -> None:
    book = book_service.get_book_by_id(book_id)
    if not book:
        print(f"No book found with ID '{book_id}'.")
        return
    print(f"  Title        : {book['BookName']}")
    print(f"  Book ID      : {book['BookId']}")
    print(f"  Author       : {book['Auth']}")
    print(f"  Category     : {book['Category'] or '-'}")
    print(f"  Publisher    : {book['Publisher'] or '-'}")
    print(f"  Publish date : {book['PublishTime'] or '-'}")
    print(f"  Total stock  : {book['NumStorage']}")
    print(f"  Available    : {book['NumCanBorrow']}")
    print(f"  On loan      : {book['NumStorage'] - book['NumCanBorrow']}")
    print(f"  Reservations : {book['NumBookinged']}")
    circulation = borrow_service.get_book_circulation(book_id)
    print("\n  Current loans:")
    print_table(circulation["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                       ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
                                       ("Overdue", "Overdue")])
    print("\n  Reservation queue:")
    print_table(circulation["reservations"], [("QueuePosition", "Queue No."),
                                              ("StudentId", "Student ID"), ("Name", "Name")])


def _book_status_interactive() -> None:
    print_header("Book Status Query")
    book_id = ask("Book ID")
    _show_book_status(book_id)
    pause()


def _unique_book_id(value: str):
    ok, error = validator.validate_book_id(value)
    if not ok:
        return ok, error
    if book_service.get_book_by_id(value):
        return False, f"Book ID '{value}' already exists."
    return True, ""


def _unique_user_id(value: str):
    ok, error = validator.validate_student_id(value)
    if not ok:
        return ok, error
    if user_service.get_user_by_id(value):
        return False, f"Student ID '{value}' already exists."
    return True, ""


def _user_rows(users: list) -> list:
    rows = []
    for user in users:
        rows.append({
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "Role": "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular",
            "tel": user.get("tel") or "",
        })
    return rows


# ----- main menu and session entry points -----

class HelpMenu(MenuScreen):
    def __init__(self) -> None:
        super().__init__("HELP", [
            MenuItem("Input format instructions", "f", self.show_formats),
            MenuItem("Function descriptions", "d", self.show_functions),
            MenuItem("Shortcut keys", "k", self.show_shortcuts),
        ], back_label="Back")

    @staticmethod
    def show_formats() -> None:
        print_header("Input Format Instructions")
        print("  Student ID : 1-20 letters or digits, no spaces or special characters")
        print("  Password   : 6-32 characters")
        print("  Name       : 1-20 characters (Chinese or English letters)")
        print("  Contact    : optional phone number or email address (max 30 characters)")
        print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended), unique")
        print("  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30")
        print("  Dates      : YYYY-MM-DD (must be a real calendar date)")
        print("  Stock      : non-negative whole number")
        print("  Import     : JSON (list of objects) or CSV (header row using the field names)")
        pause()

    @staticmethod
    def show_functions() -> None:
        print_header("Function Descriptions")
        print("  Regular users : borrow, return, reserve (queue), cancel reservation,")
        print("                  search books, personal circulation records, book status.")
        print(f"                  Borrow limit: {BORROW_LIMITS['user']} books. Loan period: {LOAN_PERIOD_DAYS} days.")
        print("  Administrators: user management, book management, circulation management,")
        print("                  system statistics, data import/export, backup and restore.")
        print(f"                  Borrow limit: {BORROW_LIMITS['admin']} books.")
        print(f"  Low stock     : books with fewer than {LOW_STOCK_THRESHOLD} copies are listed in statistics.")
        print(f"  Default admin : ID '{DEFAULT_ADMIN['student_id']}' (created on first start if no admin exists).")
        pause()

    @staticmethod
    def show_shortcuts() -> None:
        print_header("Shortcut Keys")
        print("  Enter the number shown in a menu, or its shortcut letter.")
        print("  0 or 'back' returns to the previous menu.")
        print("  Type 'cancel' at any input prompt to abort a multi-step form.")
        print("  Confirmation prompts accept 'y' to continue; anything else cancels.")
        pause()


class MainMenu(MenuScreen):
    def __init__(self) -> None:
        super().__init__("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            MenuItem("User Login", "l", self.login),
            MenuItem("User Registration", "r", self.register),
            MenuItem("System Information", "i", self.system_info),
            MenuItem("Help", "h", lambda: HelpMenu().run()),
            MenuItem("Exit System", "q", lambda: None, exits=True),
        ], back_label="Exit System")

    @staticmethod
    def login() -> None:
        print_header("User Login")
        student_id = ask("Student ID", validator.validate_student_id)
        password = ask("Password", validator.validate_password, secret=True)
        ok, message = auth_service.login(student_id, password)
        print(message)
        if not ok:
            return
        try:
            if auth_service.is_admin():
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
            print("You have been logged out.")

    @staticmethod
    def register() -> None:
        print_header("User Registration")
        student_id = ask("Student ID (1-20 letters/digits)", _unique_user_id)
        name = ask("Name (1-20 characters)", validator.validate_name)
        password = ask("Password (6-32 characters)", validator.validate_password, secret=True)
        confirmation = read_password("Confirm password: ")
        if confirmation != password:
            print("Passwords do not match. Registration cancelled.")
            return
        tel = ask("Contact (phone or email)", validator.validate_tel, required=False)
        ok, message = user_service.register_user(student_id, name, password, tel)
        print(message)

    @staticmethod
    def system_info() -> None:
        overview = statistics_service.get_overview()
        print_header("System Information")
        print(f"  Database mode  : {db_mode_manager.mode or 'sqlite'}")
        print(f"  Database file  : {db_manager.db_path}")
        print(f"  Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
        print(f"  Log file       : {os.path.join(FILE_PATHS['log_dir'], 'system.log')}")
        print(f"  Chart folder   : {FILE_PATHS['charts']}")
        print(f"  Backup folder  : {FILE_PATHS['backup']}")
        print(f"  Book titles    : {overview['books']} ({overview['copies']} copies)")
        print(f"  Users          : {overview['users']}")
        print(f"  Active loans   : {overview['active_loans']}")
        print(f"  Reservations   : {overview['reservations']}")
        pause()


class UserMenu(MenuScreen):
    """Regular user functions. Also reachable by administrators."""

    def __init__(self, back_to_admin: bool = False) -> None:
        label = "Back to Administrator Menu" if back_to_admin else "Logout"
        super().__init__("USER MENU", [
            MenuItem("Borrow Book", "b", self.borrow),
            MenuItem("Return Book", "r", self.return_book),
            MenuItem("Reserve Book (queue)", "v", self.reserve),
            MenuItem("Cancel Reservation", "n", self.cancel_reservation),
            MenuItem("Search Books", "s", _search_books_interactive),
            MenuItem("My Circulation Records", "m", self.history),
            MenuItem("Book Status Query", "t", _book_status_interactive),
            MenuItem("Help", "h", lambda: HelpMenu().run()),
            MenuItem(label, "o", lambda: None, exits=True),
        ], back_label=label)

    @staticmethod
    def _student_id() -> Optional[str]:
        user = auth_service.current_user
        if user is None:
            print("Please log in first.")
            return None
        return user["StudentId"]

    def _limit_text(self) -> int:
        return BORROW_LIMITS["admin"] if auth_service.is_admin() else BORROW_LIMITS["user"]

    def borrow(self) -> None:
        student_id = self._student_id()
        if student_id is None:
            return
        print_header("Borrow Book")
        print(f"  Borrowing limit: {self._limit_text()} books. Type 'cancel' to abort.")
        book_id = ask("Book ID")
        _, message = borrow_service.borrow_book(student_id, book_id)
        print(message)

    def return_book(self) -> None:
        student_id = self._student_id()
        if student_id is None:
            return
        print_header("Return Book")
        book_id = ask("Book ID")
        _, message = borrow_service.return_book(student_id, book_id)
        print(message)

    def reserve(self) -> None:
        student_id = self._student_id()
        if student_id is None:
            return
        print_header("Reserve Book")
        print("  Reservations are available only for books that are currently out of stock.")
        book_id = ask("Book ID")
        _, message = borrow_service.reserve_book(student_id, book_id)
        print(message)

    def cancel_reservation(self) -> None:
        student_id = self._student_id()
        if student_id is None:
            return
        print_header("Cancel Reservation")
        book_id = ask("Book ID")
        _, message = borrow_service.cancel_reservation(student_id, book_id)
        print(message)

    def history(self) -> None:
        student_id = self._student_id()
        if student_id is None:
            return
        _print_history(student_id)
        pause()


class AdminMenu(MenuScreen):
    def __init__(self) -> None:
        name = auth_service.current_user["Name"] if auth_service.current_user else ""
        super().__init__(f"ADMINISTRATOR MENU - {name}", [
            MenuItem("User Management", "u", lambda: self._open(UserManagementMenu)),
            MenuItem("Book Management", "g", lambda: self._open(BookManagementMenu)),
            MenuItem("Circulation Management", "c", lambda: self._open(CirculationMenu)),
            MenuItem("System Statistics", "t", lambda: self._open(StatisticsMenu)),
            MenuItem("Data Import/Export & Backup", "d", lambda: self._open(DataMenu)),
            MenuItem("Regular User Functions", "f", self._open_user_functions),
            MenuItem("Help", "h", lambda: HelpMenu().run()),
            MenuItem("Logout", "o", lambda: None, exits=True),
        ], back_label="Logout")

    @staticmethod
    def _open(screen_class) -> None:
        if not auth_service.is_admin():
            print("Permission denied: administrator rights are required.")
            return
        screen_class().run()

    @staticmethod
    def _open_user_functions() -> None:
        if not auth_service.is_admin():
            print("Permission denied: administrator rights are required.")
            return
        UserMenu(back_to_admin=True).run()


# ----- administrator sub-menus -----

class UserManagementMenu(MenuScreen):
    def __init__(self) -> None:
        super().__init__("USER MANAGEMENT", [
            MenuItem("Register New User", "a", self.add_user),
            MenuItem("View All Users", "l", self.list_users),
            MenuItem("View User Details", "v", self.view_user),
            MenuItem("Update User Information", "e", self.update_user),
            MenuItem("Delete User", "x", self.delete_user),
            MenuItem("Change User Role (permissions)", "p", self.change_role),
        ])

    @admin_only
    def add_user(self) -> None:
        print_header("Register New User")
        student_id = ask("Student ID", _unique_user_id)
        name = ask("Name", validator.validate_name)
        password = ask("Password (6-32 characters)", validator.validate_password, secret=True)
        tel = ask("Contact", validator.validate_tel, required=False)
        ok, message = user_service.register_user(student_id, name, password, tel)
        print(message)
        if ok and confirm("Grant administrator privileges to this user?"):
            _, role_message = user_service.set_user_role(student_id, True)
            print(role_message)

    @admin_only
    def list_users(self) -> None:
        users = user_service.get_all_users()
        print_header(f"All Users ({len(users)})")
        print_table(_user_rows(users), USER_COLUMNS)
        pause()

    @admin_only
    def view_user(self) -> None:
        student_id = ask("Student ID")
        user = user_service.get_user_by_id(student_id)
        if not user:
            print("User not found.")
            return
        print_header(f"User Details - {student_id}")
        print(f"  Name       : {user['Name']}")
        print(f"  Role       : {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
        print(f"  Contact    : {user['tel'] or '-'}")
        print(f"  Created    : {user['CreateTime']}")
        print(f"  Updated    : {user['UpdateTime']}")
        _print_history(student_id)
        pause()

    @admin_only
    def update_user(self) -> None:
        student_id = ask("Student ID to update")
        user = user_service.get_user_by_id(student_id)
        if not user:
            print("User not found.")
            return
        print("Press Enter to keep the current value.")
        name = ask(f"Name [{user['Name']}]", validator.validate_name, required=False)
        tel = ask(f"Contact [{user['tel'] or ''}]", validator.validate_tel, required=False)
        password = ask("New password", validator.validate_password, required=False, secret=True)
        ok, message = user_service.update_user(student_id, name=name, tel=tel, password=password)
        print(message)

    @admin_only
    def delete_user(self) -> None:
        student_id = ask("Student ID to delete")
        user = user_service.get_user_by_id(student_id)
        if not user:
            print("User not found.")
            return
        print(f"You are about to delete user '{user['Name']}' (ID: {student_id}).")
        if not confirm("Are you sure you want to delete this user?"):
            print("Deletion cancelled.")
            return
        _, message = user_service.delete_user(student_id)
        print(message)

    @admin_only
    def change_role(self) -> None:
        student_id = ask("Student ID")
        user = user_service.get_user_by_id(student_id)
        if not user:
            print("User not found.")
            return
        is_admin = int(user["IsAdmin"] or 0) == 1
        target = "regular user" if is_admin else "administrator"
        if not confirm(f"Change '{student_id}' to {target}?"):
            print("Role change cancelled.")
            return
        _, message = user_service.set_user_role(student_id, not is_admin)
        print(message)


class BookManagementMenu(MenuScreen):
    def __init__(self) -> None:
        super().__init__("BOOK MANAGEMENT", [
            MenuItem("Add New Book", "a", self.add_book),
            MenuItem("Update Book Information", "e", self.update_book),
            MenuItem("Delete Book", "x", self.delete_book),
            MenuItem("Search Books", "s", _search_books_interactive),
            MenuItem("View Book Details & Status", "v", self.view_book),
            MenuItem("List All Books", "l", self.list_books),
        ])

    @admin_only
    def add_book(self) -> None:
        print_header("Add New Book")
        book_id = ask("Book ID (unique, 1-30 letters/digits/hyphens)", _unique_book_id)
        title = ask("Title (1-30 characters)", validator.validate_book_name)
        author = ask("Author (1-20 characters)", validator.validate_author)
        category = ask("Category (1-10 characters)", validator.validate_category, required=False)
        publisher = ask("Publisher (1-30 characters)", validator.validate_publisher, required=False)
        publish_time = ask("Publication date (YYYY-MM-DD)", validator.validate_date, required=False)
        stock = ask("Stock quantity (non-negative integer)", validator.validate_stock)
        _, message = book_service.add_book(title, book_id, author, category, publisher,
                                           publish_time, int(stock))
        print(message)

    @admin_only
    def update_book(self) -> None:
        book_id = ask("Book ID to update")
        book = book_service.get_book_by_id(book_id)
        if not book:
            print("Book not found.")
            return
        print("Press Enter to keep the current value.")
        title = ask(f"Title [{book['BookName']}]", validator.validate_book_name, required=False)
        author = ask(f"Author [{book['Auth']}]", validator.validate_author, required=False)
        category = ask(f"Category [{book['Category'] or ''}]", validator.validate_category, required=False)
        publisher = ask(f"Publisher [{book['Publisher'] or ''}]", validator.validate_publisher, required=False)
        publish_time = ask(f"Publication date [{book['PublishTime'] or ''}]",
                           validator.validate_date, required=False)
        stock = ask(f"Stock quantity [{book['NumStorage']}]", validator.validate_stock, required=False)
        _, message = book_service.update_book(
            book_id, book_name=title, auth=author, category=category, publisher=publisher,
            publish_time=publish_time, num_storage=int(stock) if stock is not None else None,
        )
        print(message)

    @admin_only
    def delete_book(self) -> None:
        book_id = ask("Book ID to delete")
        book = book_service.get_book_by_id(book_id)
        if not book:
            print("Book not found.")
            return
        print(f"You are about to delete '{book['BookName']}' (ID: {book_id}).")
        if not confirm("Are you sure you want to delete this book?"):
            print("Deletion cancelled.")
            return
        _, message = book_service.delete_book(book_id)
        print(message)

    @admin_only
    def view_book(self) -> None:
        book_id = ask("Book ID")
        _show_book_status(book_id)
        pause()

    @admin_only
    def list_books(self) -> None:
        books = book_service.get_all_books()
        print_header(f"All Books ({len(books)})")
        print_table(books, BOOK_COLUMNS)
        pause()


class CirculationMenu(MenuScreen):
    def __init__(self) -> None:
        super().__init__("CIRCULATION MANAGEMENT", [
            MenuItem("Active Loans", "l", self.active_loans),
            MenuItem("Reservation Queues", "q", self.queues),
            MenuItem("Member Circulation Records", "h", self.member_history),
            MenuItem("Force Return (on behalf of user)", "r", self.force_return),
        ])

    @admin_only
    def active_loans(self) -> None:
        loans = borrow_service.get_active_loans()
        print_header(f"Active Loans ({len(loans)})")
        print_table(loans, [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                            ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
                            ("Overdue", "Overdue")])
        pause()

    @admin_only
    def queues(self) -> None:
        queues = borrow_service.get_reservation_queues()
        print_header("Reservation Queues")
        print_table(queues, [("BookId", "Book ID"), ("BookName", "Title"),
                             ("QueuePosition", "Queue No."), ("StudentId", "Student ID"), ("Name", "Name")])
        pause()

    @admin_only
    def member_history(self) -> None:
        student_id = ask("Student ID")
        _print_history(student_id)
        pause()

    @admin_only
    def force_return(self) -> None:
        student_id = ask("Student ID")
        book_id = ask("Book ID")
        _, message = borrow_service.return_book(student_id, book_id)
        print(message)


class StatisticsMenu(MenuScreen):
    def __init__(self) -> None:
        super().__init__("SYSTEM STATISTICS", [
            MenuItem("Overview (totals, loans, reservations)", "o", self.overview),
            MenuItem("Low Stock Books", "s", self.low_stock),
            MenuItem("Circulation Frequency", "f", self.frequency),
            MenuItem("Generate Statistical Charts (PNG)", "c", self.charts),
        ])

    @admin_only
    def overview(self) -> None:
        data = statistics_service.get_overview()
        print_header("System Overview")
        print(f"  Total book titles   : {data['books']}")
        print(f"  Total copies        : {data['copies']}")
        print(f"  Total users         : {data['users']}")
        print(f"  Current loans       : {data['active_loans']}")
        print(f"  Current reservations: {data['reservations']}")
        pause()

    @admin_only
    def low_stock(self) -> None:
        books = statistics_service.get_low_stock_books(LOW_STOCK_THRESHOLD)
        print_header(f"Books with stock below {LOW_STOCK_THRESHOLD}")
        print_table(books, [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Current Stock")])
        pause()

    @admin_only
    def frequency(self) -> None:
        rows = statistics_service.get_circulation_frequency()
        print_header("Circulation Frequency (sorted, highest first)")
        print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Borrows")])
        pause()

    @admin_only
    def charts(self) -> None:
        bar = chart_generator.generate_circulation_bar_chart()
        pie = chart_generator.generate_book_status_pie_chart()
        print_header("Chart Generation")
        print(f"  Bar chart : {bar or 'not generated (no data)'}")
        print(f"  Pie chart : {pie or 'not generated (no data)'}")
        pause()


class DataMenu(MenuScreen):
    def __init__(self) -> None:
        super().__init__("DATA IMPORT/EXPORT & BACKUP", [
            MenuItem("Export Users (CSV)", "u", self.export_users),
            MenuItem("Export Books (JSON)", "b", self.export_books),
            MenuItem("Import Users (JSON or CSV)", "i", self.import_users),
            MenuItem("Import Books (JSON or CSV)", "m", self.import_books),
            MenuItem("Back Up Database Now", "k", self.backup_now),
            MenuItem("Restore Database from Backup", "r", self.restore),
            MenuItem("Clear Old Chart Files (30+ days)", "c", self.clear_charts),
            MenuItem("View Recent System Log", "g", self.view_log),
        ])

    @admin_only
    def export_users(self) -> None:
        path = ask("Output file path (Enter for default location)", required=False)
        _, message = data_io_service.export_users_csv(path)
        print(message)

    @admin_only
    def export_books(self) -> None:
        path = ask("Output file path (Enter for default location)", required=False)
        _, message = data_io_service.export_books_json(path)
        print(message)

    @admin_only
    def import_users(self) -> None:
        path = ask("Path to .json or .csv file")
        _, message = data_io_service.import_users(path)
        print(message)

    @admin_only
    def import_books(self) -> None:
        path = ask("Path to .json or .csv file")
        _, message = data_io_service.import_books(path)
        print(message)

    @admin_only
    def backup_now(self) -> None:
        target = backup_service.backup_database()
        print(f"Backup created: {target}" if target else "Backup failed. See logs/system.log.")

    @admin_only
    def restore(self) -> None:
        backups = backup_service.list_backups()
        if not backups:
            print("No backup files found in data/backup.")
            return
        print("Available backups:")
        for path in backups:
            print(f"  {path}")
        path = ask("Backup file to restore (full path)")
        if not confirm("This will overwrite the current database. Continue?"):
            print("Restore cancelled.")
            return
        if backup_service.restore_database(path):
            print("Database restored successfully.")
        else:
            print("Restore failed. The file may be missing or invalid.")

    @admin_only
    def clear_charts(self) -> None:
        removed = chart_generator.cleanup_old_charts()
        print(f"Removed {removed} old chart file(s).")

    @admin_only
    def view_log(self) -> None:
        lines = read_recent_logs(30)
        print_header("Recent System Log")
        if lines is None:
            print("Could not read the log file (it may not exist yet, or permission is denied).")
        elif not lines:
            print("The log file is empty.")
        else:
            for line in lines:
                print(line)
        pause()
