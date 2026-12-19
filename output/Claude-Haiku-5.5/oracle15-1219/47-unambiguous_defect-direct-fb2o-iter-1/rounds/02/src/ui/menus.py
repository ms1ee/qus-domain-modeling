"""Multi-level command-line menus with shortcut keys, input validation and confirmations.

Global shortcuts: 'h' = help, '0' or 'x' = back to the previous menu.
Every menu item can be selected by its number or its letter shortcut.
"""
import getpass
import os

from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, BORROW_LIMITS, FILE_PATHS, LOAN_PERIOD_DAYS, BACKUP_INTERVAL_HOURS
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.data_io import data_io
from utils.database import DatabaseError, report_database_status
from utils.encrypt import encryptor
from utils.logger import log_error, read_recent_log_lines
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("Auth", "Author", 14),
    ("Category", "Category", 10), ("Publisher", "Publisher", 16), ("PublishTime", "Pub. date", 11),
    ("NumStorage", "Stock", 6), ("NumCanBorrow", "Avail.", 6), ("NumBookinged", "Reserved", 9),
]

HELP_INPUT = f"""
Input format instructions:
  Student ID : 4-12 letters or digits, no spaces or symbols (e.g. 2023001 or admin).
  Name       : 1-20 characters; Chinese or English letters, spaces, '.', ''' and '-'.
  Password   : 6-20 characters, no spaces; mixing letters and digits is recommended.
  Contact    : optional; a phone number (digits, +, -, spaces, brackets) or an e-mail address.
  Book ID    : 1-30 letters, digits or hyphens (ISBN style recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD, must be a real calendar date (e.g. 2024-03-15).
  Stock      : a non-negative whole number.
Type 'cancel' at any prompt to abort the current operation.
"""

HELP_FUNCTIONS = f"""
Function descriptions:
  Regular users: borrow (up to {BORROW_LIMITS['user']} books at a time), return, reserve an out-of-stock
  book (queue), cancel a reservation, search books, view personal records and change password.
  Loans last {LOAN_PERIOD_DAYS} days; overdue loans are flagged in 'My records'.
  Administrators: user management (view/edit/delete/roles), book management (add/update/delete,
  status), circulation management (all loans, borrow/return on behalf of a user; limit {BORROW_LIMITS['admin']}),
  statistics with charts (saved to data/charts), data import/export (JSON/CSV), backup and
  restore (data/backup), periodic automatic backup and the system log (logs/system.log).
  The default administrator account has student ID 'admin'; change its password after first login.
"""

HELP_SHORTCUTS = """
Shortcut keys:
  Any menu : number OR letter shortcut shown in [brackets] selects an option.
             'h' opens help, '0' or 'x' goes back to the previous menu.
  Main menu: 'l' login, 'r' register, 's' search books, 'i' system information,
             'h' help, 'q' exit the system.
  Login-free search and help are always available from the main menu.
"""


class ExitApp(Exception):
    """Raised to leave the whole application."""


class Cancelled(Exception):
    """Raised when the user types 'cancel' at a prompt."""


def _read(prompt, secret=False):
    try:
        return getpass.getpass(prompt) if secret else input(prompt)
    except EOFError:
        raise ExitApp()


def _input(prompt):
    return _read(prompt, secret=False)


def _ask(label, validate=None, allow_empty=False, secret=False):
    """Prompt until a valid value is entered. Returns None for an allowed empty answer."""
    while True:
        raw = _read(f"  {label}: ", secret=secret)
        value = raw if secret else raw.strip()
        if not secret and value.lower() == "cancel":
            raise Cancelled()
        if value == "":
            if allow_empty:
                return None
            print("  ! This field is required (type 'cancel' to abort).")
            continue
        if validate is not None:
            ok, msg = validate(value)
            if not ok:
                print(f"  ! {msg}")
                continue
        return value


def _confirm(message):
    answer = _input(f"  {message} Type 'y' to confirm, anything else to cancel: ").strip().lower()
    return answer == "y"


def _header(title):
    print("\n" + "=" * 64)
    print(f"  {title}")
    print("=" * 64)


def _report(ok, message):
    print(("  [OK] " if ok else "  [FAILED] ") + message)


def _print_table(rows, columns):
    if not rows:
        print("  (no records)")
        return
    header = "  ".join(f"{title:<{width}}" for _, title, width in columns)
    print("  " + header)
    print("  " + "-" * len(header))
    for row in rows:
        cells = []
        for key, _, width in columns:
            value = row.get(key)
            text = "" if value is None else str(value)
            if len(text) > width:
                text = text[: width - 1] + "~"
            cells.append(f"{text:<{width}}")
        print("  " + "  ".join(cells))
    print(f"  Total: {len(rows)} record(s)")


def show_help():
    topics = {"1": ("Input format instructions", HELP_INPUT),
              "2": ("Function descriptions", HELP_FUNCTIONS),
              "3": ("Shortcut keys", HELP_SHORTCUTS)}
    while True:
        _header("HELP")
        for key, (title, _) in topics.items():
            print(f"  {key}. {title}")
        print("  0. Back")
        choice = _input("  Select a help topic: ").strip().lower()
        if choice in ("0", "x", ""):
            return
        if choice in topics:
            print(topics[choice][1])
            _input("  Press Enter to continue...")
        else:
            print("  ! Invalid option.")


def _loan_rows(rows):
    result = []
    for row in rows:
        item = dict(row)
        item["due"] = borrow_service.get_due_date(row["BorrowTime"])
        item["status"] = "OVERDUE" if borrow_service.is_overdue(row["BorrowTime"], 1) else "On loan"
        result.append(item)
    return result


def _search_keyword(value):
    return validator.validate_text(value, "Search keyword", 1, 30)


def _positive_index(limit):
    def check(value):
        if value.isdigit() and 1 <= int(value) <= limit:
            return True, ""
        return False, f"Enter a number between 1 and {limit}."
    return check


class MenuApp:
    # ----- framework -----------------------------------------------------
    def run(self):
        try:
            self._run_menu("MAIN MENU", self._main_items(), back_label="Exit system")
        except ExitApp:
            pass
        print("\nThank you for using the Library Management System. Goodbye!")

    def _run_menu(self, title, items, back_label="Back"):
        while True:
            _header(title)
            if auth_service.is_logged_in():
                print(f"  Logged in as: {auth_service.current_user['Name']} "
                      f"({auth_service.current_user['StudentId']})")
            for number, key, label, _ in items:
                print(f"  {number}. {label:<38} [{key}]")
            print(f"  0. {back_label:<38} [0 / x]")
            print("  Shortcut: h = help")
            choice = _input("  Select an option: ").strip().lower()
            if choice in ("0", "x"):
                return
            if choice == "h":
                show_help()
                continue
            if not choice:
                continue
            for number, key, _, handler in items:
                if choice in (number, key):
                    self._execute(handler)
                    break
            else:
                print("  ! Invalid option. Try again.")

    def _execute(self, handler):
        try:
            handler()
        except Cancelled:
            print("  Operation cancelled.")
        except ExitApp:
            raise
        except DatabaseError:
            print("  A database error occurred; the operation was not completed.")
        except Exception as exc:  # Last-resort protection: the program must not crash.
            log_error("menu", repr(exc))
            print("  An unexpected error occurred. Details were written to the system log.")

    def _current_sid(self):
        return auth_service.current_user["StudentId"]

    # ----- main menu -----------------------------------------------------
    def _main_items(self):
        return [
            ("1", "l", "Login", self.login_flow),
            ("2", "r", "Register new account", self.register_flow),
            ("3", "s", "Search books", self.public_search),
            ("4", "i", "System information", self.system_info),
            ("5", "h", "Help", show_help),
            ("6", "q", "Exit system", self.exit_app),
        ]

    def exit_app(self):
        if _confirm("Exit the system?"):
            raise ExitApp()

    def login_flow(self):
        print("\n-- Login --")
        sid = _ask("Student ID", validator.validate_student_id)
        pwd = _ask("Password", secret=True)
        ok, msg = auth_service.login(sid, pwd)
        _report(ok, msg)
        if not ok:
            return
        try:
            if auth_service.is_admin():
                self.admin_menu()
            else:
                self.user_menu()
        finally:
            auth_service.logout()
            print("  You have been logged out.")

    def register_flow(self):
        print("\n-- Register a new account --")
        sid = _ask("Student ID (4-12 letters/digits)", validator.validate_student_id)
        name = _ask("Name (1-20 characters)", validator.validate_name)
        while True:
            pwd = _ask("Password (6-20 characters)", validator.validate_password, secret=True)
            confirm = _ask("Confirm password", secret=True)
            if pwd == confirm:
                break
            print("  ! Passwords do not match, please try again.")
        tel = _ask("Contact (optional: phone or e-mail)", validator.validate_tel, allow_empty=True)
        ok, msg = user_service.register_user(sid, name, pwd, tel)
        _report(ok, msg)

    def public_search(self):
        print("\n-- Search books --")
        print("  1. Title (fuzzy match)      2. Author (exact)      3. Category (exact)")
        print("  4. Book ID (exact)          5. Publisher (exact)")
        choice = _input("  Choose a search type (Enter to cancel): ").strip()
        if not choice:
            return
        if choice == "4":
            bid = _ask("Book ID", validator.validate_book_id)
            rows = book_service.search_by_book_id(bid)
        elif choice == "1":
            rows = book_service.search_by_title(_ask("Title keyword", _search_keyword))
        elif choice == "2":
            rows = book_service.search_by_author(_ask("Author name", _search_keyword))
        elif choice == "3":
            rows = book_service.search_by_category(_ask("Category", _search_keyword))
        elif choice == "5":
            rows = book_service.search_by_publisher(_ask("Publisher", _search_keyword))
        else:
            print("  ! Invalid search type.")
            return
        _print_table(rows, BOOK_COLUMNS)

    def system_info(self):
        _header("SYSTEM INFORMATION")
        print(f"  Version          : {APP_VERSION}")
        print(f"  Database mode    : {db_mode_manager.current_mode}")
        print(f"  Database file    : {FILE_PATHS['db_file']}")
        print(f"  Log file         : {FILE_PATHS['log_file']}")
        print(f"  Charts directory : {FILE_PATHS['chart_dir']}")
        print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
        print(f"  Periodic backup  : {'on' if backup_manager.is_periodic_running() else 'off'} "
              f"(every {BACKUP_INTERVAL_HOURS} hours when on)")
        report_database_status()
        summary = stats_service.get_summary()
        print("\n  Quick statistics:")
        print(f"    Book titles: {summary['total_books']}   Copies: {summary['total_copies']}   "
              f"Users: {summary['total_users']}")
        print(f"    Active loans: {summary['active_loans']}   Reservations: {summary['active_reservations']}")

    # ----- regular user menu ---------------------------------------------
    def user_menu(self):
        self._run_menu("USER MENU", self._user_items(), back_label="Logout / back")

    def _user_items(self):
        return [
            ("1", "b", "Borrow a book", self.borrow_flow),
            ("2", "r", "Return a book", self.return_flow),
            ("3", "v", "Reserve an out-of-stock book", self.reserve_flow),
            ("4", "c", "Cancel a reservation", self.cancel_reservation_flow),
            ("5", "s", "Search books", self.public_search),
            ("6", "m", "My records (loans/history/queue)", self.my_records),
            ("7", "p", "Change password", self.change_password_flow),
        ]

    def borrow_flow(self):
        print("\n-- Borrow a book --")
        bid = _ask("Book ID", validator.validate_book_id)
        ok, msg = borrow_service.borrow_book(self._current_sid(), bid)
        _report(ok, msg)

    def return_flow(self):
        print("\n-- Return a book --")
        bid = _ask("Book ID", validator.validate_book_id)
        ok, msg = borrow_service.return_book(self._current_sid(), bid)
        _report(ok, msg)

    def reserve_flow(self):
        print("\n-- Reserve a book --")
        bid = _ask("Book ID", validator.validate_book_id)
        ok, msg = borrow_service.reserve_book(self._current_sid(), bid)
        _report(ok, msg)

    def cancel_reservation_flow(self):
        print("\n-- Cancel a reservation --")
        bid = _ask("Book ID", validator.validate_book_id)
        ok, msg = borrow_service.cancel_reservation(self._current_sid(), bid)
        _report(ok, msg)

    def my_records(self):
        sid = self._current_sid()
        print("\n-- Currently borrowed --")
        _print_table(_loan_rows(borrow_service.get_user_loans(sid)), [
            ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 11),
            ("due", "Due date", 11), ("status", "Status", 10)])
        print("\n-- Reservation queue --")
        _print_table(borrow_service.get_user_reservations(sid), [
            ("QueueNo", "Queue #", 8), ("BookId", "Book ID", 14), ("BookName", "Title", 30)])
        print("\n-- Returned history --")
        _print_table(borrow_service.get_user_history(sid), [
            ("BookId", "Book ID", 14), ("BookName", "Title", 26), ("BorrowTime", "Borrowed", 11),
            ("ReturnTime", "Returned", 11)])

    def change_password_flow(self):
        print("\n-- Change password --")
        current = _ask("Current password", secret=True)
        if encryptor.md5_hash(current) != auth_service.current_user["Password"]:
            _report(False, "Current password is incorrect.")
            return
        new_pwd = _ask("New password (6-20 characters)", validator.validate_password, secret=True)
        if _ask("Confirm new password", secret=True) != new_pwd:
            _report(False, "Passwords do not match.")
            return
        ok, msg = user_service.update_user(self._current_sid(), password=new_pwd)
        _report(ok, msg)
        if ok:
            auth_service.current_user = user_service.get_user_by_id(self._current_sid())

    # ----- administrator menu --------------------------------------------
    def admin_menu(self):
        items = [
            ("1", "u", "User management", self.user_management_menu),
            ("2", "k", "Book management", self.book_management_menu),
            ("3", "o", "Circulation management", self.circulation_menu),
            ("4", "t", "System statistics", self.stats_menu),
            ("5", "d", "Data import / export", self.data_menu),
            ("6", "g", "Backup and recovery", self.backup_menu),
            ("7", "l", "View system log", self.show_logs),
            ("8", "f", "Regular user functions", self.user_menu),
        ]
        self._run_menu("ADMINISTRATOR MENU", items, back_label="Logout / back")

    # User management
    def user_management_menu(self):
        items = [
            ("1", "l", "List all users", self.list_users),
            ("2", "v", "View user details", self.view_user),
            ("3", "e", "Edit user information", self.edit_user),
            ("4", "d", "Delete user", self.delete_user_flow),
            ("5", "r", "Change user role (permissions)", self.change_role_flow),
            ("6", "n", "Register new user", self.register_flow),
        ]
        self._run_menu("USER MANAGEMENT", items)

    def list_users(self):
        users = user_service.get_all_users()
        for user in users:
            user["role"] = "Admin" if user["IsAdmin"] else "User"
        _print_table(users, [("StudentId", "Student ID", 14), ("Name", "Name", 16),
                             ("role", "Role", 7), ("tel", "Contact", 20),
                             ("CreateTime", "Created", 19)])

    def view_user(self):
        sid = _ask("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            _report(False, "User not found.")
            return
        print(f"  Student ID : {user['StudentId']}")
        print(f"  Name       : {user['Name']}")
        print(f"  Role       : {'Administrator' if user['IsAdmin'] else 'Regular user'}")
        print(f"  Contact    : {user['tel'] or '-'}")
        print(f"  Created    : {user['CreateTime']}")
        print(f"  Updated    : {user['UpdateTime']}")
        print(f"  Active loans: {len(borrow_service.get_user_loans(sid))}")

    def edit_user(self):
        sid = _ask("Student ID to edit", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            _report(False, "User not found.")
            return
        print("  Leave a field empty to keep its current value.")
        name = _ask(f"New name [{user['Name']}]", validator.validate_name, allow_empty=True)
        tel = _ask(f"New contact [{user['tel'] or '-'}]", validator.validate_tel, allow_empty=True)
        pwd = _ask("New password", validator.validate_password, allow_empty=True, secret=True)
        if name is None and tel is None and pwd is None:
            print("  No changes were entered.")
            return
        ok, msg = user_service.update_user(sid, name=name, password=pwd, tel=tel)
        _report(ok, msg)

    def delete_user_flow(self):
        sid = _ask("Student ID to delete", validator.validate_student_id)
        if sid == self._current_sid():
            _report(False, "You cannot delete the account you are logged in with.")
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            _report(False, "User not found.")
            return
        print(f"  About to delete user {sid} ({user['Name']}). Their reservations will be removed.")
        if not _confirm("This action cannot be undone."):
            print("  Deletion cancelled.")
            return
        ok, msg = user_service.delete_user(sid)
        _report(ok, msg)

    def change_role_flow(self):
        sid = _ask("Student ID", validator.validate_student_id)
        if sid == self._current_sid():
            _report(False, "You cannot change your own role.")
            return
        role = _ask("New role: 1 = administrator, 0 = regular user",
                    lambda v: (v in ("0", "1"), "Enter 0 or 1."))
        ok, msg = user_service.set_user_role(sid, role == "1")
        _report(ok, msg)

    # Book management
    def book_management_menu(self):
        items = [
            ("1", "a", "Add a book", self.add_book_flow),
            ("2", "e", "Update book information", self.update_book_flow),
            ("3", "d", "Delete a book", self.delete_book_flow),
            ("4", "s", "Search books", self.public_search),
            ("5", "l", "List all books", self.list_all_books),
            ("6", "i", "Book status (loans and queue)", self.book_status_flow),
        ]
        self._run_menu("BOOK MANAGEMENT", items)

    def add_book_flow(self):
        print("\n-- Add a book (all fields; Enter skips optional fields) --")
        name = _ask("Title (1-30 characters)", validator.validate_book_name)
        bid = _ask("Book ID (letters/digits/hyphen)", validator.validate_book_id)
        author = _ask("Author (1-20 characters)", validator.validate_author)
        category = _ask("Category (optional, up to 10)", validator.validate_category, allow_empty=True)
        publisher = _ask("Publisher (optional, up to 30)", validator.validate_publisher, allow_empty=True)
        publish = _ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, allow_empty=True)
        stock = _ask("Stock quantity (non-negative integer)", validator.validate_stock)
        ok, msg = book_service.add_book(name, bid, author, category, publisher, publish, stock)
        _report(ok, msg)

    def update_book_flow(self):
        bid = _ask("Book ID to update", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            _report(False, "Book not found.")
            return
        _print_table([book], BOOK_COLUMNS)
        print("  Leave a field empty to keep its current value.")
        name = _ask(f"New title [{book['BookName']}]", validator.validate_book_name, allow_empty=True)
        author = _ask(f"New author [{book['Auth']}]", validator.validate_author, allow_empty=True)
        category = _ask(f"New category [{book['Category'] or '-'}]", validator.validate_category, allow_empty=True)
        publisher = _ask(f"New publisher [{book['Publisher'] or '-'}]", validator.validate_publisher, allow_empty=True)
        publish = _ask(f"New publication date [{book['PublishTime'] or '-'}]", validator.validate_date, allow_empty=True)
        stock = _ask(f"New stock quantity [{book['NumStorage']}]", validator.validate_stock, allow_empty=True)
        if all(value is None for value in (name, author, category, publisher, publish, stock)):
            print("  No changes were entered.")
            return
        ok, msg = book_service.update_book(
            bid, book_name=name, auth=author, category=category, publisher=publisher,
            publish_time=publish, num_storage=int(stock) if stock is not None else None)
        _report(ok, msg)

    def delete_book_flow(self):
        bid = _ask("Book ID to delete", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            _report(False, "Book not found.")
            return
        print(f"  About to delete '{book['BookName']}' by {book['Auth']} (ID {bid}).")
        if not _confirm("This action cannot be undone."):
            print("  Deletion cancelled.")
            return
        ok, msg = book_service.delete_book(bid)
        _report(ok, msg)

    def list_all_books(self):
        _print_table(book_service.get_all_books(), BOOK_COLUMNS)

    def book_status_flow(self):
        bid = _ask("Book ID", validator.validate_book_id)
        status = book_service.get_book_status(bid)
        if status is None:
            _report(False, "Book not found.")
            return
        _print_table([status["book"]], BOOK_COLUMNS)
        print("\n  Current loans:")
        _print_table(status["loans"], [("StudentId", "Student ID", 14), ("Name", "Name", 16),
                                       ("BorrowTime", "Borrowed", 11)])
        print("\n  Reservation queue:")
        _print_table(status["reservations"], [("QueueNo", "Queue #", 8), ("StudentId", "Student ID", 14),
                                              ("Name", "Name", 16)])

    # Circulation management
    def circulation_menu(self):
        items = [
            ("1", "l", "List all active loans", self.list_active_loans),
            ("2", "b", "Borrow a book for a user", self.admin_borrow_flow),
            ("3", "r", "Return a book for a user", self.admin_return_flow),
            ("4", "q", "Show reservation queue of a book", self.show_reservation_queue),
            ("5", "c", "Cancel a user's reservation", self.admin_cancel_reservation_flow),
        ]
        self._run_menu("CIRCULATION MANAGEMENT", items)

    def list_active_loans(self):
        rows = _loan_rows(borrow_service.get_all_active_loans())
        _print_table(rows, [("StudentId", "Student ID", 14), ("Name", "Name", 12),
                            ("BookId", "Book ID", 14), ("BookName", "Title", 22),
                            ("BorrowTime", "Borrowed", 11), ("due", "Due date", 11),
                            ("status", "Status", 10)])

    def admin_borrow_flow(self):
        sid = _ask("Student ID", validator.validate_student_id)
        bid = _ask("Book ID", validator.validate_book_id)
        ok, msg = borrow_service.borrow_book(sid, bid)
        _report(ok, msg)

    def admin_return_flow(self):
        sid = _ask("Student ID", validator.validate_student_id)
        bid = _ask("Book ID", validator.validate_book_id)
        ok, msg = borrow_service.return_book(sid, bid)
        _report(ok, msg)

    def show_reservation_queue(self):
        bid = _ask("Book ID", validator.validate_book_id)
        _print_table(borrow_service.get_reservation_queue(bid),
                     [("QueueNo", "Queue #", 8), ("StudentId", "Student ID", 14), ("Name", "Name", 16)])

    def admin_cancel_reservation_flow(self):
        sid = _ask("Student ID", validator.validate_student_id)
        bid = _ask("Book ID", validator.validate_book_id)
        ok, msg = borrow_service.cancel_reservation(sid, bid)
        _report(ok, msg)

    # Statistics
    def stats_menu(self):
        items = [
            ("1", "s", "Overall summary", self.show_summary),
            ("2", "w", "Low-stock books (< 3 copies)", self.show_low_stock),
            ("3", "f", "Circulation frequency ranking", self.show_frequency),
            ("4", "c", "Generate statistical charts (PNG)", self.make_charts),
        ]
        self._run_menu("SYSTEM STATISTICS", items)

    def show_summary(self):
        summary = stats_service.get_summary()
        labels = [("total_books", "Total book titles"), ("total_copies", "Total copies in stock"),
                  ("total_users", "Registered users"), ("active_loans", "Current loans"),
                  ("overdue_loans", "Overdue loans"), ("active_reservations", "Current reservations"),
                  ("low_stock_books", "Low-stock titles (< 3 copies)")]
        for key, label in labels:
            print(f"  {label:<30}: {summary[key]}")

    def show_low_stock(self):
        _print_table(stats_service.get_low_stock_books(),
                     [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("NumStorage", "Stock", 8)])

    def show_frequency(self):
        rows = stats_service.get_circulation_frequency()
        _print_table(rows, [("BookId", "Book ID", 14), ("BookName", "Title", 30),
                            ("times", "Times borrowed", 14)])

    def make_charts(self):
        paths = stats_service.generate_charts()
        if not paths:
            print("  No chart was generated (no data or a chart error; see the log).")
            return
        for path in paths:
            _report(True, f"Chart saved: {path}")

    # Data import / export
    def data_menu(self):
        items = [
            ("1", "u", "Export user data (CSV)", self.export_users),
            ("2", "b", "Export book data (JSON)", self.export_books),
            ("3", "i", "Import books (JSON or CSV)", self.import_books_flow),
            ("4", "m", "Import users (JSON or CSV)", self.import_users_flow),
        ]
        self._run_menu("DATA IMPORT / EXPORT", items)

    def export_users(self):
        path = data_io.export_users_csv()
        _report(path is not None, f"Users exported to {path}" if path else "Export failed; see the log.")

    def export_books(self):
        path = data_io.export_books_json()
        _report(path is not None, f"Books exported to {path}" if path else "Export failed; see the log.")

    def import_books_flow(self):
        path = _ask("Path to a .json or .csv file").strip('"')
        ok, msg = data_io.import_books(path)
        _report(ok, msg)

    def import_users_flow(self):
        path = _ask("Path to a .json or .csv file").strip('"')
        ok, msg = data_io.import_users(path)
        _report(ok, msg)

    # Backup and recovery
    def backup_menu(self):
        items = [
            ("1", "c", "Create a backup now", self.create_backup),
            ("2", "l", "List backups", self.list_backups_flow),
            ("3", "r", "Restore from a backup", self.restore_backup_flow),
            ("4", "p", "Toggle periodic automatic backup", self.toggle_periodic_backup),
        ]
        self._run_menu("BACKUP AND RECOVERY", items)

    def create_backup(self):
        path = backup_manager.backup_database()
        _report(path is not None, f"Backup saved to {path}" if path else "Backup failed; see the log.")

    def list_backups_flow(self):
        paths = backup_manager.list_backups()
        if not paths:
            print("  No backup files found in data/backup.")
            return
        for index, path in enumerate(paths, start=1):
            print(f"  {index}. {os.path.basename(path)}")

    def restore_backup_flow(self):
        paths = backup_manager.list_backups()
        if not paths:
            print("  No backup files found in data/backup.")
            return
        self.list_backups_flow()
        choice = _ask(f"Backup number to restore (1-{len(paths)})", _positive_index(len(paths)))
        if not _confirm("This overwrites the current database (a safety backup is made first)."):
            print("  Restore cancelled.")
            return
        ok = backup_manager.restore_database(paths[int(choice) - 1])
        _report(ok, "Database restored successfully." if ok else "Restore failed; see the log.")

    def toggle_periodic_backup(self):
        if backup_manager.is_periodic_running():
            backup_manager.stop_periodic_backup()
            _report(True, "Periodic automatic backup stopped.")
        else:
            backup_manager.start_periodic_backup()
            _report(True, f"Periodic automatic backup started (every {BACKUP_INTERVAL_HOURS} hours).")

    def show_logs(self):
        lines = read_recent_log_lines(40)
        if lines is None:
            print("  Log file is not available yet or could not be read.")
            return
        if not lines:
            print("  The log file is empty.")
            return
        for line in lines:
            print("  " + line)
