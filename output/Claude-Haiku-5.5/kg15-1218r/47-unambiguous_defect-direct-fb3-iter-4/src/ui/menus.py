"""Multi-level command-line menus and interaction flows."""

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator
from ui.console import (
    ask,
    ask_password,
    ask_update,
    ask_valid,
    confirm,
    pause,
    print_header,
    print_rows,
    run_menu,
)

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_COLUMNS = ["StudentId", "Name", "Role", "tel", "CreateTime"]

INPUT_FORMAT_HELP = """
Input formats
  - Student ID : 4-20 letters or digits, no spaces or symbols (e.g. 20240001).
  - Name       : 1-20 characters; Chinese or English letters, spaces, '.', '-', apostrophe.
  - Password   : 6-20 characters. Only an MD5 hash is stored.
  - Contact    : optional, up to 30 characters; phone number or e-mail address.
  - Book ID    : 1-30 characters; letters, digits, '-', '_' or '.'; ISBN recommended; unique.
  - Book title : 1-30 characters.   Author: 1-20 characters.
  - Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  - Pub. date  : optional, YYYY-MM-DD, must be a real calendar date (e.g. 2021-09-01).
  - Stock      : non-negative whole number.
  - Import     : JSON (list of records) or CSV (header row). Book fields: BookName, BookId,
                 Auth, Category, Publisher, PublishTime, NumStorage. User fields: StudentId,
                 Name, Password, tel, IsAdmin.
  - Text fields reject < > { } [ ] \\ | ; " ` $ * = and control characters.
"""

FUNCTION_HELP = """
Functions
  - Borrow      : borrow an available book (max 5 books for users, 10 for administrators,
                  30-day loan period, one copy of a title per user at a time).
  - Return      : return a borrowed book; stock is restored and the reservation queue advances.
  - Reserve     : join the queue for a book that is out of stock (queue number is shown).
  - Search      : fuzzy title search, exact author/ID/publisher/category search, or multi-condition.
  - Records     : view your current loans, reservations and past returns (overdue is flagged).
  - Book status : view book details, current borrowers and the reservation queue.
  - Administrator: user management, book management, circulation overview, statistics with
                  charts (saved to data/charts), data import/export, backup and restore.
"""

SHORTCUT_HELP = """
Navigation and shortcuts
  - Every menu item has a number and a one-letter shortcut; either can be typed.
  - Press 0 or q to return to the previous menu (q in the main menu exits the system).
  - Type 'b' at any input prompt to cancel the current operation.
  - Critical actions (deleting books or users, changing privileges, restoring backups)
    ask for confirmation: type 'yes' to proceed.
  - Default administrator on first start: student ID 'admin', password 'admin123'.
    Change this password after the first login.
"""


def _with_role(users):
    for user in users:
        user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular User"
    return users


def _show_book_details(book):
    print(f"  Title      : {book['BookName']}")
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book.get('Category') or '-'}")
    print(f"  Publisher  : {book.get('Publisher') or '-'}")
    print(f"  Pub. date  : {book.get('PublishTime') or '-'}")
    print(f"  Stock      : {book['NumStorage']}")
    print(f"  Available  : {book['NumCanBorrow']}")
    print(f"  Reserved   : {book['NumBookinged']}")


def _ask_new_password(prompt="New password"):
    """Ask for a valid password twice. Returns None when cancelled (blank input)."""
    while True:
        first = ask_password(f"{prompt} (6-20 characters, blank to cancel): ")
        if not first:
            return None
        ok, message = validator.validate_password(first)
        if not ok:
            print(f"  Invalid input: {message}")
            continue
        second = ask_password("Confirm password: ")
        if second != first:
            print("  Passwords do not match. Please try again.")
            continue
        return first


def _collect_new_user():
    """Prompt for the four registration items. Returns a dict or None if cancelled."""
    sid = ask_valid("Student ID (4-20 letters/digits)", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return None
    password = _ask_new_password()
    if password is None:
        return None
    tel = ask_valid("Contact phone/email (optional, Enter to skip)", validator.validate_tel)
    if tel is None:
        return None
    return {"student_id": sid, "name": name, "password": password, "tel": tel or None}


class ConsoleApp:
    """Top-level interactive controller for the whole application."""

    # ----- main menu -----------------------------------------------------------
    def run(self):
        run_menu(
            f"{APP_NAME} v{APP_VERSION} - MAIN MENU",
            [
                ("1", "l", "User login", self.login),
                ("2", "r", "User registration", self.register_self),
                ("3", "i", "System information", self.system_information),
                ("4", "h", "Help information", self.help_menu),
            ],
            exit_label="Exit system",
        )
        print("Thank you for using the Library Management System. Goodbye!")

    def login(self):
        print_header("USER LOGIN")
        sid = ask("Student ID (or 'b' to cancel): ")
        if sid == "" or sid.lower() == "b":
            return None
        password = ask_password("Password: ")
        ok, message = auth_service.login(sid, password)
        print(message)
        if not ok:
            return None
        try:
            if auth_service.is_admin():
                self.admin_menu()
            else:
                self.user_menu()
        finally:
            if auth_service.is_logged_in():
                auth_service.logout()
        return None

    def register_self(self):
        print_header("USER REGISTRATION")
        details = _collect_new_user()
        if details is None:
            print("Registration cancelled.")
            return None
        _, message = user_service.register_user(
            details["student_id"], details["name"], details["password"], details["tel"])
        print(message)
        return None

    def system_information(self):
        print_header("SYSTEM INFORMATION")
        print(f"Application     : {APP_NAME} v{APP_VERSION}")
        print(f"Database mode   : {db_mode_manager.current_mode or 'unknown'}")
        print(f"Database file   : {db_manager.db_path}")
        print(f"Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
        for table, columns in db_manager.get_table_info().items():
            names = ", ".join(column["name"] for column in columns)
            print(f"Table {table:<10}: {names}")
        summary = stats_service.get_summary()
        print(f"Books / copies  : {summary['total_titles']} titles, {summary['total_copies']} copies")
        print(f"Users           : {summary['total_users']}")
        print(f"Active loans    : {summary['current_loans']}")
        pause()
        return None

    # ----- help ----------------------------------------------------------------
    def help_menu(self):
        run_menu("HELP INFORMATION", [
            ("1", "i", "Input format instructions", lambda: self._show_text("INPUT FORMATS", INPUT_FORMAT_HELP)),
            ("2", "f", "Function descriptions", lambda: self._show_text("FUNCTIONS", FUNCTION_HELP)),
            ("3", "k", "Shortcut keys and navigation", lambda: self._show_text("SHORTCUTS", SHORTCUT_HELP)),
        ])
        return None

    @staticmethod
    def _show_text(title, text):
        print_header(title)
        print(text)
        pause()
        return None

    # ----- regular user --------------------------------------------------------
    def user_menu(self):
        user = auth_service.current_user

        def logout():
            auth_service.logout()
            print("You have been logged out.")
            return True

        run_menu(f"USER MENU - {user['Name']} ({user['StudentId']})", [
            ("1", "b", "Borrow a book", self.borrow_book),
            ("2", "t", "Return a book", self.return_book),
            ("3", "v", "Reserve a book", self.reserve_book),
            ("4", "s", "Search books", self.search_menu),
            ("5", "m", "My circulation records", self.my_records),
            ("6", "d", "Book status query", self.book_status),
            ("7", "p", "Change my password", self.change_password),
            ("8", "h", "Help information", self.help_menu),
            ("9", "o", "Logout", logout),
        ], exit_label="Back")
        return None

    def _current_student_id(self):
        return auth_service.current_user["StudentId"]

    def borrow_book(self):
        print_header("BORROW A BOOK")
        book_id = ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        _, message = borrow_service.borrow_book(self._current_student_id(), book_id)
        print(message)
        return None

    def return_book(self):
        print_header("RETURN A BOOK")
        book_id = ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        _, message = borrow_service.return_book(self._current_student_id(), book_id)
        print(message)
        return None

    def reserve_book(self):
        print_header("RESERVE A BOOK")
        book_id = ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        _, message = borrow_service.reserve_book(self._current_student_id(), book_id)
        print(message)
        return None

    def my_records(self):
        print_header("MY CIRCULATION RECORDS")
        records = borrow_service.get_user_records(self._current_student_id())
        print("\n[Currently borrowed]")
        print_rows(records["borrowed"],
                   ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                   "No books are currently borrowed.")
        print("\n[Reservations]")
        print_rows(records["reserved"], ["BookId", "BookName", "QueueNumber"],
                   "You have no active reservations.")
        print("\n[Past returns]")
        print_rows(records["returned"], ["BookId", "BookName", "BorrowTime", "ReturnTime"],
                   "No returned books on record.")
        pause()
        return None

    def book_status(self):
        print_header("BOOK STATUS")
        book_id = ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        status = borrow_service.get_book_status(book_id)
        if status is None:
            print("Book not found.")
            return None
        _show_book_details(status["book"])
        print("\n[Current borrowers]")
        print_rows(status["borrowers"], ["StudentId", "Name", "BorrowTime", "DueDate", "Overdue"],
                   "No active loans.")
        print("\n[Reservation queue]")
        print_rows(status["reservations"], ["QueueNumber", "StudentId", "Name"],
                   "No reservations.")
        pause()
        return None

    def change_password(self):
        print_header("CHANGE PASSWORD")
        old = ask_password("Current password: ")
        new = _ask_new_password()
        if new is None:
            print("Cancelled.")
            return None
        _, message = auth_service.change_password(old, new)
        print(message)
        return None

    # ----- search --------------------------------------------------------------
    def search_menu(self):
        run_menu("SEARCH BOOKS", [
            ("1", "t", "Fuzzy search by title", lambda: self._search_single(
                "Title keyword", book_service.search_by_title)),
            ("2", "a", "Exact search by author", lambda: self._search_single(
                "Author name", book_service.search_by_author)),
            ("3", "c", "Filter by category", lambda: self._search_single(
                "Category", book_service.search_by_category)),
            ("4", "i", "Exact search by book ID", lambda: self._search_single(
                "Book ID", book_service.search_by_book_id)),
            ("5", "p", "Search by publisher", lambda: self._search_single(
                "Publisher", book_service.search_by_publisher)),
            ("6", "m", "Multi-condition search", self.multi_search),
        ])
        return None

    @staticmethod
    def _search_single(label, method):
        keyword = ask(f"{label}: ")
        if not keyword:
            print("Search keyword cannot be empty.")
            return None
        print_rows(method(keyword), BOOK_COLUMNS, "No matching books found.")
        return None

    @staticmethod
    def multi_search():
        print_header("MULTI-CONDITION SEARCH (leave blank to skip a condition)")
        title = ask("Title keyword: ") or None
        author = ask("Author (exact): ") or None
        category = ask("Category (exact): ") or None
        publisher = ask("Publisher (exact): ") or None
        book_id = ask("Book ID (exact): ") or None
        if not any([title, author, category, publisher, book_id]):
            print("Please enter at least one search condition.")
            return None
        results = book_service.search_books(title=title, author=author, category=category,
                                            publisher=publisher, book_id=book_id)
        print_rows(results, BOOK_COLUMNS, "No matching books found.")
        return None

    # ----- administrator -------------------------------------------------------
    def admin_menu(self):
        user = auth_service.current_user

        def logout():
            auth_service.logout()
            print("You have been logged out.")
            return True

        def regular_functions():
            self.user_menu()
            return not auth_service.is_logged_in()

        run_menu(f"ADMINISTRATOR MENU - {user['Name']} ({user['StudentId']})", [
            ("1", "u", "User management", self.user_management_menu),
            ("2", "k", "Book management", self.book_management_menu),
            ("3", "c", "Circulation management", self.circulation_menu),
            ("4", "s", "System statistics", self.statistics_menu),
            ("5", "d", "Data import/export and backup", self.data_menu),
            ("6", "r", "Regular user functions", regular_functions),
            ("7", "h", "Help information", self.help_menu),
            ("8", "o", "Logout", logout),
        ])
        return None

    # user management
    def user_management_menu(self):
        run_menu("USER MANAGEMENT", [
            ("1", "a", "Add user account", self.admin_add_user),
            ("2", "l", "List all users", self.list_users),
            ("3", "v", "View user details", self.view_user),
            ("4", "u", "Update user information", self.update_user),
            ("5", "d", "Delete user account", self.delete_user),
            ("6", "p", "Change user privilege level", self.change_privilege),
        ], exit_label="Back to administrator menu")
        return None

    def admin_add_user(self):
        print_header("ADD USER ACCOUNT")
        details = _collect_new_user()
        if details is None:
            print("Cancelled.")
            return None
        ok, message = user_service.register_user(
            details["student_id"], details["name"], details["password"], details["tel"])
        print(message)
        if ok and confirm("Grant administrator privileges to this account?"):
            _, role_message = user_service.set_admin(details["student_id"], True)
            print(role_message)
        return None

    def list_users(self):
        print_header("ALL USERS")
        print_rows(_with_role(user_service.get_all_users()), USER_COLUMNS, "No users found.")
        return None

    def view_user(self):
        print_header("USER DETAILS")
        sid = ask_valid("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print("User not found.")
            return None
        _with_role([user])
        for key in ("StudentId", "Name", "Role", "tel", "CreateTime", "UpdateTime"):
            print(f"  {key:<12}: {user.get(key) or '-'}")
        return None

    def update_user(self):
        print_header("UPDATE USER")
        sid = ask_valid("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print("User not found.")
            return None
        print(f"Current: name={user['Name']}, contact={user.get('tel') or '-'}")
        name = ask_update("New name", validator.validate_name, clearable=False)
        tel = ask_update("New contact", validator.validate_tel)
        password = None
        if confirm("Change this user's password?"):
            password = _ask_new_password("New password for user")
        ok, message = user_service.update_user(sid, name=name, tel=tel, password=password)
        print(message)
        return None

    def delete_user(self):
        print_header("DELETE USER")
        sid = ask_valid("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        if auth_service.is_logged_in() and sid == auth_service.actor_id():
            print("You cannot delete the account you are currently logged into.")
            return None
        if user_service.get_user_by_id(sid) is None:
            print("User not found.")
            return None
        if not confirm(f"Permanently delete user {sid}?"):
            print("Deletion cancelled.")
            return None
        _, message = user_service.delete_user(sid)
        print(message)
        return None

    def change_privilege(self):
        print_header("CHANGE PRIVILEGE LEVEL")
        sid = ask_valid("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print("User not found.")
            return None
        if sid == auth_service.actor_id():
            print("You cannot change your own privilege level.")
            return None
        current = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular User"
        print(f"Current role: {current}")
        print("  [1] Regular User")
        print("  [2] Administrator")
        choice = ask("Select new role (1/2, or 'b' to cancel): ")
        if choice not in ("1", "2"):
            print("Cancelled.")
            return None
        if not confirm(f"Set {sid} to {'Administrator' if choice == '2' else 'Regular User'}?"):
            print("Cancelled.")
            return None
        _, message = user_service.set_admin(sid, choice == "2")
        print(message)
        return None

    # book management
    def book_management_menu(self):
        run_menu("BOOK MANAGEMENT", [
            ("1", "a", "Add a new book", self.add_book),
            ("2", "u", "Update book information", self.update_book),
            ("3", "d", "Delete a book", self.delete_book),
            ("4", "s", "Search books", self.search_menu),
            ("5", "v", "View book status", self.book_status),
            ("6", "l", "List all books", self.list_books),
        ], exit_label="Back to administrator menu")
        return None

    def add_book(self):
        print_header("ADD BOOK")
        prompts = [
            ("Book title (1-30 characters)", validator.validate_book_title),
            ("Book ID (ISBN recommended, unique)", validator.validate_book_id),
            ("Author (1-20 characters)", validator.validate_author),
            ("Category (optional, up to 10 characters)", validator.validate_category),
            ("Publisher (optional, up to 30 characters)", validator.validate_publisher),
            ("Publication date (YYYY-MM-DD, optional)", validator.validate_publish_time),
            ("Stock quantity (non-negative integer)", validator.validate_non_negative_int),
        ]
        values = []
        for label, check in prompts:
            value = ask_valid(label, check)
            if value is None:
                print("Cancelled. No book was added.")
                return None
            values.append(value)
        title, book_id, author, category, publisher, publish_time, stock = values
        _, message = book_service.add_book(
            title, book_id, author, category or None, publisher or None,
            publish_time or None, int(stock))
        print(message)
        return None

    def update_book(self):
        print_header("UPDATE BOOK")
        book_id = ask_valid("Book ID to update", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("Book not found.")
            return None
        _show_book_details(book)
        print("Enter new values, or leave blank to keep the current value.")
        title = ask_update("New title", validator.validate_book_title, clearable=False)
        author = ask_update("New author", validator.validate_author, clearable=False)
        category = ask_update("New category", validator.validate_category)
        publisher = ask_update("New publisher", validator.validate_publisher)
        publish_time = ask_update("New publication date (YYYY-MM-DD)", validator.validate_publish_time)
        stock = ask_update("New stock quantity", validator.validate_non_negative_int, clearable=False)
        _, message = book_service.update_book(
            book_id, book_name=title, auth=author, category=category, publisher=publisher,
            publish_time=publish_time, num_storage=stock)
        print(message)
        return None

    def delete_book(self):
        print_header("DELETE BOOK")
        book_id = ask_valid("Book ID to delete", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("Book not found.")
            return None
        print(f"Book: '{book['BookName']}' ({book['BookId']}), stock {book['NumStorage']}")
        if not confirm("Permanently delete this book?"):
            print("Deletion cancelled.")
            return None
        _, message = book_service.delete_book(book_id)
        print(message)
        return None

    @staticmethod
    def list_books():
        print_header("ALL BOOKS")
        print_rows(book_service.get_all_books(), BOOK_COLUMNS, "The library has no books yet.")
        return None

    # circulation management
    def circulation_menu(self):
        run_menu("CIRCULATION MANAGEMENT", [
            ("1", "l", "View all active loans", self.view_loans),
            ("2", "o", "View overdue loans", self.view_overdue),
            ("3", "r", "View reservation queues", self.view_reservations),
        ], exit_label="Back to administrator menu")
        return None

    @staticmethod
    def _loan_columns():
        return ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"]

    def view_loans(self):
        print_header("ACTIVE LOANS")
        print_rows(borrow_service.get_all_active_loans(), self._loan_columns(), "No active loans.")
        return None

    def view_overdue(self):
        print_header("OVERDUE LOANS")
        overdue = [row for row in borrow_service.get_all_active_loans() if row["Overdue"] == "Yes"]
        print_rows(overdue, self._loan_columns(), "No overdue loans.")
        return None

    @staticmethod
    def view_reservations():
        print_header("RESERVATION QUEUES")
        print_rows(borrow_service.get_all_reservations(),
                   ["BookId", "BookName", "QueueNumber", "StudentId", "Name"],
                   "No reservations.")
        return None

    # statistics
    def statistics_menu(self):
        run_menu("SYSTEM STATISTICS", [
            ("1", "s", "Summary", self.stats_summary),
            ("2", "l", "Low-stock books", self.stats_low_stock),
            ("3", "f", "Circulation frequency", self.stats_frequency),
            ("4", "c", "Generate statistical charts", self.stats_charts),
        ], exit_label="Back to administrator menu")
        return None

    @staticmethod
    def stats_summary():
        print_header("SYSTEM SUMMARY")
        summary = stats_service.get_summary()
        print(f"  Total book titles      : {summary['total_titles']}")
        print(f"  Total copies (stock)   : {summary['total_copies']}")
        print(f"  Copies available       : {summary['available_copies']}")
        print(f"  Total users            : {summary['total_users']}")
        print(f"  Current loans          : {summary['current_loans']}")
        print(f"  Current reservations   : {summary['reservations']}")
        print(f"  Overdue loans          : {summary['overdue_loans']}")
        return None

    @staticmethod
    def stats_low_stock():
        print_header(f"BOOKS WITH STOCK BELOW {LOW_STOCK_THRESHOLD}")
        print_rows(stats_service.get_insufficient_stock_books(),
                   ["BookId", "BookName", "NumStorage"], "No books are low on stock.")
        return None

    @staticmethod
    def stats_frequency():
        print_header("CIRCULATION FREQUENCY (highest first)")
        print_rows(stats_service.get_circulation_frequency(),
                   ["BookId", "BookName", "Frequency"], "No books in the library.")
        return None

    @staticmethod
    def stats_charts():
        print_header("GENERATE CHARTS")
        paths = stats_service.generate_charts()
        if not paths:
            print("No charts were generated (there may be no data yet, or saving failed).")
        for path in paths:
            print(f"Chart saved: {path}")
        return None

    # data import/export and backup
    def data_menu(self):
        run_menu("DATA IMPORT / EXPORT AND BACKUP", [
            ("1", "u", "Export user data (CSV)", self.export_users),
            ("2", "k", "Export book data (JSON)", self.export_books),
            ("3", "i", "Import book data (JSON/CSV)", self.import_books),
            ("4", "m", "Import user data (JSON/CSV)", self.import_users),
            ("5", "n", "Back up database now", self.backup_now),
            ("6", "r", "Restore database from backup", self.restore_backup),
        ], exit_label="Back to administrator menu")
        return None

    @staticmethod
    def export_users():
        path = data_io_service.export_users_csv()
        print(f"Users exported to: {path}" if path else "Export failed. See logs/system.log.")
        return None

    @staticmethod
    def export_books():
        path = data_io_service.export_books_json()
        print(f"Books exported to: {path}" if path else "Export failed. See logs/system.log.")
        return None

    @staticmethod
    def import_books():
        path = ask("Path to a JSON or CSV file of books: ")
        if not path:
            print("Cancelled.")
            return None
        _, message = data_io_service.import_books(path)
        print(message)
        return None

    @staticmethod
    def import_users():
        path = ask("Path to a JSON or CSV file of users: ")
        if not path:
            print("Cancelled.")
            return None
        _, message = data_io_service.import_users(path)
        print(message)
        return None

    @staticmethod
    def backup_now():
        path = backup_service.backup_database()
        print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")
        return None

    @staticmethod
    def restore_backup():
        backups = backup_service.list_backups()
        if not backups:
            print("No backup files found in data/backup.")
            return None
        print("Available backups (newest first):")
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
        choice = ask("Enter the backup number to restore (or 'b' to cancel): ")
        if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
            print("Cancelled.")
            return None
        selected = backups[int(choice) - 1]
        if not confirm("Restoring replaces the current database (a safety backup is made first)."):
            print("Restore cancelled.")
            return None
        if backup_service.restore_database(selected):
            print(f"Database restored from {selected}.")
        else:
            print("Restore failed. The current database was not changed. See logs/system.log.")
        return None
