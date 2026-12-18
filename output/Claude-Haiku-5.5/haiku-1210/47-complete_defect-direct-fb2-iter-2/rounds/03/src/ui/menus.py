"""Multi-level command-line menus for the Library Management System."""
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, FILE_PATHS, LOAN_LIMIT, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import BackToMenu, Console, GoHome
from utils.chart_generator import chart_generator
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Published"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
LOAN_COLUMNS = [
    ("RecordId", "Record"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Status", "Status"),
]
RESERVATION_COLUMNS = [
    ("BookingState", "Queue No."), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Reserved on"), ("Status", "Status"),
]
HISTORY_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned"),
]


class MenuApp:
    def __init__(self):
        self.console = Console()
        self.console.help_handler = self.show_help

    # ------------------------------------------------------------------
    # Generic menu loop
    # ------------------------------------------------------------------
    def run_menu(self, title, options, is_root=False):
        """options: list of (key, label, action). An action of None returns to the previous menu."""
        while True:
            self.console.show_menu(title, [(key, label) for key, label, _ in options])
            try:
                raw = self.console.ask("Select an option")
            except BackToMenu:
                if is_root:
                    print("  [!] You are already at the main menu.")
                    continue
                return
            except GoHome:
                if is_root:
                    print("  [!] You are already at the main menu.")
                    continue
                raise

            match = next((opt for opt in options if opt[0].lower() == raw.lower()), None)
            if match is None:
                print("  [!] Invalid option. Enter a number shown in the menu.")
                continue
            _, _, action = match
            if action is None:
                return
            try:
                action()
            except BackToMenu:
                continue
            except GoHome:
                if is_root:
                    continue
                raise
            except (EOFError, KeyboardInterrupt):
                raise
            except DB_ERRORS as exc:
                log_error("MENU", str(exc))
                print("  [ERROR] A database error occurred. Please try again later.")
            except Exception as exc:  # keep the system running on unexpected errors
                log_error("MENU", f"{type(exc).__name__}: {exc}")
                print("  [ERROR] An unexpected error occurred; the operation was cancelled.")

    def _require_admin(self):
        if not auth_service.is_admin():
            print("  [ERROR] Permission denied: administrator rights are required.")
            return False
        return True

    # ------------------------------------------------------------------
    # Main menu
    # ------------------------------------------------------------------
    def run(self):
        self.run_menu(
            f"{APP_NAME.upper()} - MAIN MENU",
            [
                ("1", "Login", self.login_flow),
                ("2", "Register a new account", self.register_flow),
                ("3", "System information", self.system_info),
                ("4", "Help", self.show_help),
                ("0", "Exit system", None),
            ],
            is_root=True,
        )

    def login_flow(self):
        sid = self.console.ask("Student ID", validator.validate_student_id)
        pwd = self.console.ask_password("Password")
        ok_pw, err = validator.validate_password(pwd)
        if not ok_pw:
            self.console.show_result(False, err)
            return
        ok, message = auth_service.login(sid, pwd)
        self.console.show_result(ok, message)
        if not ok:
            return
        try:
            if auth_service.is_admin():
                self.admin_menu()
            else:
                self.user_menu()
        finally:
            auth_service.logout()

    def register_flow(self):
        sid = self.console.ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
        name = self.console.ask("Name (1-20 characters)", validator.validate_name)
        pwd = self.console.ask_password("Password")
        ok_pw, err = validator.validate_password(pwd)
        if not ok_pw:
            self.console.show_result(False, err)
            return
        confirm_pwd = self.console.ask_password("Confirm password")
        if confirm_pwd != pwd:
            self.console.show_result(False, "Passwords do not match.")
            return
        tel = self.console.ask("Contact (phone or email, optional)", validator.validate_tel, optional=True)
        ok, message = user_service.register_user(sid, name, pwd, tel or None)
        self.console.show_result(ok, message)

    def system_info(self):
        self.console.header("SYSTEM INFORMATION")
        summary = stats_service.get_summary()
        connected = db_manager.test_connection()
        self.console.print_dict([
            ("Application", APP_NAME),
            ("Database mode", db_mode_manager.get_current_mode().upper()),
            ("Database file", db_manager.db_path),
            ("Connection", "OK" if connected else "FAILED"),
            ("Log file", FILE_PATHS["log_file"]),
            ("Chart folder", FILE_PATHS["chart_dir"]),
            ("Backup folder", FILE_PATHS["backup_dir"]),
            ("Loan limit", f"{LOAN_LIMIT} books"),
            ("Loan period", f"{LOAN_PERIOD_DAYS} days"),
            ("Total books", summary["total_books"] if summary else "unavailable"),
            ("Total users", summary["total_users"] if summary else "unavailable"),
            ("Active loans", summary["active_loans"] if summary else "unavailable"),
            ("Reservations", summary["active_reservations"] if summary else "unavailable"),
        ])

    # ------------------------------------------------------------------
    # Help
    # ------------------------------------------------------------------
    def show_help(self):
        self.run_menu(
            "HELP",
            [
                ("1", "Input format instructions", self.help_formats),
                ("2", "Function descriptions", self.help_functions),
                ("3", "Shortcut keys", self.help_shortcuts),
                ("0", "Back", None),
            ],
        )

    def help_formats(self):
        self._print_lines([
            "Student ID : 1-20 letters or digits. Special characters are not allowed.",
            "Name       : 1-20 characters (Chinese or English).",
            "Password   : required, up to 64 characters. Stored as an MD5 hash.",
            "Contact    : optional phone number or email, up to 30 characters.",
            "Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).",
            "Book title : 1-30 characters.   Author: 1-20 characters.",
            "Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.",
            "Pub. date  : optional, YYYY-MM-DD (for example 2020-05-31).",
            "Stock      : non-negative whole number.",
            "Role       : 0 = regular user, 1 = administrator.",
            "Characters < > \" ` ; \\ / and control characters are rejected in text fields.",
            "Import files: .json (list of objects) or .csv (header row).",
            "  Books: BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage",
            "  Users: StudentId, Name, Password, tel, IsAdmin",
        ])

    def help_functions(self):
        self._print_lines([
            "Regular users: borrow, return, reserve (and cancel reservations), view history,",
            f"  search books and check book status. Up to {LOAN_LIMIT} books at a time,",
            f"  loans last {LOAN_PERIOD_DAYS} days.",
            "Administrators: manage users (CRUD, roles), manage books (CRUD, import/export),",
            "  handle circulation on behalf of readers, view overdue loans, view statistics,",
            f"  generate charts (saved to data/charts), and back up or restore the database.",
            f"Low stock: books with stock below {LOW_STOCK_THRESHOLD} are listed in the statistics.",
            "Reservations: when no copy is free, join the queue. When a book is returned, the",
            "  next reader in the queue is notified and may then borrow the book.",
        ])

    def help_shortcuts(self):
        self._print_lines([
            "Number keys  : choose a menu option",
            "b            : go back to the previous menu (cancels the current form)",
            "m            : return to the main menu",
            "h            : show help at any prompt",
            "Ctrl+C       : exit the program safely",
            "Confirmations: type 'yes' exactly to confirm critical actions",
            "Default administrator: student ID 'admin' (change its password after first login)",
        ])

    def _print_lines(self, lines):
        print()
        for line in lines:
            print(f"  {line}")
        print()

    # ------------------------------------------------------------------
    # Regular user menu
    # ------------------------------------------------------------------
    def user_menu(self):
        current = auth_service.current_student_id()
        self.run_menu(
            f"USER MENU - {auth_service.current_user.get('Name', current)} ({current})",
            [
                ("1", "Borrow a book", lambda: self._borrow(current)),
                ("2", "Return a book", lambda: self._return(current)),
                ("3", "Reserve a book", lambda: self._reserve(current)),
                ("4", "Cancel a reservation", lambda: self._cancel_reservation(current)),
                ("5", "My circulation history", lambda: self._my_history(current)),
                ("6", "Search books", self.search_books_flow),
                ("7", "Book status", self.book_status_flow),
                ("0", "Logout", None),
            ],
        )

    # ------------------------------------------------------------------
    # Circulation actions (shared by user and administrator menus)
    # ------------------------------------------------------------------
    def _borrow(self, student_id):
        bid = self.console.ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(student_id, bid)
        self.console.show_result(ok, message)

    def _return(self, student_id):
        bid = self.console.ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.return_book(student_id, bid)
        self.console.show_result(ok, message)

    def _reserve(self, student_id):
        bid = self.console.ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.reserve_book(student_id, bid)
        self.console.show_result(ok, message)

    def _cancel_reservation(self, student_id):
        bid = self.console.ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.cancel_reservation(student_id, bid)
        self.console.show_result(ok, message)

    def _my_history(self, student_id):
        data = borrow_service.get_user_loans(student_id)
        if data is None:
            self.console.show_result(False, "Records could not be loaded. Please try again later.")
            return
        self.console.header(f"CIRCULATION HISTORY - {student_id}")
        print("  Currently borrowed:")
        self.console.print_table(data["borrowed"], LOAN_COLUMNS, "No books are currently borrowed.")
        print("\n  Reservations:")
        self.console.print_table(data["reservations"], RESERVATION_COLUMNS, "No active reservations.")
        print("\n  Past records (returned):")
        self.console.print_table(data["history"], HISTORY_COLUMNS, "No past records.")

    def search_books_flow(self):
        self.console.header("SEARCH BOOKS (leave fields blank to skip)")
        title = self.console.ask("Title keyword (fuzzy)", optional=True)
        author = self.console.ask("Author (exact)", optional=True)
        category = self.console.ask("Category (exact)", optional=True)
        publisher = self.console.ask("Publisher (exact)", optional=True)
        book_id = self.console.ask("Book ID (exact)", optional=True)
        rows = book_service.search_books(
            book_name=title or None, auth=author or None, category=category or None,
            book_id=book_id or None, publisher=publisher or None,
        )
        print(f"\n  {len(rows)} book(s) found.")
        self.console.print_table(rows, BOOK_COLUMNS, "No books match the search criteria.")

    def book_status_flow(self):
        bid = self.console.ask("Book ID", validator.validate_book_id)
        status = book_service.get_book_status(bid)
        if status is None:
            self.console.show_result(False, "Book not found.")
            return
        book = status["book"]
        self.console.header(f"BOOK STATUS - {book['BookId']}")
        self.console.print_dict([
            ("Title", book["BookName"]),
            ("Author", book["Auth"]),
            ("Category", book["Category"]),
            ("Publisher", book["Publisher"]),
            ("Publish date", book["PublishTime"]),
            ("Total stock", book["NumStorage"]),
            ("Available", book["NumCanBorrow"]),
            ("On loan", int(book["NumStorage"]) - int(book["NumCanBorrow"])),
            ("Reservations", book["NumBookinged"]),
        ])
        print("\n  Current loans:")
        self.console.print_table(
            status["loans"],
            [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date")],
            "No active loans.",
        )
        print("\n  Reservation queue:")
        self.console.print_table(
            status["reservations"],
            [("BookingState", "Queue No."), ("StudentId", "Student ID"), ("Name", "Name"),
             ("BorrowTime", "Reserved on")],
            "No reservations.",
        )

    # ------------------------------------------------------------------
    # Administrator menus
    # ------------------------------------------------------------------
    def admin_menu(self):
        self.run_menu(
            "ADMINISTRATOR MENU",
            [
                ("1", "User management", self.user_management_menu),
                ("2", "Book management", self.book_management_menu),
                ("3", "Circulation management", self.circulation_menu),
                ("4", "System statistics and charts", self.statistics_menu),
                ("5", "Data import/export and backup", self.data_menu),
                ("6", "Regular user menu", self.user_menu),
                ("0", "Logout", None),
            ],
        )

    def user_management_menu(self):
        if not self._require_admin():
            return
        self.run_menu(
            "USER MANAGEMENT",
            [
                ("1", "List all users", self.list_users),
                ("2", "View user details", self.view_user),
                ("3", "Register a new user", self.register_flow),
                ("4", "Update user information", self.update_user_flow),
                ("5", "Delete user", self.delete_user_flow),
                ("6", "Change user role", self.change_role_flow),
                ("0", "Back", None),
            ],
        )

    def list_users(self):
        users = user_service.get_all_users()
        rows = []
        for user in users:
            rows.append({
                "StudentId": user["StudentId"],
                "Name": user["Name"],
                "Role": "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular",
                "tel": user["tel"],
                "CreateTime": user["CreateTime"],
            })
        self.console.print_table(
            rows,
            [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"), ("tel", "Contact"),
             ("CreateTime", "Created")],
            "No users found.",
        )

    def view_user(self):
        sid = self.console.ask("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            self.console.show_result(False, "User not found.")
            return
        self.console.print_dict([
            ("Student ID", user["StudentId"]),
            ("Name", user["Name"]),
            ("Role", "Administrator" if int(user["IsAdmin"] or 0) == 1 else "Regular user"),
            ("Contact", user["tel"]),
            ("Created", user["CreateTime"]),
            ("Updated", user["UpdateTime"]),
        ])

    def update_user_flow(self):
        sid = self.console.ask("Student ID of the user to update", validator.validate_student_id)
        if user_service.get_user_by_id(sid) is None:
            self.console.show_result(False, "User not found.")
            return
        print("  Leave a field blank to keep its current value.")
        name = self.console.ask("New name", validator.validate_name, optional=True)
        password = self.console.ask_password("New password (blank = keep)")
        tel = self.console.ask("New contact", validator.validate_tel, optional=True)
        ok, message = user_service.update_user(sid, name=name or None, password=password or None,
                                               tel=tel or None)
        self.console.show_result(ok, message)

    def delete_user_flow(self):
        sid = self.console.ask("Student ID of the user to delete", validator.validate_student_id)
        if sid == auth_service.current_student_id():
            self.console.show_result(False, "You cannot delete your own account while logged in.")
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            self.console.show_result(False, "User not found.")
            return
        if not self.console.confirm(f"Delete user {sid} ({user['Name']}) and all of their records?"):
            print("  Deletion cancelled.")
            return
        ok, message = user_service.delete_user(sid)
        self.console.show_result(ok, message)

    def change_role_flow(self):
        sid = self.console.ask("Student ID of the user", validator.validate_student_id)
        if sid == auth_service.current_student_id():
            self.console.show_result(False, "You cannot change your own role.")
            return
        role = self.console.ask("New role (0 = regular, 1 = administrator)", validator.validate_role)
        if user_service.get_user_by_id(sid) is None:
            self.console.show_result(False, "User not found.")
            return
        ok, message = user_service.set_user_role(sid, role == "1")
        self.console.show_result(ok, message)

    def book_management_menu(self):
        if not self._require_admin():
            return
        self.run_menu(
            "BOOK MANAGEMENT",
            [
                ("1", "Add a book", self.add_book_flow),
                ("2", "Update book information", self.update_book_flow),
                ("3", "Delete a book", self.delete_book_flow),
                ("4", "Search books", self.search_books_flow),
                ("5", "Book status", self.book_status_flow),
                ("6", "Import books (JSON/CSV)", self.import_books_flow),
                ("7", "Export books (JSON)", self.export_books_flow),
                ("0", "Back", None),
            ],
        )

    def add_book_flow(self):
        bid = self.console.ask("Book ID (ISBN recommended)", validator.validate_book_id)
        title = self.console.ask("Book title", validator.validate_book_name)
        author = self.console.ask("Author", validator.validate_author)
        category = self.console.ask("Category (optional)", validator.validate_category, optional=True)
        publisher = self.console.ask("Publisher (optional)", validator.validate_publisher, optional=True)
        publish_time = self.console.ask("Publication date YYYY-MM-DD (optional)", validator.validate_date,
                                        optional=True)
        stock = self.console.ask("Stock quantity (default 0)", validator.validate_non_negative_int,
                                 optional=True)
        ok, message = book_service.add_book(
            title, bid, author, category or None, publisher or None, publish_time or None,
            int(stock) if stock else 0,
        )
        self.console.show_result(ok, message)

    def update_book_flow(self):
        bid = self.console.ask("Book ID to update", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            self.console.show_result(False, "Book not found.")
            return
        print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}.")
        print("  Leave a field blank to keep its current value.")
        title = self.console.ask("New title", validator.validate_book_name, optional=True)
        author = self.console.ask("New author", validator.validate_author, optional=True)
        category = self.console.ask("New category", validator.validate_category, optional=True)
        publisher = self.console.ask("New publisher", validator.validate_publisher, optional=True)
        publish_time = self.console.ask("New publication date YYYY-MM-DD", validator.validate_date,
                                        optional=True)
        stock = self.console.ask("New total stock", validator.validate_non_negative_int, optional=True)
        ok, message = book_service.update_book(
            bid,
            book_name=title or None,
            auth=author or None,
            category=category or None,
            publisher=publisher or None,
            publish_time=publish_time or None,
            num_storage=stock or None,
        )
        self.console.show_result(ok, message)

    def delete_book_flow(self):
        bid = self.console.ask("Book ID to delete", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            self.console.show_result(False, "Book not found.")
            return
        if not self.console.confirm(f"Permanently delete '{book['BookName']}' (ID: {bid})?"):
            print("  Deletion cancelled.")
            return
        ok, message = book_service.delete_book(bid)
        self.console.show_result(ok, message)

    def import_books_flow(self):
        path = self.console.ask("Path to .json or .csv file", validator.validate_file_path)
        ok, message = data_service.import_books(path)
        self.console.show_result(ok, message)

    def export_books_flow(self):
        path = self.console.ask("Output file path (blank = default location)", optional=True)
        ok, message = data_service.export_books_json(path or None)
        self.console.show_result(ok, message)

    def circulation_menu(self):
        if not self._require_admin():
            return
        self.run_menu(
            "CIRCULATION MANAGEMENT",
            [
                ("1", "Borrow for a reader", self._admin_borrow),
                ("2", "Return for a reader", self._admin_return),
                ("3", "Reserve for a reader", self._admin_reserve),
                ("4", "Cancel a reader's reservation", self._admin_cancel),
                ("5", "List overdue loans", self.overdue_list),
                ("0", "Back", None),
            ],
        )

    def _reader_id(self):
        return self.console.ask("Reader student ID", validator.validate_student_id)

    def _admin_borrow(self):
        self._borrow(self._reader_id())

    def _admin_return(self):
        self._return(self._reader_id())

    def _admin_reserve(self):
        self._reserve(self._reader_id())

    def _admin_cancel(self):
        self._cancel_reservation(self._reader_id())

    def overdue_list(self):
        rows = borrow_service.get_overdue_loans()
        self.console.print_table(
            rows,
            [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
             ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date")],
            "No overdue loans.",
        )

    def statistics_menu(self):
        if not self._require_admin():
            return
        self.run_menu(
            "SYSTEM STATISTICS",
            [
                ("1", "Statistics summary", self.statistics_summary),
                ("2", "Generate circulation bar chart (PNG)", self.bar_chart_flow),
                ("3", "Generate category pie chart (PNG)", self.pie_chart_flow),
                ("0", "Back", None),
            ],
        )

    def statistics_summary(self):
        data = stats_service.get_summary()
        if data is None:
            self.console.show_result(False, "Statistics are unavailable right now.")
            return
        self.console.header("SYSTEM STATISTICS")
        self.console.print_dict([
            ("Total books", data["total_books"]),
            ("Total users", data["total_users"]),
            ("Current loans", data["active_loans"]),
            ("Reservations", data["active_reservations"]),
        ])
        print(f"\n  Books with stock below {LOW_STOCK_THRESHOLD}:")
        self.console.print_table(
            data["low_stock"],
            [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")],
            "No books are low on stock.",
        )
        print("\n  Circulation frequency (most circulated first):")
        self.console.print_table(
            data["frequency"],
            [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations")],
            "No books in the catalogue.",
        )

    def bar_chart_flow(self):
        path = chart_generator.generate_circulation_bar_chart()
        if path:
            self.console.show_result(True, f"Bar chart saved to {path}")
        else:
            self.console.show_result(False, "Chart not created (no circulation data or matplotlib unavailable).")

    def pie_chart_flow(self):
        path = chart_generator.generate_category_pie_chart()
        if path:
            self.console.show_result(True, f"Pie chart saved to {path}")
        else:
            self.console.show_result(False, "Chart not created (no book data or matplotlib unavailable).")

    def data_menu(self):
        if not self._require_admin():
            return
        self.run_menu(
            "DATA IMPORT / EXPORT AND BACKUP",
            [
                ("1", "Export users to CSV", self.export_users_flow),
                ("2", "Export books to JSON", self.export_books_flow),
                ("3", "Import users (JSON/CSV)", self.import_users_flow),
                ("4", "Import books (JSON/CSV)", self.import_books_flow),
                ("5", "Create database backup now", self.backup_now),
                ("6", "List backups", self.list_backups),
                ("7", "Restore database from backup", self.restore_flow),
                ("0", "Back", None),
            ],
        )

    def export_users_flow(self):
        path = self.console.ask("Output file path (blank = default location)", optional=True)
        ok, message = data_service.export_users_csv(path or None)
        self.console.show_result(ok, message)

    def import_users_flow(self):
        path = self.console.ask("Path to .json or .csv file", validator.validate_file_path)
        ok, message = data_service.import_users(path)
        self.console.show_result(ok, message)

    def backup_now(self):
        ok, message = backup_service.backup_database()
        self.console.show_result(ok, message)

    def list_backups(self):
        names = backup_service.list_backups()
        if not names:
            print("  No backups found in the backup folder.")
            return
        for name in names:
            print(f"  - {name}")

    def restore_flow(self):
        names = backup_service.list_backups()
        if names:
            print("  Available backups:")
            for name in names:
                print(f"  - {name}")
        else:
            print("  No backups in the backup folder; enter a full path to a backup file if you have one.")
        name = self.console.ask("Backup file name or path")
        if not self.console.confirm("Restoring overwrites the current database (a safety backup is made first)."):
            print("  Restore cancelled.")
            return
        ok, message = backup_service.restore_database(name)
        self.console.show_result(ok, message)
