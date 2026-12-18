"""Multi-level command-line menus for the library system."""
import functools
import os

from cli.ui import (
    CancelInput,
    MenuItem,
    ask,
    ask_password,
    confirm,
    pause,
    print_message,
    print_menu,
    print_section,
    print_table,
    print_title,
    read_choice,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Pub. date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
LOAN_COLUMNS = [
    ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue"),
]
RESERVATION_COLUMNS = [
    ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("QueueNumber", "Queue #"), ("BorrowTime", "Reserved on"),
]
USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin flag (1=yes)"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]

INPUT_FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 characters, letters and digits only (no spaces or symbols).
  Name       : 1-20 characters; letters (Chinese or English), spaces, '.', '-', apostrophe.
  Password   : cannot be empty (stored as an MD5 hash, never in plain text).
  Contact    : optional, 1-30 characters; digits, letters, + - ( ) @ . and spaces.
  Book ID    : 1-30 characters; letters, digits, '-' and '_' (ISBN recommended).
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, 1-10 characters.  Publisher: optional, 1-30 characters.
  Dates      : YYYY-MM-DD, for example 2024-03-15.
  Stock      : non-negative whole number.
  Import files: JSON (list of records or {"books": [...]} / {"users": [...]}) or CSV with headers.
    Book fields: BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage
    User fields: StudentId, Name, Password, tel, IsAdmin
  Type /cancel at any prompt to abort the current operation.
"""

FUNCTION_HELP = f"""
FUNCTION DESCRIPTIONS
  Regular users:
    Borrow / Return : borrow one copy (max {MAX_BORROW_LIMIT} at a time, {LOAN_PERIOD_DAYS}-day loan)
                      or return a borrowed copy.
    Reserve         : join the first-come queue for a book with no copies available.
    Search / Status : search by title, author, category, ID or publisher; view a book's loans and queue.
    History         : view borrowed (with due dates), reserved, ready-for-pickup and returned records.
  Administrators (in addition to the above):
    User management : list, view, register, edit, delete users and change privilege levels.
    Book management : add, edit, delete books (delete requires confirmation).
    Circulation     : view active loans, overdue loans and the reservation queue.
    Statistics      : totals, low-stock books (stock < {LOW_STOCK_THRESHOLD}), circulation frequency, PNG charts.
    Data            : export users (CSV) and books (JSON), import users/books, backup and restore.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS
  Every menu item can be chosen by its number or its shortcut letter (shown in brackets).
  Main menu : l = login, r = register, i = system info, h = help, q = exit.
  User menu : b = borrow, r = return, v = reserve, c = cancel reservation,
              s = search books, t = book status, h = history, x = logout.
  Admin menu: u = users, k = books, c = circulation, s = statistics, d = data, m = user functions, x = logout.
  Back      : 0 or b (in submenus).   Cancel a prompt: /cancel.
"""


def require_login(func):
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        if not auth_service.is_logged_in():
            print("Permission denied: please log in first.")
            return None
        return func(self, *args, **kwargs)
    return wrapper


def require_admin(func):
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        if not auth_service.is_admin():
            print("Permission denied: administrator access required.")
            return None
        return func(self, *args, **kwargs)
    return wrapper


def current_sid():
    return auth_service.current_user["StudentId"]


def ask_path(prompt):
    return ask(prompt, max_length=500).strip("\"'")


def guarded(action):
    """Run a menu action, converting errors into friendly messages."""
    try:
        action()
    except CancelInput:
        print("\nOperation cancelled.")
    except EOFError:
        raise
    except DatabaseError as exc:
        print(f"\n[ERROR] {exc}")
    except Exception as exc:  # the program must keep running
        log_error("MENU", repr(exc))
        print("\n[ERROR] An unexpected error occurred. Details were written to the system log.")


def run_menu(title, items):
    """Show a menu until a back/exit item (action None) is selected."""
    while True:
        print_menu(title, items)
        item = read_choice(items)
        if item is None:
            continue
        if item.action is None:
            return
        guarded(item.action)


class LibraryCLI:
    """Entry point for the interactive console application."""

    def run(self):
        run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", self._main_items())
        print("\nThank you for using the Library Management System.")

    # ----- menu definitions ------------------------------------------------
    def _main_items(self):
        return [
            MenuItem("1", "l", "User login", self._login),
            MenuItem("2", "r", "User registration", self._register),
            MenuItem("3", "i", "System information", self._system_info),
            MenuItem("4", "h", "Help information", self._help_menu),
            MenuItem("0", "q", "Exit system", None),
        ]

    def _user_items(self):
        return [
            MenuItem("1", "b", "Borrow a book", self._borrow),
            MenuItem("2", "r", "Return a book", self._return),
            MenuItem("3", "v", "Reserve a book (queue)", self._reserve),
            MenuItem("4", "c", "Cancel my reservation", self._cancel_reservation),
            MenuItem("5", "s", "Search books", self._search_menu),
            MenuItem("6", "t", "Book status and queue", self._book_status),
            MenuItem("7", "h", "My circulation history", self._my_history),
            MenuItem("0", "x", "Logout", None),
        ]

    def _admin_items(self):
        return [
            MenuItem("1", "u", "User management", self._user_management_menu),
            MenuItem("2", "k", "Book management", self._book_management_menu),
            MenuItem("3", "c", "Circulation management", self._circulation_menu),
            MenuItem("4", "s", "System statistics and charts", self._stats_menu),
            MenuItem("5", "d", "Data import/export and backup", self._data_menu),
            MenuItem("6", "m", "Regular user functions", self._user_functions_menu),
            MenuItem("0", "x", "Logout", None),
        ]

    def _back_item(self):
        return MenuItem("0", "b", "Back", None)

    # ----- main menu actions -----------------------------------------------
    def _login(self):
        print_title("USER LOGIN")
        sid = ask("Student ID", validator.validate_student_id)
        password = ask_password("Password")
        ok, message = auth_service.login(sid, password)
        print_message(ok, message)
        if not ok:
            pause()
            return
        try:
            if auth_service.is_admin():
                run_menu("ADMINISTRATOR MENU", self._admin_items())
            else:
                run_menu("USER MENU", self._user_items())
        finally:
            auth_service.logout()
            print("\nYou have been logged out.")

    def _register(self):
        print_title("USER REGISTRATION")
        sid = ask("Student ID (letters and digits, max 20)", validator.validate_student_id)
        name = ask("Name", validator.validate_name)
        password = ask_password("Password")
        confirm_password = ask_password("Confirm password")
        if password != confirm_password:
            print_message(False, "Passwords do not match.")
            return
        tel = ask("Contact phone/email (optional, Enter to skip)", validator.validate_tel, optional=True)
        ok, message = user_service.register_user(sid, name, password, tel or None)
        print_message(ok, message)

    def _system_info(self):
        print_title("SYSTEM INFORMATION")
        print(f"Database mode : {db_mode_manager.mode}")
        print(f"Database file : {db_manager.db_path}")
        print(f"Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
        for table in ("user", "book", "user_book"):
            try:
                columns = db_manager.get_table_info(table)
                print(f"Table {table}: " + ", ".join(c["name"] for c in columns))
            except DatabaseError:
                print(f"Table {table}: unavailable")
        print(f"Log file      : {FILE_PATHS['log_file']}")
        print(f"Chart folder  : {FILE_PATHS['charts_dir']}")
        print(f"Backup folder : {FILE_PATHS['backup_dir']}")
        print(f"Loan limit    : {MAX_BORROW_LIMIT} books, {LOAN_PERIOD_DAYS}-day loan period")
        pause()

    def _help_menu(self):
        items = [
            MenuItem("1", "f", "Input format instructions", self._show_input_help),
            MenuItem("2", "d", "Function descriptions", self._show_function_help),
            MenuItem("3", "k", "Shortcut key prompts", self._show_shortcut_help),
            self._back_item(),
        ]
        run_menu("HELP", items)

    def _show_input_help(self):
        print(INPUT_FORMAT_HELP)
        pause()

    def _show_function_help(self):
        print(FUNCTION_HELP)
        pause()

    def _show_shortcut_help(self):
        print(SHORTCUT_HELP)
        pause()

    # ----- regular user functions ------------------------------------------
    @require_login
    def _user_functions_menu(self):
        run_menu("USER MENU", self._user_items())

    @require_login
    def _borrow(self):
        print_title("BORROW BOOK")
        bid = ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(current_sid(), bid)
        print_message(ok, message)

    @require_login
    def _return(self):
        print_title("RETURN BOOK")
        bid = ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.return_book(current_sid(), bid)
        print_message(ok, message)

    @require_login
    def _reserve(self):
        print_title("RESERVE BOOK")
        bid = ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.reserve_book(current_sid(), bid)
        print_message(ok, message)

    @require_login
    def _cancel_reservation(self):
        print_title("CANCEL RESERVATION")
        bid = ask("Book ID", validator.validate_book_id)
        ok, message = borrow_service.cancel_reservation(current_sid(), bid)
        print_message(ok, message)

    @require_login
    def _search_menu(self):
        items = [
            MenuItem("1", "t", "Search by title (fuzzy)", self._search_by_title),
            MenuItem("2", "a", "Search by author (exact)", self._search_by_author),
            MenuItem("3", "c", "Filter by category", self._search_by_category),
            MenuItem("4", "i", "Search by book ID (exact)", self._search_by_id),
            MenuItem("5", "p", "Search by publisher", self._search_by_publisher),
            self._back_item(),
        ]
        run_menu("BOOK SEARCH", items)

    def _print_books(self, rows):
        print_table(rows, BOOK_COLUMNS)

    def _search_by_title(self):
        keyword = ask("Keyword in title")
        self._print_books(book_service.search_books(title=keyword))

    def _search_by_author(self):
        self._print_books(book_service.search_books(author=ask("Author name")))

    def _search_by_category(self):
        self._print_books(book_service.search_books(category=ask("Category")))

    def _search_by_id(self):
        self._print_books(book_service.search_books(book_id=ask("Book ID", validator.validate_book_id)))

    def _search_by_publisher(self):
        self._print_books(book_service.search_books(publisher=ask("Publisher")))

    @require_login
    def _book_status(self):
        print_title("BOOK STATUS")
        bid = ask("Book ID", validator.validate_book_id)
        status = book_service.get_book_status(bid)
        if status is None:
            print_message(False, "Book not found.")
            return
        book = status["book"]
        print(f"Title       : {book['BookName']}")
        print(f"Book ID     : {book['BookId']}")
        print(f"Author      : {book['Auth']}")
        print(f"Category    : {book['Category'] or '-'}")
        print(f"Publisher   : {book['Publisher'] or '-'}")
        print(f"Publish date: {book['PublishTime'] or '-'}")
        print(f"Stock       : {book['NumStorage']} total, {book['NumCanBorrow']} available, "
              f"{book['NumBookinged']} reserved")
        print_section("Current loans")
        print_table(status["loans"], [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
                                      ("DueDate", "Due date"), ("Overdue", "Overdue")])
        print_section("Reservation queue")
        print_table(status["reservations"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID"),
                                             ("BorrowTime", "Reserved on")])
        print_section("Ready for pickup")
        print_table(status["ready"], [("StudentId", "Student ID")])
        pause()

    @require_login
    def _my_history(self):
        print_title("MY CIRCULATION HISTORY")
        history = borrow_service.get_user_history(current_sid())
        if history is None:
            print_message(False, "Unable to load your history right now.")
            return
        print_section("Currently borrowed")
        print_table(history["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                                          ("Overdue", "Overdue")])
        print_section("Reservation queue")
        print_table(history["reserved"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("BookingState", "Queue #")])
        print_section("Ready for pickup")
        print_table(history["ready"], [("BookId", "Book ID"), ("BookName", "Title")])
        print_section("Returned history")
        print_table(history["returned"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
        pause()

    # ----- administrator: user management ----------------------------------
    @require_admin
    def _user_management_menu(self):
        items = [
            MenuItem("1", "l", "List all users", self._list_users),
            MenuItem("2", "v", "View user details", self._view_user),
            MenuItem("3", "n", "Register new user", self._register),
            MenuItem("4", "e", "Edit user information", self._edit_user),
            MenuItem("5", "d", "Delete user", self._delete_user),
            MenuItem("6", "r", "Change privilege level", self._change_role),
            self._back_item(),
        ]
        run_menu("USER MANAGEMENT", items)

    def _list_users(self):
        print_table(user_service.get_all_users(), USER_COLUMNS)
        pause()

    def _view_user(self):
        sid = ask("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_message(False, "User not found.")
            return
        print_table([user], USER_COLUMNS)
        pause()

    def _edit_user(self):
        sid = ask("Student ID to edit", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_message(False, "User not found.")
            return
        print("Press Enter to keep the current value.")
        fields = {}
        name = ask("New name", validator.validate_name, optional=True)
        if name:
            fields["name"] = name
        password = ask_password("New password", optional=True)
        if password:
            fields["password"] = password
        tel = ask("New contact", validator.validate_tel, optional=True)
        if tel:
            fields["tel"] = tel
        if not fields:
            print_message(False, "No changes entered.")
            return
        if not confirm(f"Save changes to user {sid}?"):
            print("Update cancelled.")
            return
        ok, message = user_service.update_user(sid, **fields)
        print_message(ok, message)

    def _delete_user(self):
        sid = ask("Student ID to delete", validator.validate_student_id)
        if sid == current_sid():
            print_message(False, "You cannot delete the account you are logged into.")
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_message(False, "User not found.")
            return
        if not confirm(f"Delete user {sid} ({user['Name']})? This cannot be undone."):
            print("Deletion cancelled.")
            return
        ok, message = user_service.delete_user(sid)
        print_message(ok, message)

    def _change_role(self):
        sid = ask("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_message(False, "User not found.")
            return
        if sid == current_sid():
            print_message(False, "You cannot change your own privilege level.")
            return
        make_admin = int(user["IsAdmin"] or 0) == 0
        action = "grant administrator rights to" if make_admin else "remove administrator rights from"
        if not confirm(f"Really {action} {sid}?"):
            print("Change cancelled.")
            return
        ok, message = user_service.set_admin(sid, make_admin)
        print_message(ok, message)

    # ----- administrator: book management -----------------------------------
    @require_admin
    def _book_management_menu(self):
        items = [
            MenuItem("1", "l", "List all books", self._list_books),
            MenuItem("2", "a", "Add a book", self._add_book),
            MenuItem("3", "e", "Update a book", self._update_book),
            MenuItem("4", "d", "Delete a book", self._delete_book),
            MenuItem("5", "s", "Search books", self._search_menu),
            MenuItem("6", "t", "Book status and queue", self._book_status),
            self._back_item(),
        ]
        run_menu("BOOK MANAGEMENT", items)

    def _list_books(self):
        self._print_books(book_service.get_all_books())
        pause()

    def _add_book(self):
        print_title("ADD BOOK")
        title = ask("Book title", validator.validate_book_name)
        bid = ask("Book ID (ISBN recommended)", validator.validate_book_id)
        author = ask("Author", validator.validate_author)
        category = ask("Category (optional)", validator.validate_category, optional=True)
        publisher = ask("Publisher (optional)", validator.validate_publisher, optional=True)
        publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
        stock = ask("Stock quantity", validator.validate_stock)
        ok, message = book_service.add_book(title, bid, author, category or None,
                                            publisher or None, publish_time or None, int(stock))
        print_message(ok, message)

    def _update_book(self):
        print_title("UPDATE BOOK")
        bid = ask("Book ID to update", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            print_message(False, "Book not found.")
            return
        print(f"Current: title={book['BookName']}, author={book['Auth']}, "
              f"category={book['Category'] or '-'}, publisher={book['Publisher'] or '-'}, "
              f"publish date={book['PublishTime'] or '-'}, stock={book['NumStorage']}")
        print("Press Enter to keep the current value.")
        fields = {}
        value = ask("New title", validator.validate_book_name, optional=True)
        if value:
            fields["book_name"] = value
        value = ask("New author", validator.validate_author, optional=True)
        if value:
            fields["auth"] = value
        value = ask("New category", validator.validate_category, optional=True)
        if value:
            fields["category"] = value
        value = ask("New publisher", validator.validate_publisher, optional=True)
        if value:
            fields["publisher"] = value
        value = ask("New publication date", validator.validate_optional_date, optional=True)
        if value:
            fields["publish_time"] = value
        value = ask("New stock quantity", validator.validate_stock, optional=True)
        if value:
            fields["num_storage"] = int(value)
        if not fields:
            print_message(False, "No changes entered.")
            return
        if not confirm(f"Save these changes to book {bid}?"):
            print("Update cancelled.")
            return
        ok, message = book_service.update_book(bid, **fields)
        print_message(ok, message)

    def _delete_book(self):
        bid = ask("Book ID to delete", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            print_message(False, "Book not found.")
            return
        if not confirm(f"Delete book '{book['BookName']}' ({bid})? This cannot be undone."):
            print("Deletion cancelled.")
            return
        ok, message = book_service.delete_book(bid)
        print_message(ok, message)

    # ----- administrator: circulation ---------------------------------------
    @require_admin
    def _circulation_menu(self):
        items = [
            MenuItem("1", "l", "Active loans", self._show_active_loans),
            MenuItem("2", "o", "Overdue loans", self._show_overdue_loans),
            MenuItem("3", "r", "Reservation queues", self._show_reservations),
            self._back_item(),
        ]
        run_menu("CIRCULATION MANAGEMENT", items)

    def _show_active_loans(self):
        print_table(borrow_service.get_all_active_loans(), LOAN_COLUMNS)
        pause()

    def _show_overdue_loans(self):
        overdue = [row for row in borrow_service.get_all_active_loans() if row["Overdue"] == "YES"]
        print_table(overdue, LOAN_COLUMNS)
        pause()

    def _show_reservations(self):
        print_table(borrow_service.get_all_reservations(), RESERVATION_COLUMNS)
        pause()

    # ----- administrator: statistics ----------------------------------------
    @require_admin
    def _stats_menu(self):
        items = [
            MenuItem("1", "s", "Summary totals", self._stats_summary),
            MenuItem("2", "w", "Low stock books", self._stats_low_stock),
            MenuItem("3", "f", "Circulation frequency", self._stats_frequency),
            MenuItem("4", "c", "Generate statistical charts", self._stats_charts),
            self._back_item(),
        ]
        run_menu("SYSTEM STATISTICS", items)

    def _stats_summary(self):
        summary = stats_service.get_summary()
        if summary is None:
            print_message(False, "Unable to load statistics.")
            return
        print(f"Total books         : {summary['total_books']}")
        print(f"Total users         : {summary['total_users']}")
        print(f"Current loans       : {summary['active_loans']}")
        print(f"Current reservations: {summary['active_reservations']}")
        pause()

    def _stats_low_stock(self):
        print_section(f"Books with stock below {LOW_STOCK_THRESHOLD}")
        print_table(stats_service.get_low_stock_books(), [("BookName", "Title"),
                                                          ("BookId", "Book ID"),
                                                          ("NumStorage", "Current stock")])
        pause()

    def _stats_frequency(self):
        print_section("Circulation frequency (most circulated first)")
        print_table(stats_service.get_circulation_frequency(),
                    [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")])
        pause()

    def _stats_charts(self):
        paths = stats_service.generate_charts()
        if not paths:
            print_message(False, "No charts were generated (no data or a file error occurred).")
            return
        for path in paths:
            print(f"  Saved: {path}")
        print_message(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}.")

    # ----- administrator: data and backup -----------------------------------
    @require_admin
    def _data_menu(self):
        items = [
            MenuItem("1", "e", "Export users (CSV)", self._export_users),
            MenuItem("2", "j", "Export books (JSON)", self._export_books),
            MenuItem("3", "i", "Import users (JSON/CSV)", self._import_users),
            MenuItem("4", "m", "Import books (JSON/CSV)", self._import_books),
            MenuItem("5", "p", "Backup database now", self._backup_now),
            MenuItem("6", "g", "List backup files", self._list_backups),
            MenuItem("7", "r", "Restore from backup", self._restore_backup),
            self._back_item(),
        ]
        run_menu("DATA IMPORT / EXPORT AND BACKUP", items)

    def _export_users(self):
        ok, message = data_io_service.export_users_csv()
        print_message(ok, message)
        pause()

    def _export_books(self):
        ok, message = data_io_service.export_books_json()
        print_message(ok, message)
        pause()

    def _import_users(self):
        path = ask_path("Path to user file (.json or .csv)")
        ok, message = data_io_service.import_users(path)
        print_message(ok, message)

    def _import_books(self):
        path = ask_path("Path to book file (.json or .csv)")
        ok, message = data_io_service.import_books(path)
        print_message(ok, message)

    def _backup_now(self):
        path = backup_service.backup_database()
        if path:
            print_message(True, f"Backup created: {path}")
        else:
            print_message(False, "Backup failed. See the system log for details.")

    def _list_backups(self):
        backups = backup_service.list_backups()
        if not backups:
            print("No backup files found.")
        for index, path in enumerate(backups, start=1):
            print(f"  {index}. {os.path.basename(path)}")
        pause()

    def _restore_backup(self):
        backups = backup_service.list_backups()
        if backups:
            for index, path in enumerate(backups, start=1):
                print(f"  {index}. {os.path.basename(path)}")
        source = ask_path("Backup file path, or the number from the list above")
        if source.isdigit() and backups and 1 <= int(source) <= len(backups):
            source = backups[int(source) - 1]
        if not confirm("Restoring replaces ALL current data. A safety backup will be made first."):
            print("Restore cancelled.")
            return
        ok, message = backup_service.restore_database(source)
        print_message(ok, message)
