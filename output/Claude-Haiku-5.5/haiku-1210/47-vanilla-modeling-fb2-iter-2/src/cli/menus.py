"""Multi-level command-line menus and their workflows."""
import os
from dataclasses import asdict

from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.query_service import query_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, read_log_tail
from utils.validators import validator
from cli.console import (InputClosed, ask, ask_password, ask_validated, confirm, pause,
                         print_table)
from datetime import datetime

EXIT = "exit"

BOOK_COLUMNS = [
    ("bookId", "Book ID", 14), ("bookName", "Title", 22), ("author", "Author", 12),
    ("category", "Category", 10), ("publisher", "Publisher", 14),
    ("publishTime", "Published", 11), ("numStorage", "Stock", 6),
    ("numCanBorrow", "Avail", 6), ("numBookinged", "Queue", 6),
]

HELP_INPUT = """\
Input format instructions
  Student ID : 1-20 letters or digits (no spaces or symbols), e.g. 2024001
  Name       : 1-20 characters; Chinese or English letters, spaces, . ' -
  Password   : 6-32 characters (stored as an MD5 hash)
  Contact    : optional; phone (digits, + - ( ) allowed) or email, max 30 characters
  Book ID    : 1-30 characters (letters, digits, - _ .), ISBN recommended, must be unique
  Title      : 1-30 characters;  Author: 1-20;  Category: 1-10;  Publisher: 1-30
  Date       : YYYY-MM-DD (a real calendar date), e.g. 2023-09-01
  Quantity   : non-negative whole number
  Any prompt : type :q to cancel the current operation
"""

HELP_FUNCTIONS = """\
Function descriptions
  Register     : create a regular user account (the first account becomes administrator)
  Login        : sign in; regular users see the user menu, administrators the admin menu
  Borrow       : borrow an available book (max 5 for users, 10 for administrators)
  Return       : return a borrowed book; the reservation queue is updated automatically
  Reserve      : join the queue for an out-of-stock book (queue number is shown)
  Query        : search books by title (fuzzy), author, category, book ID or publisher
  History      : view current loans, reservations and past returns
  Admin        : manage users and roles, manage books, circulation, statistics and charts,
                 import/export (JSON/CSV), backup and restore, system log
  Deletion     : users and books require explicit confirmation; books with circulation
                 records cannot be deleted
"""

HELP_SHORTCUTS = """\
Shortcut keys
  Any menu : H = help, 0 or B = back (main menu: exit the system)
  Main     : L = login, R = register, I = system information
  User     : W = borrow, T = return, V = reserve, Q = query, M = history, C = cancel reservation
  Query    : T = title, A = author, G = category, I = book ID, P = publisher, S = status, L = list
  Admin    : U = users, K = books, C = circulation, S = statistics, D = data, F = user functions
  Users    : L = list, A = add, V = view, E = edit, P = role, X = delete
  Books    : A = add, E = edit, X = delete, S = search, L = list, V = status
  Data     : E/J/V = export users CSV / books JSON / books CSV, I = import books,
             M = import users, N = backup now, R = restore, A = auto backup, G = log
"""


def _safe_call(handler):
    try:
        handler()
    except (InputClosed, KeyboardInterrupt):
        raise
    except Exception as exc:  # keep the program running on unexpected errors
        log_error(getattr(handler, "__name__", "menu"), repr(exc))
        print("  An unexpected error occurred; the operation was cancelled. "
              "Details were written to the log.")
        pause()


class Menu:
    def __init__(self, title, items, root=False):
        self.title = title
        self.items = items  # list of (number, shortcut_key, label, handler)
        self.root = root

    def show(self):
        print(f"\n==== {self.title} ====")
        for number, key, label, _ in self.items:
            hint = f"  [{key.upper()}]" if key else ""
            print(f"  {number}. {label}{hint}")
        print(f"  0. {'Exit system' if self.root else 'Back'}  [0 or B]")
        print("  H. Help")

    def run(self):
        while True:
            self.show()
            choice = ask("Enter option: ").lower()
            if choice in ("0", "b"):
                return EXIT if self.root else None
            if choice == "h":
                show_help()
                continue
            for number, key, _label, handler in self.items:
                if choice == number or (key and choice == key):
                    _safe_call(handler)
                    break
            else:
                print("  Invalid option. Enter a number or the shortcut key shown in the menu.")


def admin_only(fn):
    def wrapper(*args, **kwargs):
        if not auth_service.is_admin():
            print("  Access denied: administrator privileges are required.")
            pause()
            return None
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper


def login_required(fn):
    def wrapper(*args, **kwargs):
        if not auth_service.is_logged_in():
            print("  Authentication required. Please log in first.")
            pause()
            return None
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper


def current_sid():
    user = auth_service.current_user
    return user.studentId if user else None


def show_help():
    while True:
        print("\n==== Help ====")
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut keys")
        print("  0. Back")
        choice = ask("Select help topic: ").lower()
        if choice in ("0", "b", ""):
            return
        if choice == "1":
            print("\n" + HELP_INPUT)
        elif choice == "2":
            print("\n" + HELP_FUNCTIONS)
        elif choice == "3":
            print("\n" + HELP_SHORTCUTS)
        else:
            print("  Invalid topic.")
            continue
        pause()


def show_system_info():
    print("\n-- System information --")
    print(f"  Database mode : {db_mode_manager.current_mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.get_table_structure(table)
            names = ", ".join(c["name"] for c in columns)
            print(f"  Table {table:<9}: {names}")
        except Exception:
            print(f"  Table {table:<9}: unavailable")
    print(f"  Log file      : {settings.FILE_PATHS['log_file']}")
    print(f"  Charts dir    : {settings.FILE_PATHS['charts_dir']}")
    print(f"  Backup dir    : {settings.FILE_PATHS['backup_dir']}")
    pause()


def _ask_new_password():
    while True:
        pwd = ask_password("Password (6-32 characters): ")
        ok, msg = validator.validate_password(pwd)
        if not ok:
            print(f"  Invalid input: {msg}")
            continue
        again = ask_password("Confirm password: ")
        if again != pwd:
            print("  Passwords do not match. Please try again.")
            continue
        return pwd


# ----- main menu flows -------------------------------------------------------
def login_flow():
    sid = ask("Student ID: ")
    pwd = ask_password("Password: ")
    ok, msg = auth_service.login(sid, pwd)
    print("  " + msg)
    if not ok:
        pause()
        return
    try:
        for title in borrow_service.get_ready_reservations(auth_service.current_user.studentId):
            print(f"  Notice: '{title}' is now available for you to borrow.")
        if auth_service.is_admin():
            build_admin_menu().run()
        else:
            build_user_menu().run()
    finally:
        auth_service.logout()
        print("  You have logged out.")


def register_flow():
    print("\n-- User registration --")
    sid = ask_validated("Student ID (1-20 letters/digits)", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is not None:
        print("  This student ID is already registered.")
        pause()
        return
    name = ask_validated("Name", validator.validate_name)
    if name is None:
        return
    pwd = _ask_new_password()
    tel = ask_validated("Contact (phone or email)", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, pwd, tel or None)
    print("  " + msg)
    pause()


def build_main_menu():
    return Menu("Library Management System - Main Menu", [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", show_system_info),
        ("4", "", "Help", show_help),
    ], root=True)


# ----- regular user menus ----------------------------------------------------
@login_required
def borrow_flow():
    bid = ask_validated("Book ID to borrow", validator.validate_book_id)
    if bid is None:
        return
    _, msg = borrow_service.borrow_book(current_sid(), bid)[0], borrow_service.borrow_book
    print("  " + msg if False else "")  # placeholder replaced below


@login_required
def _borrow():
    bid = ask_validated("Book ID to borrow", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.borrow_book(current_sid(), bid)
    print("  " + msg)
    pause()


@login_required
def _return():
    bid = ask_validated("Book ID to return", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(current_sid(), bid)
    print("  " + msg)
    pause()


@login_required
def _reserve():
    bid = ask_validated("Book ID to reserve", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.reserve_book(current_sid(), bid)
    print("  " + msg)
    pause()


@login_required
def _cancel_reservation():
    bid = ask_validated("Book ID of reservation to cancel", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.cancel_reservation(current_sid(), bid)
    print("  " + msg)
    pause()


@login_required
def _history():
    hist = borrow_service.get_user_history(current_sid())
    cols = [("book_id", "Book ID", 14), ("book_name", "Title", 22), ("borrow_time", "Borrow/Reserve", 14),
            ("return_time", "Returned", 11), ("due_date", "Due", 11), ("status", "Status", 20)]
    print("\n-- Currently borrowed --")
    print_table(hist["borrowing"], cols)
    print("\n-- Reservations --")
    print_table(hist["reserved"], cols)
    print("\n-- Past records (returned) --")
    print_table(hist["returned"], cols)
    pause()


def _print_book_detail(book):
    print(f"  Book ID     : {book.bookId}")
    print(f"  Title       : {book.bookName}")
    print(f"  Author      : {book.author}")
    print(f"  Category    : {book.category or '-'}")
    print(f"  Publisher   : {book.publisher or '-'}")
    print(f"  Published   : {book.publishTime or '-'}")
    print(f"  Stock       : {book.numStorage}")
    print(f"  Available   : {book.numCanBorrow}")
    print(f"  Reservations: {book.numBookinged}")


def _print_books(books):
    print_table([asdict(b) for b in books], BOOK_COLUMNS)
    print(f"  {len(books)} book(s) found.")


def search_flow(kind):
    labels = {"title": "Title keyword (fuzzy)", "author": "Author (exact)",
              "category": "Category (exact)", "book_id": "Book ID (exact)",
              "publisher": "Publisher (exact)"}
    value = ask_validated(labels[kind], validator.validate_search_text)
    if value is None:
        return
    _print_books(book_service.search_books(**{kind: value}))
    pause()


def book_status_flow():
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    status = query_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        pause()
        return
    _print_book_detail(status["book"])
    print(f"  On loan     : {status['on_loan_count']}")
    print("  Current loans and reservation queue:")
    print_table(status["records"], [("student_id", "Student ID", 12), ("name", "Name", 12),
                                    ("state", "State", 24), ("date", "Date", 12)])
    pause()


def list_books_flow():
    _print_books(book_service.get_all_books())
    pause()


def build_query_menu():
    return Menu("Query Books", [
        ("1", "t", "Search by title (fuzzy)", lambda: search_flow("title")),
        ("2", "a", "Search by author", lambda: search_flow("author")),
        ("3", "g", "Search by category", lambda: search_flow("category")),
        ("4", "i", "Search by book ID", lambda: search_flow("book_id")),
        ("5", "p", "Search by publisher", lambda: search_flow("publisher")),
        ("6", "s", "Book status and circulation", book_status_flow),
        ("7", "l", "List all books", list_books_flow),
    ])


def build_user_menu():
    return Menu("Regular User Menu", [
        ("1", "w", "Borrow a book", _borrow),
        ("2", "t", "Return a book", _return),
        ("3", "v", "Reserve a book (queue)", _reserve),
        ("4", "q", "Query books", lambda: build_query_menu().run()),
        ("5", "m", "My circulation history", _history),
        ("6", "c", "Cancel a reservation", _cancel_reservation),
    ])


# ----- administrator menus ---------------------------------------------------
def _list_users_rows():
    return [{"studentId": u.studentId, "name": u.name, "role": u.role_name,
             "tel": u.tel or "-", "createTime": u.createTime or "-"}
            for u in user_service.get_all_users()]


USER_COLUMNS = [("studentId", "Student ID", 12), ("name", "Name", 14), ("role", "Role", 14),
                ("tel", "Contact", 20), ("createTime", "Created", 20)]


@admin_only
def list_users_flow():
    print_table(_list_users_rows(), USER_COLUMNS)
    pause()


@admin_only
def add_user_flow():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is not None:
        print("  This student ID is already registered.")
        pause()
        return
    name = ask_validated("Name", validator.validate_name)
    if name is None:
        return
    pwd = _ask_new_password()
    tel = ask_validated("Contact", validator.validate_tel, optional=True)
    if tel is None:
        return
    role = ask("Role: 1 = regular user, 2 = administrator [1]: ")
    is_admin = 1 if role == "2" else 0
    ok, msg = user_service.add_user(sid, name, pwd, tel or None, is_admin)
    print("  " + msg)
    pause()


@admin_only
def view_user_flow():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
    else:
        print(f"  Student ID : {user.studentId}\n  Name       : {user.name}\n"
              f"  Role       : {user.role_name}\n  Contact    : {user.tel or '-'}\n"
              f"  Created    : {user.createTime}\n  Updated    : {user.updateTime}")
    pause()


@admin_only
def update_user_flow():
    sid = ask_validated("Student ID to edit", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    print("  Press Enter to keep the current value.")
    name = ask_validated("New name", validator.validate_name, optional=True)
    if name is None:
        return
    pwd = ask_password("New password (Enter to keep): ")
    if pwd and not validator.validate_password(pwd)[0]:
        print(f"  Invalid input: {validator.validate_password(pwd)[1]}; password unchanged.")
        pwd = ""
    tel = ask_validated("New contact", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, msg = user_service.update_user(sid, name=name or None, password=pwd or None,
                                       tel=tel if tel != "" else None)
    print("  " + msg)
    pause()


@admin_only
def change_role_flow():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return
    print(f"  Current role of {sid}: {user.role_name}")
    choice = ask("New role: 1 = regular user, 2 = administrator: ")
    if choice not in ("1", "2"):
        print("  Invalid choice; no change made.")
        pause()
        return
    if not confirm(f"Change the role of {sid} to {'administrator' if choice == '2' else 'regular user'}?"):
        print("  Change cancelled.")
        pause()
        return
    ok, msg = user_service.set_permission(sid, choice == "2")
    print("  " + msg)
    pause()


@admin_only
def delete_user_flow():
    sid = ask_validated("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        pause()
        return
    if not confirm(f"Permanently delete user {sid}?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, msg = user_service.delete_user(sid)
    print("  " + msg)
    pause()


def build_user_management_menu():
    return Menu("User Management", [
        ("1", "l", "List all users", list_users_flow),
        ("2", "a", "Add user", add_user_flow),
        ("3", "v", "View user", view_user_flow),
        ("4", "e", "Edit user", update_user_flow),
        ("5", "p", "Change permission (role)", change_role_flow),
        ("6", "x", "Delete user", delete_user_flow),
    ])


@admin_only
def add_book_flow():
    print("\n-- Add book --")
    name = ask_validated("Book title (1-30 characters)", validator.validate_book_name)
    if name is None:
        return
    bid = None
    while bid is None:
        candidate = ask_validated("Book ID (unique, ISBN recommended)", validator.validate_book_id)
        if candidate is None:
            return
        if book_service.get_book_by_id(candidate) is not None:
            print("  Book ID already exists. Please enter a unique Book ID.")
            continue
        bid = candidate
    author = ask_validated("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return
    category = ask_validated("Category (1-10 characters)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_validated("Publisher (1-30 characters)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_validated("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
    if publish_time is None:
        return
    stock = ask_validated("Stock quantity (non-negative integer)", validator.validate_quantity, optional=True)
    if stock is None:
        return
    ok, msg = book_service.add_book(name, bid, author, category or None, publisher or None,
                                    publish_time or None, stock or 0)
    print("  " + msg)
    pause()


@admin_only
def update_book_flow():
    bid = ask_validated("Book ID to update", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    _print_book_detail(book)
    print("  Press Enter to keep the current value of any field.")
    fields_spec = [
        ("book_name", "Title", validator.validate_book_name),
        ("author", "Author", validator.validate_author),
        ("category", "Category", validator.validate_category),
        ("publisher", "Publisher", validator.validate_publisher),
        ("publish_time", "Publication date", validator.validate_date),
        ("num_storage", "Stock quantity", validator.validate_quantity),
    ]
    changes = {}
    for key, label, fn in fields_spec:
        value = ask_validated(f"New {label}", fn, optional=True)
        if value is None:
            print("  Update cancelled.")
            return
        if value != "":
            changes[key] = value
    if not changes:
        print("  No changes were made.")
        pause()
        return
    ok, msg = book_service.update_book(bid, **changes)
    print("  " + msg)
    pause()


@admin_only
def delete_book_flow():
    bid = ask_validated("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        pause()
        return
    _print_book_detail(book)
    if not confirm(f"Permanently delete book '{book.bookName}' ({bid})?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, msg = book_service.delete_book(bid)
    print("  " + msg)
    pause()


@admin_only
def book_list_admin():
    _print_books(book_service.get_all_books())
    pause()


def build_book_management_menu():
    return Menu("Book Management", [
        ("1", "a", "Add book", add_book_flow),
        ("2", "e", "Update book", update_book_flow),
        ("3", "x", "Delete book", delete_book_flow),
        ("4", "s", "Search books", lambda: build_query_menu().run()),
        ("5", "l", "List all books", book_list_admin),
        ("6", "v", "Book status and circulation", book_status_flow),
    ])


@admin_only
def show_loans(overdue_only=False):
    rows = borrow_service.get_overdue_loans() if overdue_only else borrow_service.get_active_loans()
    print_table(rows, [("student_id", "Student ID", 12), ("name", "Name", 10),
                       ("book_id", "Book ID", 14), ("book_name", "Title", 20),
                       ("borrow_time", "Borrowed", 11), ("due_date", "Due", 11),
                       ("status", "Status", 9)])
    pause()


@admin_only
def show_queues():
    print_table(borrow_service.get_reservation_queues(),
                [("queue", "Queue", 6), ("book_id", "Book ID", 14), ("book_name", "Title", 20),
                 ("student_id", "Student ID", 12), ("name", "Name", 12)])
    pause()


@admin_only
def admin_return_flow():
    sid = ask_validated("Student ID", validator.validate_student_id)
    if sid is None:
        return
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(sid, bid)
    print("  " + msg)
    pause()


def build_circulation_menu():
    return Menu("Circulation Management", [
        ("1", "l", "Active loans", lambda: show_loans(False)),
        ("2", "o", "Overdue loans", lambda: show_loans(True)),
        ("3", "r", "Reservation queues", show_queues),
        ("4", "t", "Return a book on behalf of a user", admin_return_flow),
    ])


@admin_only
def show_overview():
    s = query_service.get_system_statistics()
    print(f"\n  Total books          : {s['total_books']}")
    print(f"  Total users          : {s['total_users']}")
    print(f"  Current loans        : {s['active_loans']}")
    print(f"  Current reservations : {s['active_reservations']}")
    pause()


@admin_only
def show_low_stock():
    s = query_service.get_system_statistics()
    print(f"\n  Books with stock below {settings.LOW_STOCK_THRESHOLD}:")
    print_table(s["low_stock"], [("book_id", "Book ID", 14), ("book_name", "Title", 30),
                                 ("stock", "Stock", 6)])
    pause()


@admin_only
def show_circulation_ranking():
    s = query_service.get_system_statistics()
    rows = [dict(rank=i, **item) for i, item in enumerate(s["circulation"], 1)]
    print_table(rows, [("rank", "Rank", 6), ("book_id", "Book ID", 14), ("book_name", "Title", 30),
                       ("times", "Times circulated", 16)])
    pause()


@admin_only
def generate_charts_flow():
    paths = query_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data or a plotting error occurred).")
    for path in paths:
        print(f"  Chart saved: {path}")
    pause()


def build_stats_menu():
    return Menu("System Statistics", [
        ("1", "o", "Overview", show_overview),
        ("2", "l", "Low stock books", show_low_stock),
        ("3", "r", "Circulation frequency ranking", show_circulation_ranking),
        ("4", "c", "Generate statistical charts (PNG)", generate_charts_flow),
    ])


def _default_export_path(name, ext):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(settings.FILE_PATHS["data_dir"], "exports", f"{name}_{stamp}.{ext}")


@admin_only
def export_users_flow():
    path = ask("Output file [data/exports/users_*.csv]: ") or _default_export_path("users", "csv")
    print("  " + import_export_service.export_users_csv(path)[1])
    pause()


@admin_only
def export_books_flow(fmt):
    ext = fmt
    path = ask(f"Output file [data/exports/books_*.{ext}]: ") or _default_export_path("books", ext)
    if fmt == "json":
        msg = import_export_service.export_books_json(path)[1]
    else:
        msg = import_export_service.export_books_csv(path)[1]
    print("  " + msg)
    pause()


@admin_only
def import_books_flow():
    path = ask("Input file (.json or .csv): ")
    if not path:
        return
    print("  " + import_export_service.import_books(path)[1])
    pause()


@admin_only
def import_users_flow():
    path = ask("Input file (.json or .csv): ")
    if not path:
        return
    print("  " + import_export_service.import_users(path)[1])
    pause()


@admin_only
def backup_now_flow():
    path = backup_service.create_backup()
    print(f"  Backup created: {path}" if path else "  Backup failed. See the log for details.")
    pause()


@admin_only
def restore_flow():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files were found in data/backup.")
        pause()
        return
    for i, path in enumerate(backups, 1):
        print(f"  {i}. {os.path.basename(path)}")
    choice = ask("Select backup number (Enter to cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  Restore cancelled.")
        pause()
        return
    path = backups[int(choice) - 1]
    if not confirm("Restoring will OVERWRITE the current database."):
        print("  Restore cancelled.")
        pause()
        return
    if backup_service.restore_backup(path):
        auth_service.refresh()
        print("  Database restored. A safety backup of the previous data was created.")
    else:
        print("  Restore failed. See logs/system.log for details.")
    pause()


@admin_only
def auto_backup_flow():
    started = backup_service.start_periodic_backup()
    if started:
        print(f"  Automatic backups started (every {settings.BACKUP_INTERVAL_SECONDS // 3600} hours, "
              f"saved to {settings.FILE_PATHS['backup_dir']}).")
    else:
        print("  Automatic backups are already running.")
    pause()


@admin_only
def view_log_flow():
    lines = read_log_tail(30)
    if lines is None:
        print("  The log file is unavailable (missing or not readable).")
    else:
        for line in lines:
            print("  " + line)
    pause()


def build_data_menu():
    return Menu("Data Import/Export and Backup", [
        ("1", "e", "Export users (CSV)", export_users_flow),
        ("2", "j", "Export books (JSON)", lambda: export_books_flow("json")),
        ("3", "v", "Export books (CSV)", lambda: export_books_flow("csv")),
        ("4", "i", "Import books (JSON/CSV)", import_books_flow),
        ("5", "m", "Import users (JSON/CSV)", import_users_flow),
        ("6", "n", "Back up database now", backup_now_flow),
        ("7", "r", "Restore database from backup", restore_flow),
        ("8", "a", "Start automatic periodic backup", auto_backup_flow),
        ("9", "g", "View system log (last 30 lines)", view_log_flow),
    ])


@admin_only
def _open_user_management():
    build_user_management_menu().run()


@admin_only
def _open_book_management():
    build_book_management_menu().run()


@admin_only
def _open_circulation():
    build_circulation_menu().run()


@admin_only
def _open_statistics():
    build_stats_menu().run()


@admin_only
def _open_data():
    build_data_menu().run()


@login_required
def _open_user_functions():
    build_user_menu().run()


def build_admin_menu():
    return Menu("Administrator Menu", [
        ("1", "u", "User management", _open_user_management),
        ("2", "k", "Book management", _open_book_management),
        ("3", "c", "Circulation management", _open_circulation),
        ("4", "s", "System statistics and charts", _open_statistics),
        ("5", "d", "Data import/export and backup", _open_data),
        ("6", "f", "Regular user functions", _open_user_functions),
    ])
