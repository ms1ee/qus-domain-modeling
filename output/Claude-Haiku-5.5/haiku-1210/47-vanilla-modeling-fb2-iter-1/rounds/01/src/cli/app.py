"""Interactive application: main menu, role menus, and all user-facing flows."""

from cli.menu import (
    ExitApplication,
    MenuItem,
    ask,
    confirm,
    print_header,
    print_table,
    read_input,
    run_menu,
)
from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service, loan_due_date
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import TABLE_NAMES, db_manager
from utils.logger import read_recent_logs
from utils.validators import validator

INPUT_HELP = (
    "Input format instructions:\n"
    "  - Student ID: 1-20 letters or digits, no special characters.\n"
    "  - Name: 1-20 characters, English or Chinese letters, spaces, . - '\n"
    "  - Password: 6-32 characters.\n"
    "  - Contact: optional, up to 30 characters (phone number or email).\n"
    "  - Book ID: 1-30 characters (ISBN recommended): letters, digits, - _ .\n"
    "  - Title: 1-30 characters; Author: 1-20; Category: up to 10; Publisher: up to 30.\n"
    "  - Publication date: YYYY-MM-DD (optional).\n"
    "  - Stock quantity: non-negative whole number.\n"
    "  - Type /cancel at any prompt to abort the operation."
)

FUNCTION_HELP = (
    "Function descriptions:\n"
    "  - Register: create a regular user account.\n"
    "  - Borrow: borrow an available book (max 5 books for users, 10 for administrators).\n"
    "  - Return: return a borrowed book; reservation queue is notified in order.\n"
    "  - Reserve: join the queue for a book that is out of stock.\n"
    "  - Query: search books, view book status, and your circulation history.\n"
    "  - Administrators: manage users and books, view circulation and statistics,\n"
    "    generate charts, import/export data, back up and restore the database."
)

SHORTCUT_HELP = (
    "Shortcut keys:\n"
    "  - Main menu: L login, R register, I system information, H help, Q exit.\n"
    "  - Regular user menu: B borrow, R return, V reserve, Q query, X cancel reservation.\n"
    "  - Administrator menu: U users, B books, C circulation, S statistics, D data,\n"
    "    F regular user functions, K backup, L logs.\n"
    "  - Book menu: A add, U update, D delete, S search, L list, T status.\n"
    "  - Any menu: 0 goes back, ? shows the help for that menu, /cancel aborts input."
)

MAIN_HELP = (
    "Main menu: log in with your student ID, register a new account, view system\n"
    "information, read help, or exit. Type the number or shortcut letter to choose."
)
USER_MENU_HELP = (
    "Regular user menu: borrow, return, reserve, and query books.\n"
    "Choose 0 to log out and return to the main menu."
)
ADMIN_MENU_HELP = (
    "Administrator menu: manage users, books, circulation, statistics, data import/export,\n"
    "backups, and logs. Regular user functions are available through option F.\n"
    "Choose 0 to log out and return to the main menu."
)
BOOK_MENU_HELP = "Book management: add, update, delete, search, list, and check the status of books."
USER_MGMT_HELP = "User management: list, view, add, update, change permission, or delete accounts."

_STATUS_TEXT = {True: "[OK] ", False: "[ERROR] "}


def _show(ok, message):
    print(_STATUS_TEXT[bool(ok)] + message)


def _non_empty(value):
    return (bool(value.strip()), "Input cannot be empty.")


def _print_books(books):
    if not books:
        print("No books found.")
        return
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Pub. date", "Stock", "Available", "Reserved"]
    rows = [
        [b.book_id, b.book_name, b.author, b.category or "-", b.publisher or "-",
         b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_bookinged]
        for b in books
    ]
    print_table(headers, rows)


def _print_users(users):
    if not users:
        print("No users found.")
        return
    headers = ["Student ID", "Name", "Role", "Contact", "Created"]
    rows = [
        [u.student_id, u.name, u.role_name, u.tel or "-", (u.create_time or "-")]
        for u in users
    ]
    print_table(headers, rows)


def _print_loans(rows, with_user=False):
    if not rows:
        print("No records found.")
        return
    if with_user:
        headers = ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"]
        table = [
            [r["StudentId"], r["UserName"], r["BookId"], r["BookName"], r["BorrowTime"],
             r["due_date"], "OVERDUE" if r["overdue"] else "On loan"]
            for r in rows
        ]
    else:
        headers = ["Book ID", "Title", "Borrowed", "Due", "Returned", "Status"]
        table = []
        for r in rows:
            if r["BorrowState"]:
                status = "OVERDUE" if r["overdue"] else "On loan"
            else:
                status = "Returned"
            table.append([r["BookId"], r["BookName"], r["BorrowTime"], r.get("due_date", "") or "-",
                          r["ReturnTime"] or "-", status])
    print_table(headers, table)


def _print_book_detail(book):
    print(f"  Book ID      : {book.book_id}")
    print(f"  Title        : {book.book_name}")
    print(f"  Author       : {book.author}")
    print(f"  Category     : {book.category or '-'}")
    print(f"  Publisher    : {book.publisher or '-'}")
    print(f"  Pub. date    : {book.publish_time or '-'}")
    print(f"  Stock        : {book.num_storage}")
    print(f"  Available    : {book.num_can_borrow}")
    print(f"  Reserved     : {book.num_bookinged}")


class LibraryApp:
    """Owns the menu tree and coordinates services with console interaction."""

    def __init__(self):
        self.auth = auth_service

    # ----- permission helpers ---------------------------------------------

    def _require_login(self) -> bool:
        if not self.auth.is_logged_in():
            print("Authentication required. Please log in first.")
            return False
        return True

    def _require_admin(self) -> bool:
        if not self.auth.is_admin():
            print("Access denied: administrator privileges are required.")
            return False
        return True

    # ----- main menu -------------------------------------------------------

    def run(self):
        items = [
            MenuItem("1", "L", "User login", self.login_action),
            MenuItem("2", "R", "User registration", self.register_action),
            MenuItem("3", "I", "System information", self.system_info_action),
            MenuItem("4", "H", "Help", self.help_action),
            MenuItem("5", "Q", "Exit system", self.exit_action),
        ]
        print_header("Library Management System")
        run_menu("Main Menu", items, back_label="Exit system", help_text=MAIN_HELP)

    def login_action(self):
        sid = ask("Student ID (/cancel to abort): ", validator.validate_student_id)
        if sid is None:
            return
        password = read_input("Password: ").strip()
        ok, message = self.auth.login(sid, password)
        _show(ok, message)
        if not ok:
            return
        try:
            if self.auth.current_user.is_admin:
                self.admin_menu()
            else:
                self.user_menu()
        finally:
            self.auth.logout()

    def register_action(self):
        print_header("User Registration")
        sid = ask("Student ID (1-20 letters/digits): ", validator.validate_student_id)
        if sid is None:
            return
        name = ask("Name: ", validator.validate_name)
        if name is None:
            return
        password = ask("Password (6-32 characters): ", validator.validate_password)
        if password is None:
            return
        confirm_password = read_input("Confirm password: ").strip()
        if confirm_password != password:
            print("[ERROR] The passwords do not match. Registration cancelled.")
            return
        tel = ask("Contact phone/email (optional): ", validator.validate_tel, optional=True)
        if tel is None:
            return
        ok, message = user_service.register_user(sid, name, password, tel or None)
        _show(ok, message)

    def system_info_action(self):
        print_header("System Information")
        print("Application   : Library Management System")
        print(f"Database mode : {db_mode_manager.current_mode or db_mode_manager.select_database_mode()}")
        print(f"Database file : {db_manager.db_path}")
        status = "CONNECTED" if db_manager.test_connection() else "NOT AVAILABLE"
        print(f"Database status: {status}")
        for table in TABLE_NAMES:
            columns = ", ".join(c["name"] for c in db_manager.get_table_info(table))
            print(f"Table {table:<10}: {columns}")
        overview = statistics_service.get_overview()
        print(f"Total books   : {overview['total_books']}")
        print(f"Total users   : {overview['total_users']}")
        print(f"Active loans  : {overview['active_loans']}")
        print(f"Reservations  : {overview['reservations']}")
        print(f"Log file      : {settings.FILE_PATHS['log_file']}")
        print(f"Backup folder : {settings.BACKUP_DIR}")
        print(f"Chart folder  : {settings.CHARTS_DIR}")
        print(f"Auto backup   : every {settings.BACKUP_INTERVAL_HOURS} hour(s)")
        print(f"Loan rules    : {settings.LOAN_PERIOD_DAYS}-day loans; limit {settings.MAX_BORROW_USER} "
              f"(users) / {settings.MAX_BORROW_ADMIN} (administrators)")

    def help_action(self):
        items = [
            MenuItem("1", "", "Input format instructions", lambda: print(INPUT_HELP)),
            MenuItem("2", "", "Function descriptions", lambda: print(FUNCTION_HELP)),
            MenuItem("3", "", "Shortcut keys", lambda: print(SHORTCUT_HELP)),
        ]
        run_menu("Help", items, back_label="Back to main menu", help_text=SHORTCUT_HELP)

    def exit_action(self):
        raise ExitApplication()

    # ----- regular user menus ---------------------------------------------

    def user_menu(self, back_label="Logout"):
        if not self._require_login():
            return
        user = self.auth.current_user
        items = [
            MenuItem("1", "B", "Borrow book", self.borrow_action),
            MenuItem("2", "R", "Return book", self.return_action),
            MenuItem("3", "V", "Reserve book", self.reserve_action),
            MenuItem("4", "Q", "Query books and records", self.query_menu),
            MenuItem("5", "X", "Cancel reservation", self.cancel_reservation_action),
        ]
        run_menu(f"Regular User Menu - {user.name} ({user.student_id})", items,
                 back_label=back_label, help_text=USER_MENU_HELP)

    def borrow_action(self):
        if not self._require_login():
            return
        bid = ask("Book ID to borrow (/cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        ok, message = borrow_service.borrow_book(self.auth.current_user.student_id, bid)
        _show(ok, message)

    def return_action(self):
        if not self._require_login():
            return
        bid = ask("Book ID to return (/cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        ok, message = borrow_service.return_book(self.auth.current_user.student_id, bid)
        _show(ok, message)

    def reserve_action(self):
        if not self._require_login():
            return
        bid = ask("Book ID to reserve (/cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        ok, message = borrow_service.reserve_book(self.auth.current_user.student_id, bid)
        _show(ok, message)

    def cancel_reservation_action(self):
        if not self._require_login():
            return
        bid = ask("Book ID of the reservation to cancel (/cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        ok, message = borrow_service.cancel_reservation(self.auth.current_user.student_id, bid)
        _show(ok, message)

    def query_menu(self):
        if not self._require_login():
            return
        items = [
            MenuItem("1", "S", "Search books", self.search_books_action),
            MenuItem("2", "T", "Book status", self.book_status_action),
            MenuItem("3", "H", "My circulation history", self.my_history_action),
        ]
        run_menu("Query Menu", items, back_label="Back to previous menu")

    def search_books_action(self):
        modes = {
            "1": ("title", "Title (partial match)"),
            "2": ("author", "Author (exact match)"),
            "3": ("category", "Category"),
            "4": ("book_id", "Book ID (exact match)"),
            "5": ("publisher", "Publisher"),
        }
        print("Search by:")
        for key, (_, label) in modes.items():
            print(f"  [{key}] {label}")
        choice = read_input("Select search type (/cancel to abort): ").strip()
        if choice.lower() == "/cancel":
            return
        if choice not in modes:
            print("Invalid search type.")
            return
        mode, label = modes[choice]
        keyword = ask(f"Enter {label}: ", _non_empty)
        if keyword is None:
            return
        books = book_service.search_books(mode, keyword)
        print(f"Found {len(books)} book(s).")
        _print_books(books)

    def book_status_action(self):
        bid = ask("Book ID (/cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        status = book_service.get_book_status(bid)
        if status is None:
            print("Book not found.")
            return
        print_header("Book Status")
        _print_book_detail(status["book"])
        print("\nCurrent loans:")
        loans = status["loans"]
        if not loans:
            print("  None")
        for row in loans:
            due = loan_due_date(row["BorrowTime"])
            print(f"  {row['StudentId']} ({row['UserName']}) borrowed {row['BorrowTime']}, "
                  f"due {due.isoformat() if due else '-'}")
        print("Reservation queue:")
        if not status["reservations"]:
            print("  None")
        for row in status["reservations"]:
            print(f"  #{row['BookingState']}: {row['StudentId']} ({row['UserName']})")
        print(f"Times returned so far: {status['returned_count']}")

    def my_history_action(self):
        if not self._require_login():
            return
        data = borrow_service.get_user_circulation(self.auth.current_user.student_id)
        print_header("My Circulation Records")
        print("Currently borrowed:")
        _print_loans(data["current"])
        print("\nReservations:")
        if not data["reservations"]:
            print("No active reservations.")
        else:
            for row in data["reservations"]:
                print(f"  {row['BookId']} - {row['BookName']} (queue number {row['BookingState']})")
        print("\nPast records (returned):")
        _print_loans(data["history"])

    # ----- administrator menus --------------------------------------------

    def admin_menu(self):
        if not self._require_admin():
            return
        user = self.auth.current_user
        items = [
            MenuItem("1", "U", "User management", self.user_management_menu),
            MenuItem("2", "B", "Book management", self.book_management_menu),
            MenuItem("3", "C", "Circulation management", self.circulation_menu),
            MenuItem("4", "S", "System statistics", self.statistics_menu),
            MenuItem("5", "D", "Data import/export", self.data_menu),
            MenuItem("6", "F", "Regular user functions",
                     lambda: self.user_menu(back_label="Back to administrator menu")),
            MenuItem("7", "K", "Backup and recovery", self.backup_menu),
            MenuItem("8", "L", "System logs", self.logs_action),
        ]
        run_menu(f"Administrator Menu - {user.name} ({user.student_id})", items,
                 back_label="Logout", help_text=ADMIN_MENU_HELP)

    def user_management_menu(self):
        if not self._require_admin():
            return
        items = [
            MenuItem("1", "L", "List all users", self.list_users_action),
            MenuItem("2", "V", "View user", self.view_user_action),
            MenuItem("3", "A", "Add user", self.add_user_action),
            MenuItem("4", "U", "Update user information", self.update_user_action),
            MenuItem("5", "P", "Change permission level", self.change_permission_action),
            MenuItem("6", "D", "Delete user", self.delete_user_action),
        ]
        run_menu("User Management", items, help_text=USER_MGMT_HELP)

    def _select_user(self, prompt="Student ID (/cancel to abort): "):
        sid = ask(prompt, validator.validate_student_id)
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print("User not found.")
        return user

    def list_users_action(self):
        if not self._require_admin():
            return
        _print_users(user_service.get_all_users())

    def view_user_action(self):
        if not self._require_admin():
            return
        user = self._select_user()
        if user is None:
            return
        print(f"Student ID : {user.student_id}\nName       : {user.name}\n"
              f"Role       : {user.role_name}\nContact    : {user.tel or '-'}\n"
              f"Created    : {user.create_time or '-'}\nUpdated    : {user.update_time or '-'}")
        data = borrow_service.get_user_circulation(user.student_id)
        print(f"Books on loan: {len(data['current'])}; reservations: {len(data['reservations'])}")

    def add_user_action(self):
        if not self._require_admin():
            return
        sid = ask("New student ID (/cancel to abort): ", validator.validate_student_id)
        if sid is None:
            return
        if user_service.get_user_by_id(sid) is not None:
            print("[ERROR] This student ID already exists.")
            return
        name = ask("Name: ", validator.validate_name)
        if name is None:
            return
        password = ask("Initial password (6-32 characters): ", validator.validate_password)
        if password is None:
            return
        tel = ask("Contact (optional): ", validator.validate_tel, optional=True)
        if tel is None:
            return
        is_admin = confirm("Grant administrator privileges to this user?")
        ok, message = user_service.create_user(sid, name, password, tel or None, is_admin=is_admin)
        _show(ok, message)

    def update_user_action(self):
        if not self._require_admin():
            return
        user = self._select_user()
        if user is None:
            return
        print("Fields: [1] name  [2] contact  [3] password")
        choice = read_input("Select field (/cancel to abort): ").strip()
        if choice.lower() == "/cancel":
            return
        if choice == "1":
            value = ask("New name: ", validator.validate_name)
            if value is None:
                return
            ok, message = user_service.update_user(user.student_id, name=value)
        elif choice == "2":
            value = ask("New contact (blank to clear): ", validator.validate_tel, optional=True)
            if value is None:
                return
            ok, message = user_service.update_user(user.student_id, tel=value)
        elif choice == "3":
            value = ask("New password (6-32 characters): ", validator.validate_password)
            if value is None:
                return
            ok, message = user_service.update_user(user.student_id, password=value)
        else:
            print("Invalid field.")
            return
        _show(ok, message)

    def change_permission_action(self):
        if not self._require_admin():
            return
        user = self._select_user()
        if user is None:
            return
        target = not user.is_admin
        if user.student_id == self.auth.current_user.student_id and not target:
            if not confirm("You are changing your own permission to regular user. Continue?"):
                return
        else:
            verb = "grant administrator" if target else "revoke administrator"
            if not confirm(f"Do you want to {verb} privileges for {user.student_id}?"):
                print("Operation cancelled.")
                return
        ok, message = user_service.set_admin_flag(user.student_id, target)
        _show(ok, message)

    def delete_user_action(self):
        if not self._require_admin():
            return
        user = self._select_user()
        if user is None:
            return
        if user.student_id == self.auth.current_user.student_id:
            print("[ERROR] You cannot delete the account you are logged in with.")
            return
        if not confirm(f"Permanently delete user {user.student_id} ({user.name})? This cannot be undone."):
            print("Deletion cancelled.")
            return
        ok, message = user_service.delete_user(user.student_id)
        _show(ok, message)

    def book_management_menu(self):
        if not self._require_admin():
            return
        items = [
            MenuItem("1", "A", "Add book", self.add_book_action),
            MenuItem("2", "U", "Update book", self.update_book_action),
            MenuItem("3", "D", "Delete book", self.delete_book_action),
            MenuItem("4", "S", "Search books", self.search_books_action),
            MenuItem("5", "L", "List all books", self.list_books_action),
            MenuItem("6", "T", "Book status", self.book_status_action),
        ]
        run_menu("Book Management", items, help_text=BOOK_MENU_HELP)

    def add_book_action(self):
        if not self._require_admin():
            return
        print_header("Add New Book")
        bid = ask("Book ID (ISBN recommended, /cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        if book_service.get_book_by_id(bid) is not None:
            print("[ERROR] A book with this ID already exists.")
            return
        name = ask("Title: ", validator.validate_book_name)
        if name is None:
            return
        author = ask("Author: ", validator.validate_author)
        if author is None:
            return
        category = ask("Category (optional): ", validator.validate_category, optional=True)
        if category is None:
            return
        publisher = ask("Publisher (optional): ", validator.validate_publisher, optional=True)
        if publisher is None:
            return
        publish_time = ask("Publication date YYYY-MM-DD (optional): ",
                           validator.validate_optional_date, optional=True)
        if publish_time is None:
            return
        stock = ask("Stock quantity: ", validator.validate_stock)
        if stock is None:
            return
        ok, message = book_service.add_book(
            book_name=name,
            book_id=bid,
            auth=author,
            category=category or None,
            publisher=publisher or None,
            publish_time=publish_time or None,
            num_storage=int(stock),
        )
        _show(ok, message)

    def update_book_action(self):
        if not self._require_admin():
            return
        bid = ask("Book ID to update (/cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        book = book_service.get_book_by_id(bid)
        if book is None:
            print("Book not found.")
            return
        _print_book_detail(book)
        fields = {
            "1": ("book_name", "New title: ", validator.validate_book_name, False),
            "2": ("auth", "New author: ", validator.validate_author, False),
            "3": ("category", "New category (blank clears): ", validator.validate_category, True),
            "4": ("publisher", "New publisher (blank clears): ", validator.validate_publisher, True),
            "5": ("publish_time", "New publication date YYYY-MM-DD (blank clears): ",
                  validator.validate_optional_date, True),
            "6": ("num_storage", "New stock quantity: ", validator.validate_stock, False),
        }
        print("Fields: [1] title  [2] author  [3] category  [4] publisher  [5] publication date  [6] stock")
        choice = read_input("Select field (/cancel to abort): ").strip()
        if choice.lower() == "/cancel":
            return
        if choice not in fields:
            print("Invalid field.")
            return
        field, prompt, check, optional = fields[choice]
        raw = ask(prompt, check, optional=optional)
        if raw is None:
            return
        if field == "num_storage":
            value = int(raw)
        else:
            value = raw or None
        ok, message = book_service.update_book(bid, **{field: value})
        _show(ok, message)

    def delete_book_action(self):
        if not self._require_admin():
            return
        bid = ask("Book ID to delete (/cancel to abort): ", validator.validate_book_id)
        if bid is None:
            return
        book = book_service.get_book_by_id(bid)
        if book is None:
            print("Book not found.")
            return
        print(f"Book to delete: {book.book_id} - {book.book_name}")
        if not confirm("Permanently delete this book? This cannot be undone."):
            print("Deletion cancelled.")
            return
        ok, message = book_service.delete_book(bid)
        _show(ok, message)

    def list_books_action(self):
        if not self._require_admin():
            return
        _print_books(book_service.get_all_books())

    def circulation_menu(self):
        if not self._require_admin():
            return
        items = [
            MenuItem("1", "L", "Active loans", self.active_loans_action),
            MenuItem("2", "Q", "Reservation queue", self.reservation_queue_action),
            MenuItem("3", "R", "Return a book on behalf of a user", self.return_on_behalf_action),
        ]
        run_menu("Circulation Management", items)

    def active_loans_action(self):
        if not self._require_admin():
            return
        _print_loans(borrow_service.get_active_loans(), with_user=True)

    def reservation_queue_action(self):
        if not self._require_admin():
            return
        rows = borrow_service.get_reservation_queue()
        if not rows:
            print("No reservations in the queue.")
            return
        print_table(["Book ID", "Title", "Queue #", "Student ID", "Name"],
                    [[r["BookId"], r["BookName"], r["BookingState"], r["StudentId"], r["UserName"]]
                     for r in rows])

    def return_on_behalf_action(self):
        if not self._require_admin():
            return
        sid = ask("Student ID (/cancel to abort): ", validator.validate_student_id)
        if sid is None:
            return
        bid = ask("Book ID: ", validator.validate_book_id)
        if bid is None:
            return
        ok, message = borrow_service.return_book(sid, bid)
        _show(ok, message)

    def statistics_menu(self):
        if not self._require_admin():
            return
        items = [
            MenuItem("1", "O", "System overview", self.overview_action),
            MenuItem("2", "C", "Generate statistical charts", self.charts_action),
        ]
        run_menu("System Statistics", items)

    def overview_action(self):
        if not self._require_admin():
            return
        data = statistics_service.get_overview()
        print_header("System Overview")
        print(f"Total books       : {data['total_books']}")
        print(f"Total users       : {data['total_users']}")
        print(f"Current loans     : {data['active_loans']} (overdue: {data['overdue_loans']})")
        print(f"Reservations      : {data['reservations']}")
        print(f"\nBooks with insufficient stock (fewer than {settings.LOW_STOCK_THRESHOLD}):")
        if not data["low_stock"]:
            print("  None")
        else:
            print_table(["Book ID", "Title", "Stock"],
                        [[r["book_id"], r["book_name"], r["num_storage"]] for r in data["low_stock"]])
        print("\nCirculation frequency (most circulated first):")
        if not data["circulation_frequency"]:
            print("  No books.")
        else:
            print_table(["Book ID", "Title", "Times"],
                        [[r["book_id"], r["book_name"], r["times"]] for r in data["circulation_frequency"]])

    def charts_action(self):
        if not self._require_admin():
            return
        try:
            from utils.chart_generator import chart_generator
        except ImportError:
            print("[ERROR] matplotlib is not installed. Install it with: pip install matplotlib")
            return
        data = statistics_service.get_overview()
        paths = chart_generator.generate_statistics_charts(data)
        if not paths:
            print("[ERROR] No charts were generated (no data or a file error occurred).")
            return
        print("Charts saved:")
        for path in paths:
            print(f"  {path}")

    def data_menu(self):
        if not self._require_admin():
            return
        items = [
            MenuItem("1", "E", "Export users to CSV", self.export_users_action),
            MenuItem("2", "B", "Export books to JSON", self.export_books_action),
            MenuItem("3", "I", "Import books (JSON/CSV)", self.import_books_action),
            MenuItem("4", "U", "Import users (JSON/CSV)", self.import_users_action),
        ]
        run_menu("Data Import / Export", items)

    def export_users_action(self):
        if not self._require_admin():
            return
        path = ask("Output file path (blank for default): ", optional=True)
        if path is None:
            return
        result = data_io_service.export_users_csv(path or None)
        if result:
            _show(True, f"Users exported to {result}")
        else:
            _show(False, data_io_service.last_error or "Export failed.")

    def export_books_action(self):
        if not self._require_admin():
            return
        path = ask("Output file path (blank for default): ", optional=True)
        if path is None:
            return
        result = data_io_service.export_books_json(path or None)
        if result:
            _show(True, f"Books exported to {result}")
        else:
            _show(False, data_io_service.last_error or "Export failed.")

    def _run_import(self, importer, label):
        path = ask("Path to the JSON or CSV file (/cancel to abort): ", _non_empty)
        if path is None:
            return
        result = importer(path)
        if result is None:
            _show(False, data_io_service.last_error or f"{label} import failed.")
            return
        added, errors = result
        _show(True, f"{added} {label} record(s) imported.")
        if errors:
            print(f"{len(errors)} record(s) were rejected:")
            for error in errors[:10]:
                print(f"  - {error}")
            if len(errors) > 10:
                print(f"  ... and {len(errors) - 10} more")

    def import_books_action(self):
        if not self._require_admin():
            return
        self._run_import(data_io_service.import_books, "book")

    def import_users_action(self):
        if not self._require_admin():
            return
        self._run_import(data_io_service.import_users, "user")

    def backup_menu(self):
        if not self._require_admin():
            return
        items = [
            MenuItem("1", "B", "Back up database now", self.backup_now_action),
            MenuItem("2", "R", "Restore database from a backup", self.restore_action),
            MenuItem("3", "L", "List backups", self.list_backups_action),
        ]
        run_menu("Backup and Recovery", items)

    def backup_now_action(self):
        if not self._require_admin():
            return
        path = backup_service.backup_database()
        if path:
            _show(True, f"Backup created: {path}")
        else:
            _show(False, "Backup failed. See the system log for details.")

    def list_backups_action(self):
        if not self._require_admin():
            return
        backups = backup_service.list_backups()
        if not backups:
            print("No backups found.")
            return
        for path in backups:
            print(f"  {path}")

    def restore_action(self):
        if not self._require_admin():
            return
        backups = backup_service.list_backups()
        if not backups:
            print("No backups found.")
            return
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
        choice = read_input("Select a backup number (/cancel to abort): ").strip()
        if choice.lower() == "/cancel" or not choice.isdigit() or not 1 <= int(choice) <= len(backups):
            print("Restore cancelled.")
            return
        selected = backups[int(choice) - 1]
        if not confirm("Restore from this backup? Current data will be replaced "
                       "(a safety backup is created first)."):
            print("Restore cancelled.")
            return
        ok = backup_service.restore_database(selected)
        _show(ok, "Database restored successfully." if ok else "Restore failed. See the system log.")

    def logs_action(self):
        if not self._require_admin():
            return
        lines = read_recent_logs(30)
        if lines is None:
            print("[ERROR] The log file could not be read.")
            return
        if not lines:
            print("No log entries yet.")
            return
        print_header(f"Recent log entries ({settings.LOG_FILE})")
        for line in lines:
            print(line)
