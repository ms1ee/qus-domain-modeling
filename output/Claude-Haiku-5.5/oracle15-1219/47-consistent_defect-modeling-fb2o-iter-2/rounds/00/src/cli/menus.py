"""Multi-level command-line menus: main -> administrator/user -> sub-menus."""
import os

from cli.console import BACK, CancelInput, ask, ask_secret, choose, confirm, print_header, print_table
from config.database_mode import db_mode_manager
from config.settings import (
    APP_NAME,
    APP_VERSION,
    DUPLICATE_BORROW_LIMIT,
    EXPORT_DIR,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_ADMIN,
    MAX_BORROW_USER,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_system_event
from utils.validators import validator

HELP_INPUT_FORMATS = """
Input format instructions
  Student ID : 1-20 characters, letters and digits only (e.g. 2024001).
  Password   : 6-40 characters.
  Name       : 1-20 characters; letters (Chinese or English), spaces, dots, hyphens, apostrophes.
  Contact    : optional, 1-30 characters (phone number or e-mail).
  Book ID    : 1-30 characters, letters/digits/hyphens/underscores/dots (ISBN recommended).
               The same ID cannot be registered twice.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Date       : YYYY-MM-DD (must be a real calendar date), e.g. 2024-09-30.
  Stock      : non-negative integer.
  File paths : use a .csv or .json extension for import/export.
"""

HELP_FUNCTIONS = f"""
Function descriptions
  Register        : create a regular user account with student ID, name, password and contact.
  Login           : sign in; administrators get the admin menu, others get the user menu.
  Borrow          : borrow a book by student ID and book ID. Limits: {MAX_BORROW_USER} books for
                    regular users, {MAX_BORROW_ADMIN} for administrators; at most
                    {DUPLICATE_BORROW_LIMIT} copies of the same title per user. Loan period {LOAN_PERIOD_DAYS} days.
  Return          : return a borrowed book; the next reservation in the queue is fulfilled automatically.
  Reserve         : join the queue for a book with no copies available (queue limit = total stock).
  My records      : list borrowed items (with due dates), reservations and past returns.
  Search books    : find books by title (partial), author, category, book ID or publisher.
  Book status     : details and circulation status of one book.
  User management : add, list, edit, change role and delete user accounts (admin).
  Book management : add, edit, delete and search books (admin; deletion needs no circulation records).
  Circulation     : view loans, overdue items and reservation queue; borrow/return on behalf of users.
  Statistics      : totals, low-stock books (< {LOW_STOCK_THRESHOLD} copies), circulation frequency, PNG charts.
  Data            : export users (CSV/JSON) and books (CSV/JSON), import users and books, back up and restore.
"""

HELP_SHORTCUTS = """
Shortcut keys
  Main menu  : 1 Login (L), 2 Register (G), 3 System info (I), 4 Help (H), 0 Exit
  Any menu   : type the number or the bracketed letter, 0 to go back, ? for shortcut help
  Any prompt : type !cancel to abort the current input form
  Confirms   : y / yes to confirm; anything else cancels destructive actions
"""


def _report(ok, message):
    print(("[SUCCESS] " if ok else "[FAILED] ") + message)


def _run(action, *args):
    """Run a menu action; keep the program alive on any error."""
    try:
        action(*args)
    except CancelInput:
        print("Operation cancelled.")
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:  # the program must not crash on unexpected errors
        log_error("menu_action", f"{getattr(action, '__name__', 'action')}: {exc}")
        print("[ERROR] An unexpected error occurred. The operation was not completed.")


# ---------------------------------------------------------------- main menu

def run_app():
    """Top-level menu loop."""
    while True:
        choice = choose("Main Menu", [
            ("login", "L", "User login"),
            ("register", "G", "User registration"),
            ("info", "I", "System information"),
            ("help", "H", "Help information"),
        ], back_label="Exit system")
        if choice == BACK:
            if confirm("Are you sure you want to exit the system?"):
                log_system_event("SYSTEM_EXIT", "Application closed by user")
                print("Goodbye!")
                return
            continue
        if choice == "login":
            _run(_login)
        elif choice == "register":
            _run(_register)
        elif choice == "info":
            _run(_system_info)
        elif choice == "help":
            help_menu()


def _login():
    sid = ask("Student ID", check=validator.validate_student_id)
    password = ask_secret("Password")
    ok, msg = auth_service.login(sid, password)
    _report(ok, msg)
    if not ok:
        return
    try:
        if auth_service.current_user.admin:
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")


def _ask_new_password():
    while True:
        pwd = ask_secret("Password (6-40 characters)")
        ok, err = validator.validate_password(pwd)
        if not ok:
            print(f"[INVALID] {err}")
            continue
        if ask_secret("Confirm password") != pwd:
            print("[INVALID] Passwords do not match. Please try again.")
            continue
        return pwd


def _register():
    print_header("New user registration")
    sid = ask("Student ID", check=validator.validate_student_id)
    name = ask("Name", check=validator.validate_name)
    password = _ask_new_password()
    tel = ask("Contact (phone or e-mail, optional)", check=validator.validate_tel, allow_empty=True) or None
    ok, msg = user_service.register_user(sid, name, password, tel)
    _report(ok, msg)


def _system_info():
    print_header("System information")
    print(f"Application     : {APP_NAME} v{APP_VERSION}")
    print(f"Database mode   : {db_mode_manager.get_mode()}")
    print(f"Database file   : {db_manager.db_path}")
    print(f"Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    summary = stats_service.get_summary()
    print(f"Books / copies  : {summary['total_books']} title(s), {summary['total_copies']} copies")
    print(f"Users           : {summary['total_users']}")
    print(f"Active loans    : {summary['active_loans']}   Reservations: {summary['reservations']}")
    print(f"Loan limits     : regular users {MAX_BORROW_USER}, administrators {MAX_BORROW_ADMIN}")
    print(f"Loan period     : {LOAN_PERIOD_DAYS} days")
    print(f"Operation log   : {FILE_PATHS['operation_log']}")
    print(f"System log      : {FILE_PATHS['system_log']}")
    print(f"Periodic backup : {'running' if backup_service.is_periodic_backup_running() else 'stopped'}")


def help_menu():
    while True:
        choice = choose("Help", [
            ("format", "F", "Input format instructions"),
            ("functions", "D", "Function descriptions"),
            ("shortcuts", "K", "Shortcut keys"),
        ])
        if choice == BACK:
            return
        if choice == "format":
            print(HELP_INPUT_FORMATS)
        elif choice == "functions":
            print(HELP_FUNCTIONS)
        elif choice == "shortcuts":
            print(HELP_SHORTCUTS)


# ---------------------------------------------------------------- regular user

def user_menu():
    """Regular user functions (also available to administrators)."""
    current = auth_service.current_user
    default_id = current.student_id if current else None
    title = f"User Menu - {current.name} ({current.student_id})" if current else "User Menu"
    options = [
        ("borrow", "B", "Borrow a book"),
        ("return", "R", "Return a book"),
        ("reserve", "V", "Reserve a book (queue)"),
        ("records", "M", "My circulation records"),
        ("search", "S", "Search books"),
        ("status", "T", "Book status query"),
    ]
    while True:
        choice = choose(title, options, back_label="Back / logout")
        if choice == BACK:
            return
        if choice == "borrow":
            _run(_borrow, default_id)
        elif choice == "return":
            _run(_return_book, default_id)
        elif choice == "reserve":
            _run(_reserve, default_id)
        elif choice == "records":
            _run(_records, default_id)
        elif choice == "search":
            _run(_search_books)
        elif choice == "status":
            _run(_book_status)


def _borrow(default_id=None):
    print_header("Borrow a book")
    sid = ask("Student ID", check=validator.validate_student_id, default=default_id)
    bid = ask("Book ID", check=validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    _report(ok, msg)


def _return_book(default_id=None):
    print_header("Return a book")
    sid = ask("Student ID", check=validator.validate_student_id, default=default_id)
    bid = ask("Book ID", check=validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    _report(ok, msg)


def _reserve(default_id=None):
    print_header("Reserve a book")
    sid = ask("Student ID", check=validator.validate_student_id, default=default_id)
    bid = ask("Book ID", check=validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(sid, bid)
    _report(ok, msg)


def _records(default_id=None):
    sid = ask("Student ID", check=validator.validate_student_id, default=default_id)
    records = borrow_service.get_user_records(sid)
    print_header(f"Circulation records of {sid}")

    print("\n[Currently borrowed]")
    if records["borrowed"]:
        print_table(
            ["Book ID", "Title", "Borrowed on", "Due date", "Status"],
            [[r["BookId"], r["title"], r["BorrowTime"], r["due_date"],
              "OVERDUE" if r["overdue"] else "On loan"] for r in records["borrowed"]],
        )
    else:
        print("  None.")

    print("\n[Reservation queue]")
    if records["reserved"]:
        print_table(
            ["Book ID", "Title", "Queue position"],
            [[r["BookId"], r["title"], r["BookingState"]] for r in records["reserved"]],
        )
    else:
        print("  None.")

    print("\n[History (returned)]")
    if records["history"]:
        print_table(
            ["Book ID", "Title", "Borrowed on", "Returned on"],
            [[r["BookId"], r["title"], r["BorrowTime"], r["ReturnTime"] or ""] for r in records["history"]],
        )
    else:
        print("  None.")


def _print_book_details(book):
    print(f"  Title      : {book.book_name}")
    print(f"  Book ID    : {book.book_id}")
    print(f"  Author     : {book.auth}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage}")
    print(f"  Available  : {book.num_can_borrow}")
    print(f"  Reserved   : {book.num_bookinged}")


def _book_status():
    bid = ask("Book ID", check=validator.validate_book_id)
    status = borrow_service.get_book_status(bid)
    if status is None:
        _report(False, f"Book ID '{bid}' was not found.")
        return
    print_header("Book status")
    _print_book_details(status["book"])
    print("\n[Current loans]")
    if status["loans"]:
        print_table(["Student ID", "Borrowed on", "Due date", "Overdue"],
                    [[l["StudentId"], l["BorrowTime"], l["due_date"], "Yes" if l["overdue"] else "No"]
                     for l in status["loans"]])
    else:
        print("  None.")
    print("\n[Reservation queue]")
    if status["reservations"]:
        print_table(["Position", "Student ID"],
                    [[r["BookingState"], r["StudentId"]] for r in status["reservations"]])
    else:
        print("  None.")


def _print_search_results(results):
    if not results:
        print("No matching books found.")
        return
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Stock", "Available"],
        [[b.book_id, b.book_name, b.auth, b.category or "", b.publisher or "",
          b.num_storage, b.num_can_borrow] for b in results],
    )


def _search_books():
    field = choose("Search books by", [
        ("title", "T", "Title (partial match)"),
        ("author", "A", "Author (exact match)"),
        ("category", "C", "Category"),
        ("book_id", "I", "Book ID (exact match)"),
        ("publisher", "P", "Publisher"),
    ])
    if field == BACK:
        return
    keyword = ask("Keyword")
    _print_search_results(book_service.search_books(field, keyword))


# ---------------------------------------------------------------- administrator

def admin_menu():
    """Administrator main menu (includes all regular user functions)."""
    admin = auth_service.current_user
    title = f"Administrator Menu - {admin.name} ({admin.student_id})"
    options = [
        ("users", "U", "User management"),
        ("books", "K", "Book management"),
        ("circulation", "C", "Circulation management"),
        ("stats", "S", "System statistics"),
        ("data", "D", "Data export / import / backup"),
        ("user_functions", "P", "Regular user functions"),
    ]
    while True:
        choice = choose(title, options, back_label="Back / logout")
        if choice == BACK:
            return
        if choice == "users":
            user_management_menu()
        elif choice == "books":
            book_management_menu()
        elif choice == "circulation":
            circulation_management_menu()
        elif choice == "stats":
            statistics_menu()
        elif choice == "data":
            data_management_menu()
        elif choice == "user_functions":
            user_menu()


def _require_admin():
    if not auth_service.is_admin():
        _report(False, "Administrator permission is required for this operation.")
        return False
    return True


def _operator_id():
    user = auth_service.current_user
    return user.student_id if user else ""


def user_management_menu():
    if not _require_admin():
        return
    options = [
        ("add", "A", "Add user"),
        ("list", "L", "List users"),
        ("edit", "E", "Edit user"),
        ("role", "R", "Change user role (privilege level)"),
        ("delete", "D", "Delete user"),
    ]
    while True:
        choice = choose("User Management", options)
        if choice == BACK:
            return
        if choice == "add":
            _run(_register)
        elif choice == "list":
            _run(_list_users)
        elif choice == "edit":
            _run(_edit_user)
        elif choice == "role":
            _run(_change_role)
        elif choice == "delete":
            _run(_delete_user)


def _list_users():
    users = user_service.get_all_users()
    if not users:
        print("No users found.")
        return
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, u.role_name, u.tel or "", u.create_time or ""] for u in users],
    )


def _edit_user():
    sid = ask("Student ID of the user to edit", check=validator.validate_student_id)
    target = user_service.get_user_by_id(sid)
    if target is None:
        _report(False, f"User '{sid}' not found.")
        return
    print(f"Current name: {target.name} | contact: {target.tel or '-'} | role: {target.role_name}")
    name = ask("New name (leave blank to keep)", check=validator.validate_name, allow_empty=True) or None
    tel = ask("New contact (leave blank to keep)", check=validator.validate_tel, allow_empty=True) or None
    password = ask_secret("New password (leave blank to keep)") or None
    if name is None and tel is None and password is None:
        print("No changes were entered.")
        return
    ok, msg = user_service.update_user(sid, name=name, tel=tel, password=password)
    _report(ok, msg)


def _change_role():
    sid = ask("Student ID of the user", check=validator.validate_student_id)
    target = user_service.get_user_by_id(sid)
    if target is None:
        _report(False, f"User '{sid}' not found.")
        return
    if target.admin:
        if not confirm(f"Remove administrator rights from '{sid}'?"):
            print("No change made.")
            return
        ok, msg = user_service.set_user_role(sid, False, _operator_id())
    else:
        if not confirm(f"Grant administrator rights to '{sid}'?"):
            print("No change made.")
            return
        ok, msg = user_service.set_user_role(sid, True, _operator_id())
    _report(ok, msg)


def _delete_user():
    sid = ask("Student ID of the user to delete", check=validator.validate_student_id)
    if not confirm(f"Permanently delete user '{sid}'? This cannot be undone."):
        print("Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid, _operator_id())
    _report(ok, msg)


def book_management_menu():
    if not _require_admin():
        return
    options = [
        ("add", "A", "Add book"),
        ("edit", "E", "Edit book"),
        ("delete", "D", "Delete book"),
        ("search", "S", "Search books"),
        ("list", "L", "List all books"),
        ("status", "T", "Book status query"),
    ]
    while True:
        choice = choose("Book Management", options)
        if choice == BACK:
            return
        if choice == "add":
            _run(_add_book)
        elif choice == "edit":
            _run(_edit_book)
        elif choice == "delete":
            _run(_delete_book)
        elif choice == "search":
            _run(_search_books)
        elif choice == "list":
            _run(lambda: _print_search_results(book_service.get_all_books()))
        elif choice == "status":
            _run(_book_status)


def _add_book():
    print_header("Add a book")
    title = ask("Book title", check=validator.validate_book_name)
    bid = ask("Book ID (ISBN recommended)", check=validator.validate_book_id)
    author = ask("Author", check=validator.validate_author)
    category = ask("Category (optional)", check=validator.validate_category, allow_empty=True) or None
    publisher = ask("Publisher (optional)", check=validator.validate_publisher, allow_empty=True) or None
    publish_time = ask("Publication date YYYY-MM-DD (optional)", check=validator.validate_date, allow_empty=True) or None
    stock = ask("Stock quantity", check=validator.validate_stock)
    ok, msg = book_service.add_book(
        book_name=title, book_id=bid, auth=author, category=category,
        publisher=publisher, publish_time=publish_time, num_storage=stock,
    )
    _report(ok, msg)


def _edit_book():
    bid = ask("Book ID to edit", check=validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        _report(False, f"Book ID '{bid}' not found.")
        return
    print_header("Current book information")
    _print_book_details(book)
    print("\nEnter new values, or leave blank to keep the current value.")
    updates = {}
    title = ask("New title", check=validator.validate_book_name, allow_empty=True)
    if title:
        updates["book_name"] = title
    author = ask("New author", check=validator.validate_author, allow_empty=True)
    if author:
        updates["auth"] = author
    category = ask("New category", check=validator.validate_category, allow_empty=True)
    if category:
        updates["category"] = category
    publisher = ask("New publisher", check=validator.validate_publisher, allow_empty=True)
    if publisher:
        updates["publisher"] = publisher
    publish_time = ask("New publication date YYYY-MM-DD", check=validator.validate_date, allow_empty=True)
    if publish_time:
        updates["publish_time"] = publish_time
    stock = ask("New stock quantity", check=validator.validate_stock, allow_empty=True)
    if stock:
        updates["num_storage"] = stock
    if not updates:
        print("No changes were entered.")
        return
    ok, msg = book_service.update_book(bid, **updates)
    _report(ok, msg)


def _delete_book():
    bid = ask("Book ID to delete", check=validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        _report(False, f"Book ID '{bid}' not found.")
        return
    print(f"About to delete: '{book.book_name}' (ID: {book.book_id})")
    if not confirm("Confirm deletion of this book?"):
        print("Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    _report(ok, msg)


def circulation_management_menu():
    if not _require_admin():
        return
    options = [
        ("loans", "L", "Active loans"),
        ("overdue", "O", "Overdue loans"),
        ("reservations", "R", "Reservation queue"),
        ("borrow", "B", "Borrow on behalf of a user"),
        ("return", "T", "Return on behalf of a user"),
    ]
    while True:
        choice = choose("Circulation Management", options)
        if choice == BACK:
            return
        if choice == "loans":
            _run(_print_loans, borrow_service.list_active_loans(), "Active loans")
        elif choice == "overdue":
            _run(_print_loans, borrow_service.list_overdue_loans(), "Overdue loans")
        elif choice == "reservations":
            _run(_print_reservations_queue)
        elif choice == "borrow":
            _run(_borrow)
        elif choice == "return":
            _run(_return_book)


def _print_loans(loans, heading):
    print_header(heading)
    if not loans:
        print("None.")
        return
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed on", "Due date", "Overdue"],
        [[l["StudentId"], l["student_name"], l["BookId"], l["title"], l["BorrowTime"],
          l["due_date"], "Yes" if l["overdue"] else "No"] for l in loans],
    )


def _print_reservations_queue():
    print_header("Reservation queue")
    queue = borrow_service.list_reservations()
    if not queue:
        print("No reservations.")
        return
    print_table(
        ["Book ID", "Title", "Position", "Student ID", "Student name"],
        [[r["BookId"], r["title"], r["BookingState"], r["StudentId"], r["student_name"]] for r in queue],
    )


def statistics_menu():
    if not _require_admin():
        return
    options = [
        ("summary", "S", "Overall summary"),
        ("low", "L", f"Low-stock books (< {LOW_STOCK_THRESHOLD} copies)"),
        ("frequency", "F", "Circulation frequency"),
        ("charts", "C", "Generate PNG charts"),
    ]
    while True:
        choice = choose("System Statistics", options)
        if choice == BACK:
            return
        if choice == "summary":
            _run(_show_summary)
        elif choice == "low":
            _run(_show_low_stock)
        elif choice == "frequency":
            _run(_show_frequency)
        elif choice == "charts":
            _run(_generate_charts)


def _show_summary():
    summary = stats_service.get_summary()
    print_header("Overall summary")
    print(f"  Total book titles : {summary['total_books']}")
    print(f"  Total copies      : {summary['total_copies']}")
    print(f"  Available copies  : {summary['available_copies']}")
    print(f"  Total users       : {summary['total_users']}")
    print(f"  Current loans     : {summary['active_loans']}")
    print(f"  Reservations      : {summary['reservations']}")


def _show_low_stock():
    print_header(f"Books with stock below {LOW_STOCK_THRESHOLD}")
    items = stats_service.get_low_stock_books()
    if not items:
        print("No books are low on stock.")
        return
    print_table(["Title", "Book ID", "Current stock"],
                [[i["title"], i["book_id"], i["stock"]] for i in items])


def _show_frequency():
    print_header("Circulation frequency (most borrowed first)")
    items = stats_service.get_circulation_frequency()
    if not items:
        print("No books in the library.")
        return
    print_table(["Title", "Book ID", "Circulations"],
                [[i["title"], i["book_id"], i["frequency"]] for i in items])


def _generate_charts():
    paths = stats_service.generate_charts()
    if not paths:
        _report(False, "No chart could be generated (no data or a file error occurred).")
        return
    _report(True, f"{len(paths)} chart(s) saved as PNG:")
    for path in paths:
        print(f"  - {path}")


def data_management_menu():
    if not _require_admin():
        return
    options = [
        ("export_users", "U", "Export users (CSV or JSON)"),
        ("export_books", "K", "Export books (JSON or CSV)"),
        ("import_users", "I", "Import users (JSON or CSV)"),
        ("import_books", "M", "Import books (JSON or CSV)"),
        ("backup", "B", "Back up database now"),
        ("restore", "R", "Restore database from backup"),
        ("backup_status", "S", "Backup schedule status"),
    ]
    while True:
        choice = choose("Data Management", options)
        if choice == BACK:
            return
        if choice == "export_users":
            _run(_export, "users")
        elif choice == "export_books":
            _run(_export, "books")
        elif choice == "import_users":
            _run(_import, "users")
        elif choice == "import_books":
            _run(_import, "books")
        elif choice == "backup":
            _run(_backup_now)
        elif choice == "restore":
            _run(_restore_backup)
        elif choice == "backup_status":
            _run(_backup_status)


def _export(kind):
    default_name = os.path.join(EXPORT_DIR, f"{kind}.csv" if kind == "users" else f"{kind}.json")
    path = ask("Export file path (.csv or .json)", default=default_name)
    if kind == "users":
        ok, msg = data_io_service.export_users(path)
    else:
        ok, msg = data_io_service.export_books(path)
    _report(ok, msg)


def _import(kind):
    path = ask("Import file path (.csv or .json)")
    if kind == "users":
        ok, msg = data_io_service.import_users(path)
    else:
        ok, msg = data_io_service.import_books(path)
    _report(ok, msg)


def _backup_now():
    path = backup_service.backup_database()
    if path:
        _report(True, f"Backup created: {path}")
    else:
        _report(False, "Backup failed. See logs/system.log for details.")


def _restore_backup():
    backups = backup_service.list_backups()
    if not backups:
        _report(False, "No backup files found in data/backup.")
        return
    print_header("Available backups (newest first)")
    for index, path in enumerate(backups, 1):
        print(f"  {index}. {os.path.basename(path)}")
    raw = ask("Backup number to restore (0 to cancel)")
    if not raw.isdigit() or int(raw) == 0:
        print("Restore cancelled.")
        return
    if int(raw) > len(backups):
        _report(False, "Invalid backup number.")
        return
    if not confirm("The current database will be replaced (a safety backup is made first). Continue?"):
        print("Restore cancelled.")
        return
    ok = backup_service.restore_database(backups[int(raw) - 1])
    _report(ok, "Database restored successfully." if ok else "Restore failed. The backup file may be invalid.")


def _backup_status():
    running = backup_service.is_periodic_backup_running()
    print(f"Periodic automatic backup: {'running (daily)' if running else 'not running'}")
    print(f"Backup directory: {FILE_PATHS['backup_dir']}")
