"""Multi-level command-line menus for the Library Management System."""
import os

from config.database_mode import db_mode_manager
from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    CancelInput,
    Menu,
    MenuItem,
    confirm,
    print_header,
    print_pairs,
    print_result,
    print_table,
    prompt_field,
)
from utils.backup import backup_manager
from utils.database import TABLES, db_manager
from utils.logger import get_recent_logs
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("Auth", "Author", 14),
    ("Category", "Category", 10), ("Publisher", "Publisher", 16), ("PublishTime", "Published", 10),
    ("NumStorage", "Stock", 6), ("NumCanBorrow", "Avail", 6), ("NumBookinged", "Reserved", 8),
]
LOAN_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("BorrowTime", "Borrowed", 12),
    ("DueDate", "Due", 12), ("Overdue", "Overdue", 8),
]
ADMIN_LOAN_COLUMNS = [("StudentId", "Student ID", 12)] + LOAN_COLUMNS
RESERVATION_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("BookingState", "Queue #", 8),
    ("BorrowTime", "Reserved", 12),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("BorrowTime", "Borrowed", 12),
    ("ReturnTime", "Returned", 12),
]
USER_COLUMNS = [
    ("StudentId", "Student ID", 14), ("Name", "Name", 16), ("Role", "Role", 14),
    ("tel", "Contact", 20), ("CreateTime", "Created", 19),
]
LOW_STOCK_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("NumStorage", "Stock", 8)]
FREQUENCY_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("Times", "Times", 8)]

HELP_INPUT_FORMATS = """
  Student ID : 1-20 letters or digits; no spaces or special characters.
  Password   : 6-32 characters.
  Name       : 1-20 characters (Chinese or English).
  Contact    : optional, up to 30 characters (phone number or e-mail).
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended); must be unique.
  Title      : 1-30 characters.   Author : 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher : optional, up to 30 characters.
  Pub. date  : optional, YYYY-MM-DD (e.g. 2020-05-01); the date must exist.
  Stock      : whole number, 0 or more.
  Import files: JSON (a list of records) or CSV with a header row.
"""

HELP_FUNCTIONS = """
  Regular users:
    Borrow        - up to 5 books at a time, 30-day loan period.
    Return        - return a borrowed book; the reservation queue is notified.
    Reserve       - join the queue for an out-of-stock book.
    Search        - fuzzy title search or exact author/category/ID/publisher search.
    History       - currently borrowed, reserved and returned books.
    Book status   - details and loan/queue status of one book.
    Password      - change your own password.
  Administrators (in addition to the above):
    User management   - list, add, update, delete users; grant/revoke admin rights.
    Book management   - add, update, delete, search, list books; recalculate inventory.
    Circulation       - view all loans; borrow, return, reserve on behalf of users.
    Statistics        - totals, low-stock list (<3 copies), circulation ranking, PNG charts.
    Data              - export users (CSV) and books (JSON/CSV); import books or users.
    Backup            - back up and restore the database; start periodic backups.
    Logs              - view the most recent system log entries.
"""


def _shortcut_text():
    return ("  Type the number or the shortcut letter shown in brackets.\n"
            "  0 or q returns to the previous menu.\n"
            "  ? shows shortcut help in any menu.\n"
            "  /cancel cancels the current prompt or operation.")


class LibraryApp:
    def __init__(self):
        self.user_menu = Menu("REGULAR USER MENU", [
            MenuItem("b", "Borrow a book", self.borrow_action),
            MenuItem("r", "Return a book", self.return_action),
            MenuItem("v", "Reserve an out-of-stock book", self.reserve_action),
            MenuItem("s", "Search books", self.search_action),
            MenuItem("c", "My circulation history", self.history_action),
            MenuItem("t", "Book status", self.book_status_action),
            MenuItem("p", "Change password", self.change_password_action),
        ], back_label="Back / Logout")

        self.book_menu = Menu("BOOK MANAGEMENT", [
            MenuItem("a", "Add a book", self.add_book_action),
            MenuItem("u", "Update book information", self.update_book_action),
            MenuItem("d", "Delete a book", self.delete_book_action),
            MenuItem("s", "Search books", self.search_action),
            MenuItem("l", "List all books", self.list_books_action),
            MenuItem("t", "Book status", self.book_status_action),
            MenuItem("r", "Recalculate inventory", self.recalc_inventory_action),
        ])

        self.user_admin_menu = Menu("USER MANAGEMENT", [
            MenuItem("l", "List users", self.list_users_action),
            MenuItem("a", "Add a user", self.add_user_action),
            MenuItem("u", "Update user information", self.update_user_action),
            MenuItem("d", "Delete a user", self.delete_user_action),
            MenuItem("p", "Set user permission (admin/regular)", self.set_permission_action),
        ])

        self.circulation_menu = Menu("CIRCULATION MANAGEMENT", [
            MenuItem("l", "View all active loans", self.loans_action),
            MenuItem("b", "Borrow for a user", self.admin_borrow_action),
            MenuItem("r", "Return for a user", self.admin_return_action),
            MenuItem("v", "Reserve for a user", self.admin_reserve_action),
            MenuItem("c", "Cancel a reservation", self.admin_cancel_reservation_action),
        ])

        self.stats_menu = Menu("SYSTEM STATISTICS", [
            MenuItem("o", "Overview totals", self.overview_action),
            MenuItem("l", "Low-stock books", self.low_stock_action),
            MenuItem("f", "Circulation frequency ranking", self.frequency_action),
            MenuItem("c", "Generate PNG charts", self.charts_action),
        ])

        self.data_menu = Menu("DATA IMPORT / EXPORT", [
            MenuItem("u", "Export users (CSV)", self.export_users_action),
            MenuItem("j", "Export books (JSON)", self.export_books_json_action),
            MenuItem("c", "Export books (CSV)", self.export_books_csv_action),
            MenuItem("b", "Import books (JSON/CSV)", self.import_books_action),
            MenuItem("i", "Import users (JSON/CSV)", self.import_users_action),
        ])

        self.backup_menu = Menu("BACKUP AND RECOVERY", [
            MenuItem("b", "Back up database now", self.backup_now_action),
            MenuItem("r", "Restore from a backup file", self.restore_action),
            MenuItem("p", "Start periodic automatic backup", self.periodic_backup_action),
            MenuItem("l", "List backup files", self.list_backups_action),
        ])

        self.admin_menu = Menu("ADMINISTRATOR MENU", [
            MenuItem("u", "User management", self.user_admin_menu.run, True),
            MenuItem("k", "Book management", self.book_menu.run, True),
            MenuItem("c", "Circulation management", self.circulation_menu.run, True),
            MenuItem("s", "System statistics", self.stats_menu.run, True),
            MenuItem("d", "Data import / export", self.data_menu.run, True),
            MenuItem("b", "Backup and recovery", self.backup_menu.run, True),
            MenuItem("g", "View system log", self.view_log_action),
            MenuItem("r", "Regular user functions", lambda: self.user_menu.run("Back"), True),
        ], back_label="Back / Logout")

        self.help_menu = Menu("HELP", [
            MenuItem("1", "Input format instructions", self.help_input_formats),
            MenuItem("2", "Function descriptions", self.help_functions),
            MenuItem("3", "Shortcut keys", self.help_shortcuts),
        ])

        self.main_menu = Menu("LIBRARY MANAGEMENT SYSTEM", [
            MenuItem("l", "Login", self.login_action),
            MenuItem("r", "Register a new account", self.register_action),
            MenuItem("i", "System information", self.system_info_action),
            MenuItem("h", "Help", self.help_menu.run, True),
        ], back_label="Exit system")

    # ----- entry point -----------------------------------------------------------
    def run(self):
        while True:
            self.main_menu.run()
            if confirm("Exit the Library Management System?"):
                print("Shutting down the system...")
                return

    # ----- shared prompts --------------------------------------------------------
    def _require_login(self):
        user = auth_service.current_user
        if user is None:
            print_result(False, "Please log in first.")
            return None
        return user["StudentId"]

    @staticmethod
    def _non_empty(value):
        return (bool(value and value.strip()), "This value cannot be empty.")

    def _new_user_id_check(self, value):
        ok, error = validator.validate_student_id(value)
        if not ok:
            return ok, error
        if user_service.get_user_by_id(value) is not None:
            return False, f"Student ID '{value}' is already registered."
        return True, ""

    def _existing_user_check(self, value):
        ok, error = validator.validate_student_id(value)
        if not ok:
            return ok, error
        if user_service.get_user_by_id(value) is None:
            return False, "User not found."
        return True, ""

    def _new_book_id_check(self, value):
        ok, error = validator.validate_book_id(value)
        if not ok:
            return ok, error
        if book_service.get_book_by_id(value) is not None:
            return False, f"Book ID '{value}' already exists."
        return True, ""

    def _existing_book_check(self, value):
        ok, error = validator.validate_book_id(value)
        if not ok:
            return ok, error
        if book_service.get_book_by_id(value) is None:
            return False, "Book not found."
        return True, ""

    @staticmethod
    def _optional_date(value):
        return validator.validate_date(value)

    def _new_password(self):
        while True:
            password = prompt_field("Password (6-32 characters)", validator.validate_password, secret=True)
            repeat = prompt_field("Confirm password", lambda v: (v == password, "Passwords do not match."),
                                  secret=True)
            if repeat == password:
                return password
            print("  Passwords do not match. Please enter them again.")

    def _prompt_student_id(self, label="Student ID"):
        return prompt_field(label, validator.validate_student_id)

    def _prompt_book_id(self, label="Book ID"):
        return prompt_field(label, validator.validate_book_id)

    def _prompt_path(self, label, default=None):
        check = lambda v: (bool(v and v.strip()), "Path cannot be empty.")  # noqa: E731
        return prompt_field(label, check, required=default is None, default=default)

    @staticmethod
    def _print_books(books):
        print_table(books, BOOK_COLUMNS)

    # ----- main menu actions -----------------------------------------------------
    def login_action(self):
        print_header("LOGIN")
        student_id = prompt_field("Student ID", validator.validate_student_id)
        password = prompt_field("Password", self._non_empty, secret=True)
        ok, message = auth_service.login(student_id, password)
        print_result(ok, message)
        if not ok:
            return
        try:
            if auth_service.is_admin():
                self.admin_menu.run()
            else:
                self.user_menu.run()
        finally:
            auth_service.logout()
        print("You have been logged out.")

    def register_action(self):
        print_header("REGISTER NEW ACCOUNT")
        student_id = prompt_field("Student ID (letters/digits, max 20)", self._new_user_id_check)
        name = prompt_field("Name (1-20 characters)", validator.validate_name)
        password = self._new_password()
        tel = prompt_field("Contact (phone or e-mail)", validator.validate_tel, required=False)
        ok, message = user_service.register_user(student_id, name, password, tel)
        print_result(ok, message)

    def system_info_action(self):
        print_header("SYSTEM INFORMATION")
        print_pairs([
            ("Database mode", db_mode_manager.mode or "not selected"),
            ("Database file", db_manager.db_path),
            ("Connection", "OK" if db_manager.test_connection() else "FAILED"),
            ("Log file", FILE_PATHS["log_file"]),
            ("Charts directory", FILE_PATHS["charts_dir"]),
            ("Backup directory", FILE_PATHS["backup_dir"]),
        ])
        print("\n  Table structures:")
        for table in TABLES:
            try:
                columns = db_manager.describe_table(table)
            except Exception:
                print(f"    {table}: unavailable")
                continue
            print(f"    {table}:")
            for column in columns:
                flag = " (PK)" if column["pk"] else ""
                print(f"      {column['name']:<14} {column['type']:<14}{flag}")
        overview = stats_service_overview()
        if overview:
            print()
            print_pairs([(key.replace("_", " ").capitalize(), value) for key, value in overview.items()])

    def help_input_formats(self):
        print_header("INPUT FORMAT INSTRUCTIONS")
        print(HELP_INPUT_FORMATS)

    def help_functions(self):
        print_header("FUNCTION DESCRIPTIONS")
        print(HELP_FUNCTIONS)

    def help_shortcuts(self):
        print_header("SHORTCUT KEYS")
        print(_shortcut_text())

    # ----- regular user actions --------------------------------------------------
    def borrow_action(self):
        sid = self._require_login()
        if sid is None:
            return
        book_id = self._prompt_book_id()
        ok, message = borrow_service.borrow_book(sid, book_id)
        print_result(ok, message)

    def return_action(self):
        sid = self._require_login()
        if sid is None:
            return
        book_id = self._prompt_book_id()
        ok, message = borrow_service.return_book(sid, book_id)
        print_result(ok, message)

    def reserve_action(self):
        sid = self._require_login()
        if sid is None:
            return
        book_id = self._prompt_book_id()
        ok, message = borrow_service.reserve_book(sid, book_id)
        print_result(ok, message)

    def search_action(self):
        print_header("SEARCH BOOKS")
        options = {
            "1": ("title", "title (fuzzy / partial match)"),
            "2": ("author", "author (exact match)"),
            "3": ("category", "category (exact match)"),
            "4": ("book_id", "book ID (exact match)"),
            "5": ("publisher", "publisher (exact match)"),
        }
        for key, (_, text) in options.items():
            print(f"  {key}. Search by {text}")
        choice = prompt_field("Choose search field (1-5)", lambda v: (v in options, "Enter a number from 1 to 5."))
        field_name = options[choice][0]
        keyword = prompt_field("Keyword", lambda v: validator.validate_length(v, "Keyword", 1, 30))
        books = book_service.search_books(**{field_name: keyword})
        self._print_books(books)

    def history_action(self):
        sid = self._require_login()
        if sid is None:
            return
        data = borrow_service.get_user_circulation(sid)
        if data is None:
            print_result(False, "Circulation records could not be loaded.")
            return
        print("\n  -- Currently borrowed --")
        print_table(data["borrowed"], LOAN_COLUMNS)
        print("\n  -- Reservations (queue) --")
        print_table(data["reserved"], RESERVATION_COLUMNS)
        print("\n  -- History (returned) --")
        print_table(data["history"], HISTORY_COLUMNS)

    def book_status_action(self):
        book_id = prompt_field("Book ID", self._existing_book_check)
        self._show_book_status(book_id)

    def _show_book_status(self, book_id):
        status = borrow_service.get_book_status(book_id)
        if status is None:
            print_result(False, "Book not found or status unavailable.")
            return
        book = status["book"]
        print_pairs([
            ("Book ID", book["BookId"]), ("Title", book["BookName"]), ("Author", book["Auth"]),
            ("Category", book["Category"]), ("Publisher", book["Publisher"]),
            ("Published", book["PublishTime"]), ("Total stock", book["NumStorage"]),
            ("Available", book["NumCanBorrow"]), ("Reserved (queue)", book["NumBookinged"]),
            ("Currently on loan", status["on_loan"]),
        ])
        print("\n  -- Reservation queue --")
        print_table(status["reservations"], [("StudentId", "Student ID", 14),
                                             ("BookingState", "Queue #", 8),
                                             ("BorrowTime", "Reserved", 12)])
        if auth_service.is_admin():
            print("\n  -- Current borrowers --")
            print_table(status["loans"], [("StudentId", "Student ID", 14), ("BorrowTime", "Borrowed", 12)])

    def change_password_action(self):
        print_header("CHANGE PASSWORD")
        old_password = prompt_field("Current password", self._non_empty, secret=True)
        new_password = self._new_password()
        ok, message = auth_service.change_password(old_password, new_password)
        print_result(ok, message)

    # ----- book management -------------------------------------------------------
    def search_and_show(self):
        self.search_action()

    def add_book_action(self):
        print_header("ADD BOOK")
        book_id = prompt_field("Book ID (letters/digits/hyphen, max 30)", self._new_book_id_check)
        book_name = prompt_field("Title (1-30 characters)", validator.validate_book_name)
        auth = prompt_field("Author (1-20 characters)", validator.validate_author)
        category = prompt_field("Category (max 10 characters)", validator.validate_category, required=False)
        publisher = prompt_field("Publisher (max 30 characters)", validator.validate_publisher, required=False)
        publish_time = prompt_field("Publication date (YYYY-MM-DD)", self._optional_date, required=False)
        stock = prompt_field("Stock quantity", validator.validate_non_negative_int, default="0")
        ok, message = book_service.add_book(book_name, book_id, auth, category, publisher, publish_time, stock)
        print_result(ok, message)

    def update_book_action(self):
        print_header("UPDATE BOOK")
        book_id = prompt_field("Book ID", self._existing_book_check)
        book = book_service.get_book_by_id(book_id)
        self._print_books([book])
        changes = {
            "book_name": prompt_field("New title", validator.validate_book_name, required=False),
            "auth": prompt_field("New author", validator.validate_author, required=False),
            "category": prompt_field("New category", validator.validate_category, required=False),
            "publisher": prompt_field("New publisher", validator.validate_publisher, required=False),
            "publish_time": prompt_field("New publication date (YYYY-MM-DD)", self._optional_date, required=False),
            "num_storage": prompt_field("New stock quantity", validator.validate_non_negative_int, required=False),
        }
        changes = {key: value for key, value in changes.items() if value is not None}
        if not changes:
            print_result(False, "No changes were entered.")
            return
        ok, message = book_service.update_book(book_id, **changes)
        print_result(ok, message)

    def delete_book_action(self):
        print_header("DELETE BOOK")
        book_id = prompt_field("Book ID", self._existing_book_check)
        self._print_books([book_service.get_book_by_id(book_id)])
        if not confirm(f"Permanently delete book '{book_id}'?"):
            print_result(False, "Deletion cancelled.")
            return
        ok, message = book_service.delete_book(book_id)
        print_result(ok, message)

    def list_books_action(self):
        print_header("ALL BOOKS")
        self._print_books(book_service.get_all_books())

    def recalc_inventory_action(self):
        print_header("RECALCULATE INVENTORY")
        book_id = prompt_field("Book ID", self._existing_book_check)
        ok, message = book_service.reconcile_inventory(book_id)
        print_result(ok, message)

    # ----- user management -------------------------------------------------------
    def list_users_action(self):
        print_header("ALL USERS")
        users = user_service.get_all_users()
        for user in users:
            user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
        print_table(users, USER_COLUMNS)

    def add_user_action(self):
        print_header("ADD USER")
        student_id = prompt_field("Student ID (letters/digits, max 20)", self._new_user_id_check)
        name = prompt_field("Name (1-20 characters)", validator.validate_name)
        password = self._new_password()
        tel = prompt_field("Contact (phone or e-mail)", validator.validate_tel, required=False)
        make_admin = confirm("Grant administrator privileges to this user?")
        ok, message = user_service.register_user(student_id, name, password, tel)
        if ok and make_admin:
            granted, grant_message = user_service.set_permission(student_id, True)
            message += " " + grant_message
        print_result(ok, message)

    def update_user_action(self):
        print_header("UPDATE USER")
        student_id = prompt_field("Student ID", self._existing_user_check)
        name = prompt_field("New name", validator.validate_name, required=False)
        password = prompt_field("New password", validator.validate_password, required=False, secret=True)
        tel = prompt_field("New contact", validator.validate_tel, required=False)
        ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
        print_result(ok, message)

    def delete_user_action(self):
        print_header("DELETE USER")
        student_id = prompt_field("Student ID", self._existing_user_check)
        if not confirm(f"Permanently delete user '{student_id}' and their history?"):
            print_result(False, "Deletion cancelled.")
            return
        current = auth_service.current_user["StudentId"] if auth_service.current_user else None
        ok, message = user_service.delete_user(student_id, current)
        print_result(ok, message)

    def set_permission_action(self):
        print_header("SET USER PERMISSION")
        student_id = prompt_field("Student ID", self._existing_user_check)
        choice = prompt_field("Role: 1 = administrator, 0 = regular user",
                              lambda v: (v in ("0", "1"), "Enter 0 or 1."))
        current = auth_service.current_user["StudentId"] if auth_service.current_user else None
        ok, message = user_service.set_permission(student_id, choice == "1", current)
        print_result(ok, message)

    # ----- circulation management ------------------------------------------------
    def loans_action(self):
        print_header("ACTIVE LOANS")
        print_table(borrow_service.get_all_active_loans(), ADMIN_LOAN_COLUMNS)

    def admin_borrow_action(self):
        student_id = self._prompt_student_id()
        book_id = self._prompt_book_id()
        ok, message = borrow_service.borrow_book(student_id, book_id)
        print_result(ok, message)

    def admin_return_action(self):
        student_id = self._prompt_student_id()
        book_id = self._prompt_book_id()
        ok, message = borrow_service.return_book(student_id, book_id)
        print_result(ok, message)

    def admin_reserve_action(self):
        student_id = self._prompt_student_id()
        book_id = self._prompt_book_id()
        ok, message = borrow_service.reserve_book(student_id, book_id)
        print_result(ok, message)

    def admin_cancel_reservation_action(self):
        student_id = self._prompt_student_id()
        book_id = self._prompt_book_id()
        ok, message = borrow_service.cancel_reservation(student_id, book_id)
        print_result(ok, message)

    # ----- statistics ------------------------------------------------------------
    def overview_action(self):
        print_header("SYSTEM STATISTICS - OVERVIEW")
        overview = stats_service_overview()
        if overview is None:
            print_result(False, "Statistics are unavailable right now.")
            return
        print_pairs([
            ("Total book titles", overview["total_books"]),
            ("Total copies", overview["total_copies"]),
            ("Total users", overview["total_users"]),
            ("Current loans", overview["active_loans"]),
            ("Current reservations", overview["reservations"]),
        ])

    def low_stock_action(self):
        print_header(f"LOW-STOCK BOOKS (fewer than {LOW_STOCK_THRESHOLD} copies)")
        rows = stats_service.get_low_stock_books()
        if rows is None:
            print_result(False, "Statistics are unavailable right now.")
            return
        print_table(rows, LOW_STOCK_COLUMNS)

    def frequency_action(self):
        print_header("CIRCULATION FREQUENCY (most circulated first)")
        rows = stats_service.get_circulation_frequency()
        if rows is None:
            print_result(False, "Statistics are unavailable right now.")
            return
        print_table(rows, FREQUENCY_COLUMNS)

    def charts_action(self):
        print_header("GENERATE CHARTS")
        paths = stats_service.generate_charts()
        if not paths:
            print_result(False, "No charts were generated (there may be no data yet).")
            return
        for path in paths:
            print(f"  Saved: {path}")
        print_result(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}.")

    # ----- data import / export --------------------------------------------------
    def export_users_action(self):
        default = os.path.join(FILE_PATHS["export_dir"], "users.csv")
        path = self._prompt_path("Export file path", default=default)
        ok, message = data_service.export_users_csv(path)
        print_result(ok, message)

    def export_books_json_action(self):
        default = os.path.join(FILE_PATHS["export_dir"], "books.json")
        path = self._prompt_path("Export file path", default=default)
        ok, message = data_service.export_books_json(path)
        print_result(ok, message)

    def export_books_csv_action(self):
        default = os.path.join(FILE_PATHS["export_dir"], "books.csv")
        path = self._prompt_path("Export file path", default=default)
        ok, message = data_service.export_books_csv(path)
        print_result(ok, message)

    def import_books_action(self):
        path = self._prompt_path("Book file to import (.json or .csv)")
        ok, message = data_service.import_books(path)
        print_result(ok, message)

    def import_users_action(self):
        path = self._prompt_path("User file to import (.json or .csv)")
        ok, message = data_service.import_users(path)
        print_result(ok, message)

    # ----- backup and logs -------------------------------------------------------
    def backup_now_action(self):
        path = backup_manager.backup_database()
        if path:
            print_result(True, f"Backup saved to {path}")
        else:
            print_result(False, "Backup failed. See the system log for details.")

    def restore_action(self):
        backups = backup_manager.list_backups()
        print("  Available backups:")
        print_table([{"path": os.path.basename(p)} for p in backups], [("path", "File name", 40)])
        path = self._prompt_path("Backup file to restore")
        if not confirm("Restoring replaces the current database. Continue?"):
            print_result(False, "Restore cancelled.")
            return
        ok = backup_manager.restore_database(path)
        print_result(ok, "Database restored successfully." if ok
                     else "Restore failed. Check that the file is a valid backup.")

    def periodic_backup_action(self):
        started = backup_manager.start_periodic_backup(BACKUP_INTERVAL_HOURS)
        if started:
            print_result(True, f"Automatic backup started (every {BACKUP_INTERVAL_HOURS} hours).")
        else:
            print_result(False, "Automatic backup is already running.")

    def list_backups_action(self):
        print_header("BACKUP FILES")
        backups = backup_manager.list_backups()
        print_table([{"path": os.path.basename(p)} for p in backups], [("path", "File name", 40)])

    def view_log_action(self):
        print_header("RECENT SYSTEM LOG")
        lines = get_recent_logs(30)
        if lines is None:
            print_result(False, "The log file could not be read.")
            return
        if not lines:
            print("  (log is empty)")
            return
        for line in lines:
            print("  " + line)


def stats_service_overview():
    return stats_service.get_overview()
