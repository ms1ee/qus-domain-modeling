"""Multi-level command-line menus and the interactive workflows behind them."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service, due_date_for, is_overdue
from services.data_service import data_service
from services.user_service import user_service
from ui.console import Console
from ui.menu import Menu
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.validators import validator

MAIN_HELP = """
Main menu help
  Enter a number (e.g. 1) or its shortcut letter (e.g. l) to choose an option.
  Login: sign in as a regular user or administrator.
  Registration: create a regular user account (student ID, name, password, contact).
  System information: database status, table structure and file locations.
  Press 0 or x to exit the system at any time.
"""

USER_HELP = """
Regular user help
  Borrow (b): borrow an available book by its Book ID. Up to 5 books at a time, 30-day loan period.
  Return (r): return a borrowed book by its Book ID.
  Reservation (v): join the queue for a book that is out of stock; cancel or view your reservations.
  Query (q): search books, view book status, or view your circulation history.
  Press 0 or o to log out and return to the main menu.
"""

ADMIN_HELP = """
Administrator help
  User management (u): list, view, add, update, change role, or delete users.
  Book management (b): add, modify, delete, search books and view low-stock items.
  Circulation management (c): view loans and reservation queues; borrow or return on behalf of a user.
  System statistics (s): totals, low-stock list, circulation ranking, PNG charts.
  Data import/export (d): export users (CSV) and books (JSON/CSV); import users or books (JSON/CSV).
  Backup and recovery (p): create, list and restore database backups.
  Regular user functions (r): the same functions available to regular users.
  Press 0 or o to log out.
"""

QUERY_HELP = """
Query help
  Search books: choose title (fuzzy), author, category, book ID or publisher (exact match).
  Book status: shows stock, availability and the reservation queue.
  My circulation history: shows current loans (with due dates), reservations and returned books.
"""

HELP_INPUT = """
Input format help
  Student ID : 1-20 letters or digits, no special characters (e.g. 2024001).
  Password   : cannot be empty (MD5-encrypted when stored).
  Name       : 1-20 characters, Chinese or English letters.
  Contact    : optional, 1-30 characters (phone number or email).
  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended).
  Dates      : YYYY-MM-DD (e.g. 2024-09-01).
  Numbers    : non-negative integers for stock quantities.
  Type 'cancel' at any input prompt to return to the previous menu.
"""

HELP_FUNCTIONS = f"""
Function descriptions
  Borrowing: requires available stock; limit {MAX_BORROW_LIMIT} books; due after {LOAN_PERIOD_DAYS} days.
  Returning: restores stock and records the return date; the reservation queue is notified.
  Reservations: allowed only when a book is out of stock; queue numbers are assigned in order.
  Low stock: books with fewer than {LOW_STOCK_THRESHOLD} copies are listed in the statistics.
  Backups: stored in data/backup; restoring creates a safety backup first.
  Logs: operations and errors are written to logs/system.log.
"""

HELP_SHORTCUTS = """
Shortcut keys
  Every menu accepts its option number or the letter shown as 'shortcut'.
  0 returns to the previous menu (or exits/logs out at the top level).
  ? shows help for the current menu.
  'cancel' aborts the current input form.
"""

HELP_ACCOUNT = """
Default account
  Administrator ID: admin   Initial password: admin123
  Change the password through User management (administrator) after the first login.
"""


def _current_id():
    return auth_service.current_student_id()


def _with_role(rows):
    for row in rows:
        row["Role"] = "Administrator" if int(row.get("IsAdmin") or 0) == 1 else "Regular user"
    return rows


def _with_status(rows):
    for row in rows:
        row["Status"] = "OVERDUE" if row.get("overdue") else "On loan"
    return rows


BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
                ("Publisher", "Publisher"), ("NumStorage", "Stock"), ("NumCanBorrow", "Available"),
                ("NumBookinged", "Reserved")]


class LibraryApp:
    """Owns the console and builds every menu of the application."""

    def __init__(self):
        self.console = Console()

    # ----- top level ---------------------------------------------------------
    def run(self):
        print("\n##############################################")
        print("#   Library Management System (command line)  #")
        print("##############################################")
        return self.main_menu().run()

    def main_menu(self):
        return Menu(
            "MAIN MENU",
            [
                ("1", "l", "User login", self.login_flow),
                ("2", "r", "User registration", self.register_flow),
                ("3", "i", "System information", self.system_info),
                ("4", "h", "Help information", self.help_menu),
            ],
            self.console,
            back_label="Exit system",
            back_signal="exit",
            back_key="x",
            help_text=MAIN_HELP,
        )

    def login_flow(self):
        print("\n--- User login --- (type 'cancel' at the student ID prompt to go back)")
        student_id = self.console.ask_valid("Student ID", validator.validate_student_id)
        if student_id is None:
            return None
        password = self.console.ask_password("Password")
        ok, message = auth_service.login(student_id, password)
        print(message)
        if not ok:
            return None
        if auth_service.is_admin():
            signal = self.admin_menu().run()
        else:
            signal = self.user_menu().run()
        auth_service.logout()
        if signal == "exit":
            return "exit"
        print("You have logged out.")
        return None

    def register_flow(self):
        print("\n--- New user registration --- (type 'cancel' at any prompt to go back)")
        student_id = self.console.ask_valid("Student ID (letters and digits)", validator.validate_student_id)
        if student_id is None:
            return None
        name = self.console.ask_valid("Name (1-20 characters)", validator.validate_name)
        if name is None:
            return None
        password = None
        while password is None:
            first = self.console.ask_password("Password")
            ok, error = validator.validate_password(first)
            if not ok:
                print(f"  Invalid input: {error}")
                continue
            second = self.console.ask_password("Confirm password")
            if first != second:
                print("  Invalid input: passwords do not match.")
                continue
            password = first
        tel = self.console.ask_valid("Contact phone/email (optional, Enter to skip)", validator.validate_tel,
                                     allow_empty=True)
        if tel is None:
            return None
        self.console.show_result(user_service.register_user(student_id, name, password, tel or None))
        return None

    def system_info(self):
        print("\n--- System information ---")
        print(f"  Database mode : {db_mode_manager.mode or 'not selected'}")
        print(f"  Database file : {db_manager.db_path}")
        print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
        print(f"  Users         : {user_service.get_user_count()}")
        print(f"  Books         : {book_service.get_book_count()}")
        print(f"  Backups       : {len(backup_service.list_backups())} file(s) in {FILE_PATHS['backup_dir']}")
        print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
        print(f"  Log file      : {FILE_PATHS['log_file']}")
        print(f"  Loan period   : {LOAN_PERIOD_DAYS} days; borrow limit {MAX_BORROW_LIMIT} books")
        return None

    def help_menu(self):
        return Menu(
            "HELP",
            [
                ("1", "i", "Input format instructions", lambda: print(HELP_INPUT)),
                ("2", "f", "Function descriptions", lambda: print(HELP_FUNCTIONS)),
                ("3", "k", "Shortcut key prompts", lambda: print(HELP_SHORTCUTS)),
                ("4", "a", "Default account information", lambda: print(HELP_ACCOUNT)),
            ],
            self.console,
            back_label="Back to main menu",
            help_text=HELP_SHORTCUTS,
        ).run()

    # ----- regular user ------------------------------------------------------
    def user_menu(self, as_submenu=False):
        name = auth_service.current_user["Name"]
        return Menu(
            f"USER MENU - {name}",
            [
                ("1", "b", "Borrow a book", self.borrow_action),
                ("2", "r", "Return a book", self.return_action),
                ("3", "v", "Reservation (waiting queue)", self.reservation_menu),
                ("4", "q", "Query books and circulation", self.query_menu),
            ],
            self.console,
            back_label="Back to previous menu" if as_submenu else "Logout and return to main menu",
            back_signal=None if as_submenu else "logout",
            back_key=None if as_submenu else "o",
            help_text=USER_HELP,
        )

    def borrow_action(self):
        print("\n--- Borrow a book --- (type 'cancel' to go back)")
        book_id = self.console.ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        result = borrow_service.borrow_book(_current_id(), book_id)
        self.console.show_result(result)
        if not result[0] and "to join the" in result[1]:
            if self.console.confirm("Would you like to join the reservation queue for this book?"):
                self.console.show_result(borrow_service.reserve_book(_current_id(), book_id))
        return None

    def return_action(self):
        print("\n--- Return a book --- (type 'cancel' to go back)")
        book_id = self.console.ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        self.console.show_result(borrow_service.return_book(_current_id(), book_id))
        return None

    def reservation_menu(self):
        return Menu(
            "RESERVATION",
            [
                ("1", "r", "Reserve a book", self.reserve_action),
                ("2", "c", "Cancel my reservation", self.cancel_reservation_action),
                ("3", "m", "View my reservations", self.my_reservations_action),
            ],
            self.console,
            help_text="Reserve a book that is out of stock to join its queue. Queue numbers are first-come, first-served.",
        ).run()

    def reserve_action(self):
        print("\n--- Reserve a book --- (type 'cancel' to go back)")
        book_id = self.console.ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        self.console.show_result(borrow_service.reserve_book(_current_id(), book_id))
        return None

    def cancel_reservation_action(self):
        print("\n--- Cancel a reservation --- (type 'cancel' to go back)")
        book_id = self.console.ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        self.console.show_result(borrow_service.cancel_reservation(_current_id(), book_id))
        return None

    def my_reservations_action(self):
        rows = borrow_service.get_user_circulation(_current_id())["reservations"]
        print("\n--- My reservations ---")
        self.console.print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"),
                                        ("BookingState", "Queue #")])
        return None

    def query_menu(self):
        return Menu(
            "QUERY",
            [
                ("1", "s", "Search books", self.search_books_action),
                ("2", "t", "Book status", self.book_status_action),
                ("3", "h", "My circulation history", self.my_circulation_action),
            ],
            self.console,
            help_text=QUERY_HELP,
        ).run()

    def search_books_action(self):
        print("\n--- Search books ---")
        print("  1) Title (fuzzy)   2) Author (exact)   3) Category (exact)   4) Book ID (exact)   5) Publisher (exact)")
        mapping = {"1": "title", "2": "author", "3": "category", "4": "book_id", "5": "publisher"}
        choice = self.console.ask("Choose search criteria: ")
        if choice not in mapping:
            print("Invalid option. Please try again.")
            return None
        keyword = self.console.ask_valid("Keyword", validator.validate_search_text)
        if keyword is None:
            return None
        rows = book_service.search_books(mapping[choice], keyword)
        self.console.print_table(rows, BOOK_COLUMNS)
        print(f"{len(rows)} result(s) found.")
        return None

    def book_status_action(self):
        print("\n--- Book status --- (type 'cancel' to go back)")
        book_id = self.console.ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        status = book_service.get_book_status(book_id)
        if status is None:
            print("Book not found.")
            return None
        book = status["book"]
        state = "Available" if book["NumCanBorrow"] > 0 else "Out of stock"
        print(f"\n  Title      : {book['BookName']}")
        print(f"  Book ID    : {book['BookId']}")
        print(f"  Author     : {book['Auth']}")
        print(f"  Category   : {book['Category'] or '-'}")
        print(f"  Publisher  : {book['Publisher'] or '-'}")
        print(f"  Published  : {book['PublishTime'] or '-'}")
        print(f"  Stock      : {book['NumStorage']}  Available: {book['NumCanBorrow']}  "
              f"Reserved: {book['NumBookinged']}")
        print(f"  Status     : {state}")
        if auth_service.is_admin():
            loans = []
            for loan in status["loans"]:
                loans.append({"StudentId": loan["StudentId"], "Name": loan["Name"],
                              "BorrowTime": loan["BorrowTime"], "DueDate": due_date_for(loan["BorrowTime"]),
                              "Overdue": "YES" if is_overdue(loan["BorrowTime"]) else "no"})
            print("\n  Current loans:")
            self.console.print_table(loans, [("StudentId", "Student ID"), ("Name", "Name"),
                                             ("BorrowTime", "Borrowed"), ("DueDate", "Due"),
                                             ("Overdue", "Overdue")])
            print("\n  Reservation queue:")
            self.console.print_table(status["reservations"], [("BookingState", "Queue #"),
                                                              ("StudentId", "Student ID"), ("Name", "Name")])
        else:
            print(f"  Queue length: {len(status['reservations'])}")
        return None

    def my_circulation_action(self):
        data = borrow_service.get_user_circulation(_current_id())
        print("\n--- Currently borrowed ---")
        self.console.print_table(_with_status(data["borrowed"]),
                                 [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                                  ("due_date", "Due date"), ("Status", "Status")])
        print("\n--- Reservations ---")
        self.console.print_table(data["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                                        ("BookingState", "Queue #")])
        print("\n--- Returned history ---")
        self.console.print_table(data["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                                   ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
        return None

    # ----- administrator -----------------------------------------------------
    def admin_menu(self):
        return Menu(
            f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}",
            [
                ("1", "u", "User management", self.user_management_menu),
                ("2", "b", "Book management", self.book_management_menu),
                ("3", "c", "Circulation management", self.circulation_management_menu),
                ("4", "s", "System statistics and charts", self.statistics_menu),
                ("5", "d", "Data import / export", self.data_menu),
                ("6", "p", "Backup and recovery", self.backup_menu),
                ("7", "r", "Regular user functions", lambda: self.user_menu(as_submenu=True).run()),
            ],
            self.console,
            back_label="Logout and return to main menu",
            back_signal="logout",
            back_key="o",
            help_text=ADMIN_HELP,
        )

    def user_management_menu(self):
        return Menu(
            "USER MANAGEMENT",
            [
                ("1", "l", "List all users", self.list_users_action),
                ("2", "v", "View user details", self.view_user_action),
                ("3", "a", "Add a user", self.register_flow),
                ("4", "u", "Update user information", self.update_user_action),
                ("5", "r", "Set user role (permission)", self.set_role_action),
                ("6", "d", "Delete a user", self.delete_user_action),
            ],
            self.console,
            help_text="Administrators manage accounts. Users with unreturned books or reservations cannot be deleted.",
        ).run()

    def _prompt_existing_user(self):
        student_id = self.console.ask_valid("Student ID", validator.validate_student_id)
        if student_id is None:
            return None, None
        user = user_service.get_user_by_id(student_id)
        if user is None:
            print("User not found.")
            return None, None
        return student_id, user

    def list_users_action(self):
        rows = _with_role(user_service.get_all_users())
        self.console.print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                                        ("tel", "Contact"), ("CreateTime", "Created")])
        print(f"{len(rows)} user(s).")
        return None

    def view_user_action(self):
        student_id, user = self._prompt_existing_user()
        if user is None:
            return None
        _with_role([user])
        print(f"\n  Student ID : {user['StudentId']}\n  Name       : {user['Name']}\n"
              f"  Role       : {user['Role']}\n  Contact    : {user['tel'] or '-'}\n"
              f"  Created    : {user['CreateTime']}\n  Updated    : {user['UpdateTime']}")
        data = borrow_service.get_user_circulation(student_id)
        print(f"  Current loans: {len(data['borrowed'])}  Reservations: {len(data['reservations'])}  "
              f"Returned records: {len(data['history'])}")
        return None

    def update_user_action(self):
        print("\n--- Update user --- (leave a field empty to keep it unchanged)")
        student_id, user = self._prompt_existing_user()
        if user is None:
            return None
        name = self.console.ask_valid("New name", validator.validate_name, allow_empty=True)
        if name is None:
            return None
        password = self.console.ask_password("New password (leave empty to keep)")
        tel = self.console.ask_valid("New contact", validator.validate_tel, allow_empty=True)
        if tel is None:
            return None
        self.console.show_result(user_service.update_user(
            student_id, name=name or None, password=password or None, tel=tel or None))
        return None

    def set_role_action(self):
        print("\n--- Set user role ---")
        student_id, user = self._prompt_existing_user()
        if user is None:
            return None
        answer = self.console.ask("New role (1 = Administrator, 0 = Regular user): ")
        if answer not in ("0", "1"):
            print("Invalid option. Please enter 1 or 0.")
            return None
        make_admin = answer == "1"
        if student_id == _current_id() and not make_admin:
            if not self.console.confirm("You are removing your own administrator rights."):
                print("Operation cancelled.")
                return None
        self.console.show_result(user_service.set_user_role(student_id, make_admin))
        return None

    def delete_user_action(self):
        print("\n--- Delete user ---")
        student_id = self.console.ask_valid("Student ID", validator.validate_student_id)
        if student_id is None:
            return None
        if student_id == _current_id():
            print("You cannot delete the account you are logged in with.")
            return None
        if user_service.get_user_by_id(student_id) is None:
            print("User not found.")
            return None
        if self.console.confirm(f"Delete user {student_id} and all of their circulation records?"):
            self.console.show_result(user_service.delete_user(student_id))
        else:
            print("Deletion cancelled.")
        return None

    def book_management_menu(self):
        return Menu(
            "BOOK MANAGEMENT",
            [
                ("1", "a", "Add a book", self.add_book_action),
                ("2", "m", "Modify book information", self.update_book_action),
                ("3", "d", "Delete a book", self.delete_book_action),
                ("4", "s", "Search books", self.search_books_action),
                ("5", "t", "Book status", self.book_status_action),
                ("6", "l", "Low-stock books", self.low_stock_action),
            ],
            self.console,
            help_text="Book IDs must be unique. Stock quantity is the number of physical copies.",
        ).run()

    def add_book_action(self):
        print("\n--- Add a book --- (type 'cancel' to go back)")
        title = self.console.ask_valid("Book title (1-30 characters)", validator.validate_book_title)
        if title is None:
            return None
        book_id = self.console.ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
        if book_id is None:
            return None
        author = self.console.ask_valid("Author (1-20 characters)", validator.validate_author)
        if author is None:
            return None
        category = self.console.ask_valid("Category (optional)", validator.validate_category, allow_empty=True)
        if category is None:
            return None
        publisher = self.console.ask_valid("Publisher (optional)", validator.validate_publisher, allow_empty=True)
        if publisher is None:
            return None
        publish_time = self.console.ask_valid("Publication date YYYY-MM-DD (optional)",
                                              validator.validate_optional_date, allow_empty=True)
        if publish_time is None:
            return None
        stock = self.console.ask_valid(
            "Stock quantity (non-negative integer)",
            lambda value: validator.validate_non_negative_int(value, "Stock quantity"))
        if stock is None:
            return None
        self.console.show_result(book_service.add_book(
            title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)))
        return None

    def update_book_action(self):
        print("\n--- Modify book --- (leave a field empty to keep it unchanged)")
        book_id = self.console.ask_valid("Book ID to modify", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("Book not found.")
            return None
        print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
              f"available {book['NumCanBorrow']}")
        changes = {}
        fields = [
            ("book_name", "New title", validator.validate_book_title),
            ("auth", "New author", validator.validate_author),
            ("category", "New category", validator.validate_category),
            ("publisher", "New publisher", validator.validate_publisher),
            ("publish_time", "New publication date YYYY-MM-DD", validator.validate_optional_date),
        ]
        for key, label, validate in fields:
            value = self.console.ask_valid(label, validate, allow_empty=True)
            if value is None:
                return None
            if value != "":
                changes[key] = value
        stock = self.console.ask_valid(
            "New total stock (non-negative integer)",
            lambda value: validator.validate_non_negative_int(value, "Stock quantity"), allow_empty=True)
        if stock is None:
            return None
        if stock != "":
            changes["num_storage"] = int(stock)
        if not changes:
            print("No changes were entered.")
            return None
        self.console.show_result(book_service.update_book(book_id, **changes))
        return None

    def delete_book_action(self):
        print("\n--- Delete book ---")
        book_id = self.console.ask_valid("Book ID to delete", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("Book not found.")
            return None
        if self.console.confirm(f"Delete '{book['BookName']}' (ID {book_id}) and its circulation records?"):
            self.console.show_result(book_service.delete_book(book_id))
        else:
            print("Deletion cancelled.")
        return None

    def low_stock_action(self):
        rows = book_service.get_low_stock_books()
        print(f"\n--- Books with fewer than {LOW_STOCK_THRESHOLD} copies ---")
        self.console.print_table(rows, [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock")])
        return None

    def circulation_management_menu(self):
        return Menu(
            "CIRCULATION MANAGEMENT",
            [
                ("1", "a", "View active loans (with overdue status)", self.active_loans_action),
                ("2", "q", "View reservation queues", self.reservation_queues_action),
                ("3", "r", "Return a book on behalf of a user", self.return_for_user_action),
                ("4", "b", "Borrow a book on behalf of a user", self.borrow_for_user_action),
            ],
            self.console,
        ).run()

    def active_loans_action(self):
        rows = _with_status(borrow_service.get_active_loans())
        self.console.print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                                        ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                                        ("due_date", "Due date"), ("Status", "Status")])
        print(f"{len(rows)} active loan(s); overdue after {LOAN_PERIOD_DAYS} days.")
        return None

    def reservation_queues_action(self):
        rows = borrow_service.get_reservation_queues()
        self.console.print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"),
                                        ("Name", "Name"), ("BookingState", "Queue #")])
        return None

    def return_for_user_action(self):
        print("\n--- Return on behalf of a user --- (type 'cancel' to go back)")
        student_id = self.console.ask_valid("Student ID", validator.validate_student_id)
        if student_id is None:
            return None
        book_id = self.console.ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        self.console.show_result(borrow_service.return_book(student_id, book_id))
        return None

    def borrow_for_user_action(self):
        print("\n--- Borrow on behalf of a user --- (type 'cancel' to go back)")
        student_id = self.console.ask_valid("Student ID", validator.validate_student_id)
        if student_id is None:
            return None
        book_id = self.console.ask_valid("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        self.console.show_result(borrow_service.borrow_book(student_id, book_id))
        return None

    def statistics_menu(self):
        return Menu(
            "SYSTEM STATISTICS",
            [
                ("1", "s", "Statistics summary", self.statistics_summary_action),
                ("2", "c", "Generate charts (PNG)", self.generate_charts_action),
                ("3", "x", "Clean up old chart files", self.cleanup_charts_action),
            ],
            self.console,
            help_text="Charts are saved as PNG files in data/charts.",
        ).run()

    def statistics_summary_action(self):
        stats = borrow_service.get_statistics()
        print("\n--- System statistics ---")
        print(f"  Total books             : {stats['total_books']}")
        print(f"  Total users             : {stats['total_users']}")
        print(f"  Current loans           : {stats['current_loans']}")
        print(f"  Current reservations    : {stats['current_reservations']}")
        print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
        self.console.print_table(stats["low_stock"], [("BookName", "Title"), ("NumStorage", "Current stock")])
        print("\n  Circulation frequency ranking:")
        ranking = []
        for rank, row in enumerate(stats["frequency"], start=1):
            ranking.append({"Rank": rank, "BookId": row["BookId"], "BookName": row["BookName"],
                            "times": row["times"]})
        self.console.print_table(ranking, [("Rank", "Rank"), ("BookId", "Book ID"), ("BookName", "Title"),
                                           ("times", "Circulations")])
        return None

    def generate_charts_action(self):
        paths = chart_generator.generate_all_charts()
        if not paths:
            print("No chart could be generated (no data, or matplotlib is not installed).")
            return None
        print("Charts saved:")
        for path in paths:
            print(f"  {path}")
        return None

    def cleanup_charts_action(self):
        removed = chart_generator.cleanup_old_charts(keep=20)
        print(f"Removed {removed} old chart file(s); the 20 newest were kept.")
        return None

    def data_menu(self):
        return Menu(
            "DATA IMPORT / EXPORT",
            [
                ("1", "u", "Export user data (CSV)", lambda: self.console.show_result(data_service.export_users_csv())),
                ("2", "j", "Export book data (JSON)", lambda: self.console.show_result(data_service.export_books_json())),
                ("3", "c", "Export book data (CSV)", lambda: self.console.show_result(data_service.export_books_csv())),
                ("4", "i", "Import users (JSON or CSV)", self.import_users_action),
                ("5", "k", "Import books (JSON or CSV)", self.import_books_action),
            ],
            self.console,
            help_text=("Exports are written to data/export. Imports accept .json or .csv files; "
                       "JSON may be a list or an object containing a list. Passwords in user files are plain text."),
        ).run()

    def import_users_action(self):
        path = self.console.ask("File path (e.g. evaluation/test_users.json): ")
        if not path:
            return None
        self.console.show_result(data_service.import_users(path))
        return None

    def import_books_action(self):
        path = self.console.ask("File path (e.g. books.csv): ")
        if not path:
            return None
        self.console.show_result(data_service.import_books(path))
        return None

    def backup_menu(self):
        return Menu(
            "BACKUP AND RECOVERY",
            [
                ("1", "c", "Create backup now", self.create_backup_action),
                ("2", "l", "List backups", self.list_backups_action),
                ("3", "r", "Restore from backup", self.restore_backup_action),
            ],
            self.console,
            help_text="Backups are stored in data/backup. Restoring overwrites the current database.",
        ).run()

    def create_backup_action(self):
        path = backup_service.create_backup()
        if path:
            print(f"SUCCESS: Backup created at {path}")
        else:
            print("ERROR: Backup failed. See logs/system.log for details.")
        return None

    def list_backups_action(self):
        backups = backup_service.list_backups()
        if not backups:
            print("No backups found.")
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
        return None

    def restore_backup_action(self):
        backups = backup_service.list_backups()
        if not backups:
            print("No backups found.")
            return None
        self.list_backups_action()
        choice = self.console.ask("Enter the backup number to restore (or press Enter to cancel): ")
        if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
            print("Restore cancelled.")
            return None
        selected = backups[int(choice) - 1]
        if self.console.confirm("Restoring will overwrite the current database."):
            self.console.show_result(backup_service.restore_backup(selected))
        else:
            print("Restore cancelled.")
        return None
