"""Multi-level command-line menus (main -> role menus -> sub-menus)."""
import os

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT_ADMIN, MAX_BORROW_LIMIT_USER
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error
from utils.validators import validator
from cli.io_helpers import (
    ask,
    ask_password,
    confirm,
    pause,
    print_result,
    print_table,
    print_title,
    read_input,
)


def run_safely(action):
    """Run a menu action; never let an unexpected error crash the program."""
    try:
        action()
    except DatabaseError:
        print("  ! A database error occurred. Please try again later.")
    except KeyboardInterrupt:
        print("\n  Operation cancelled.")
    except SystemExit:
        raise
    except Exception as exc:  # keep the system running
        log_error("menu_action", f"{type(exc).__name__}: {exc}")
        print("  ! An unexpected error occurred. The operation was cancelled and the system is still running.")


class Menu:
    """A simple numbered/shortcut menu. items: list of (key, shortcut, label, action)."""

    def __init__(self, title, items, exit_label="Back to previous menu"):
        self.title = title
        self.items = items
        self.exit_label = exit_label

    def _match(self, choice):
        for key, shortcut, _, action in self.items:
            if choice == key.lower() or choice == shortcut.lower():
                return action
        return None

    def run(self):
        while True:
            print_title(self.title)
            for key, shortcut, label, _ in self.items:
                print(f"  [{key}] {label}  (shortcut: {shortcut})")
            print(f"  [0] {self.exit_label}")
            choice = read_input("\nSelect an option: ").strip().lower()
            if choice in ("0", "back", "exit"):
                return
            if not choice:
                continue
            action = self._match(choice)
            if action is None:
                print("  ! Invalid option. Enter a number, a shortcut key, or 0.")
                continue
            run_safely(action)


# ----- presentation helpers -----------------------------------------------
def _print_books(books):
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"]
    rows = [
        [b.book_id, b.book_name, b.auth, b.category, b.publisher, b.publish_time,
         b.num_storage, b.num_can_borrow, b.num_bookinged]
        for b in books
    ]
    print_table(headers, rows)


def _print_book_detail(book):
    print(f"  Book ID       : {book.book_id}")
    print(f"  Title         : {book.book_name}")
    print(f"  Author        : {book.auth}")
    print(f"  Category      : {book.category or '-'}")
    print(f"  Publisher     : {book.publisher or '-'}")
    print(f"  Publish date  : {book.publish_time or '-'}")
    print(f"  Stock         : {book.num_storage}")
    print(f"  Available     : {book.num_can_borrow}")
    print(f"  Reservations  : {book.num_bookinged}")


def _print_users(users):
    headers = ["Student ID", "Name", "Role", "Contact", "Created"]
    rows = [
        [u.student_id, u.name, "Administrator" if u.is_administrator else "Regular user",
         u.tel or "-", u.create_time or "-"]
        for u in users
    ]
    print_table(headers, rows)


def _print_entries(entries):
    headers = ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"]
    rows = []
    for e in entries:
        if e["borrowed"]:
            status = "OVERDUE" if e["overdue"] else "On loan"
        elif e["queue_position"]:
            status = f"Reserved (queue #{e['queue_position']})"
        else:
            status = "Returned"
        rows.append([e["student_id"], e["name"], e["book_id"], e["book_name"],
                     e["borrow_time"], e["due_date"] or "-", status])
    print_table(headers, rows)


def _ask_new_password(prompt="Password (6-20 characters)"):
    pwd = ask_password(prompt, validator.validate_password)
    if pwd is None:
        return None
    confirm_pwd = ask_password("Confirm password")
    if confirm_pwd is None:
        return None
    if pwd != confirm_pwd:
        print("  ! Passwords do not match.")
        return None
    return pwd


def _ask_path(prompt):
    raw = ask(prompt)
    if raw is None:
        return None
    return raw.strip().strip("\"'")


def _show_current_loans(student_id):
    history = borrow_service.get_circulation_history(student_id)
    print("\n  Currently borrowed:")
    _print_entries(history["current"])


# ----- main menu -----------------------------------------------------------
def _login():
    print_title("USER LOGIN")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    pwd = ask_password("Password")
    if pwd is None:
        return
    ok, msg = auth_service.login(sid, pwd)
    print(f"\n  [{'OK' if ok else 'ERROR'}] {msg}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def _register():
    print_title("NEW USER REGISTRATION")
    print("  Required: student ID, name, password. Contact details are optional.")
    sid = ask("Student ID (4-20 letters/digits)", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is not None:
        print("  ! This student ID is already registered. Please choose another one.")
        return
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return
    pwd = _ask_new_password()
    if pwd is None:
        return
    tel = ask("Contact: phone or email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return
    print_result(user_service.register_user(sid, name, pwd, tel or None))


def _system_info():
    print_title("SYSTEM INFORMATION")
    print(f"  Application   : {APP_NAME}")
    print(f"  Database mode : {db_mode_manager.current_mode or db_mode_manager.select_database_mode()}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    try:
        structure = db_manager.get_table_structure()
        for table, columns in structure.items():
            names = ", ".join(c["name"] for c in columns)
            print(f"  Table '{table}': {len(columns)} columns -> {names}")
    except DatabaseError:
        print("  ! Table structure could not be read.")
    overview = stats_service.get_overview()
    print(f"  Books: {overview['total_books']}  Users: {overview['total_users']}  "
          f"Active loans: {overview['active_loans']}  Reservations: {overview['active_reservations']}")
    pause()


def _help_inputs():
    print_title("HELP: INPUT FORMATS")
    print("  Student ID : 4-20 letters or digits, no spaces or special characters")
    print("  Name       : 1-20 characters (letters, Chinese characters, spaces)")
    print("  Password   : 6-20 characters (typed input is hidden)")
    print("  Contact    : optional; phone number or email address (max 30 characters)")
    print("  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended)")
    print("  Title      : 1-30 characters | Author: 1-20 | Category: 1-10 | Publisher: 1-30")
    print("  Date       : YYYY-MM-DD, must be a real calendar date (e.g. 2023-02-28)")
    print("  Quantity   : non-negative whole number")
    print("  Type /cancel at any prompt to abort the current operation.")
    pause()


def _help_functions():
    print_title("HELP: FUNCTION DESCRIPTIONS")
    print("  Regular users: borrow (max 5 books, 30-day loan), return, reserve an out-of-stock")
    print("                 book into the queue, and query books or your circulation history.")
    print("  Administrators: manage users (add, edit, change role, delete), manage books")
    print("                 (add, edit, delete with confirmation, search, import/export),")
    print("                 view circulation (loans, overdue, reservation queues), system")
    print("                 statistics and charts (PNG in data/charts), and data import/export,")
    print("                 backup and restore (data/backup). Admins may borrow up to 10 books.")
    print("  Books with fewer than 3 copies in stock are flagged as low stock.")
    pause()


def _help_shortcuts():
    print_title("HELP: SHORTCUT KEYS")
    print("  Every menu option can be selected by its number or its shortcut letter.")
    print("  Main menu  : l=login  n=register  i=system info  h=help  0=exit system")
    print("  User menu  : b=borrow  r=return  v=reserve  q=query")
    print("  Query menu : t=title  a=author  c=category  i=book ID  p=publisher  m=multi  s=status  h=history")
    print("  Admin menu : u=users  b=books  c=circulation  s=statistics  d=data  f=user functions")
    print("  Enter 0 at any menu to go back. Enter /cancel at any prompt to abort.")
    pause()


def _run_help_menu():
    Menu("HELP INFORMATION", [
        ("1", "i", "Input format instructions", _help_inputs),
        ("2", "f", "Function descriptions", _help_functions),
        ("3", "s", "Shortcut key prompts", _help_shortcuts),
    ]).run()


def run_main_menu():
    Menu(
        f"{APP_NAME.upper()} - MAIN MENU",
        [
            ("1", "l", "User login", _login),
            ("2", "n", "Register a new account", _register),
            ("3", "i", "System information", _system_info),
            ("4", "h", "Help information", _run_help_menu),
        ],
        exit_label="Exit system",
    ).run()


# ----- regular user menus --------------------------------------------------
def _borrow():
    print_title("BORROW A BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    print_result(borrow_service.borrow_book(auth_service.current_user.student_id, bid))


def _return():
    print_title("RETURN A BOOK")
    sid = auth_service.current_user.student_id
    _show_current_loans(sid)
    bid = ask("Book ID to return", validator.validate_book_id)
    if bid is None:
        return
    print_result(borrow_service.return_book(sid, bid))


def _reserve():
    print_title("RESERVE A BOOK (QUEUE)")
    print("  Reservations are accepted only for books that are currently out of stock.")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    print_result(borrow_service.reserve_book(auth_service.current_user.student_id, bid))


def _search_by(kwarg, prompt, validate_fn):
    value = ask(prompt, validate_fn)
    if value is None:
        return
    books = book_service.search_books(**{kwarg: value})
    print(f"\n  {len(books)} book(s) found.")
    _print_books(books)


def _multi_search():
    print_title("MULTI-CONDITION SEARCH")
    print("  Leave a field empty to skip it. All entered conditions must match.")
    fields = [
        ("title", "Title keyword", validator.validate_book_title),
        ("author", "Author (exact)", validator.validate_author),
        ("category", "Category (exact)", validator.validate_category),
        ("publisher", "Publisher (exact)", validator.validate_publisher),
        ("book_id", "Book ID", validator.validate_book_id),
    ]
    conditions = {}
    for key, label, validate_fn in fields:
        value = ask(label, validate_fn, optional=True)
        if value is None:
            return
        if value:
            conditions[key] = value
    if not conditions:
        print("  ! Enter at least one search condition.")
        return
    books = book_service.search_books(**conditions)
    print(f"\n  {len(books)} book(s) found.")
    _print_books(books)


def _book_status():
    print_title("BOOK STATUS")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    status = book_service.get_book_status(bid)
    if status is None:
        print("  ! Book not found.")
        return
    _print_book_detail(status["book"])
    print("\n  Current loans:")
    _print_entries(status["loans"])
    print("\n  Reservation queue:")
    _print_entries(status["reservations"])


def _my_history():
    print_title("MY CIRCULATION HISTORY")
    history = borrow_service.get_circulation_history(auth_service.current_user.student_id)
    print("\n  [Currently borrowed]")
    _print_entries(history["current"])
    print("\n  [Reservations]")
    _print_entries(history["reservations"])
    print("\n  [Past records (returned)]")
    _print_entries(history["past"])


def run_query_menu():
    Menu("QUERY BOOKS & CIRCULATION", [
        ("1", "t", "Search books by title (fuzzy)", lambda: _search_by("title", "Title keyword", validator.validate_book_title)),
        ("2", "a", "Search books by author (exact)", lambda: _search_by("author", "Author", validator.validate_author)),
        ("3", "c", "Search books by category", lambda: _search_by("category", "Category", validator.validate_category)),
        ("4", "i", "Search book by book ID", lambda: _search_by("book_id", "Book ID", validator.validate_book_id)),
        ("5", "p", "Search books by publisher", lambda: _search_by("publisher", "Publisher", validator.validate_publisher)),
        ("6", "m", "Multi-condition search", _multi_search),
        ("7", "s", "Book status (details & circulation)", _book_status),
        ("8", "h", "My circulation history", _my_history),
    ]).run()


def run_user_menu():
    user = auth_service.current_user
    Menu(f"REGULAR USER MENU - {user.name} ({user.student_id})", [
        ("1", "b", "Borrow a book", _borrow),
        ("2", "r", "Return a book", _return),
        ("3", "v", "Reserve a book (join queue)", _reserve),
        ("4", "q", "Query books & circulation history", run_query_menu),
    ]).run()


# ----- administrator menus -------------------------------------------------
def _um_list():
    print_title("ALL USERS")
    users = user_service.get_all_users()
    _print_users(users)
    print(f"\n  Total users: {len(users)}")


def _um_add():
    print_title("ADD USER (ADMINISTRATOR)")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is not None:
        print("  ! This student ID is already registered.")
        return
    name = ask("Name", validator.validate_name)
    if name is None:
        return
    pwd = _ask_new_password()
    if pwd is None:
        return
    tel = ask("Contact (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return
    is_admin = confirm("Grant administrator privileges?")
    print_result(user_service.create_user(sid, name, pwd, tel or None, is_admin=1 if is_admin else 0))


def _select_user(prompt="Student ID"):
    sid = ask(prompt, validator.validate_student_id)
    if sid is None:
        return None, None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return None, None
    return sid, user


def _um_view():
    print_title("USER DETAILS")
    sid, user = _select_user()
    if user is None:
        return
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_administrator else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")
    _show_current_loans(user.student_id)


def _um_update():
    print_title("UPDATE USER")
    sid, user = _select_user()
    if user is None:
        return
    print("  Leave a field empty to keep its current value.")
    name = ask("New name", validator.validate_name, optional=True)
    if name is None:
        return
    tel = ask("New contact", validator.validate_tel, optional=True)
    if tel is None:
        return
    new_pwd = None
    if confirm("Change the password?"):
        new_pwd = _ask_new_password()
        if new_pwd is None:
            return
    if not name and not tel and not new_pwd:
        print("  No changes were entered.")
        return
    print_result(user_service.update_user(
        sid,
        name=name or None,
        password=new_pwd,
        tel=tel or None,
    ))


def _um_role():
    print_title("CHANGE USER ROLE")
    sid, user = _select_user()
    if user is None:
        return
    if sid == auth_service.current_user.student_id:
        print("  ! You cannot change your own role.")
        return
    target_admin = not user.is_administrator
    label = "administrator" if target_admin else "regular user"
    if not confirm(f"Change the role of {sid} to {label}?"):
        print("  Cancelled.")
        return
    print_result(user_service.set_user_role(sid, target_admin))


def _um_delete():
    print_title("DELETE USER")
    sid, user = _select_user()
    if user is None:
        return
    if sid == auth_service.current_user.student_id:
        print("  ! You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Delete user {sid} ({user.name})? This cannot be undone."):
        print("  Cancelled.")
        return
    print_result(user_service.delete_user(sid))


def run_user_management_menu():
    Menu("USER MANAGEMENT", [
        ("1", "l", "List all users", _um_list),
        ("2", "a", "Add a user", _um_add),
        ("3", "v", "View user details", _um_view),
        ("4", "e", "Update user information", _um_update),
        ("5", "r", "Change user role (permission)", _um_role),
        ("6", "d", "Delete a user", _um_delete),
    ]).run()


def _bm_list():
    print_title("ALL BOOKS")
    books = book_service.get_all_books()
    _print_books(books)
    print(f"\n  Total titles: {len(books)}")


def _bm_add():
    print_title("ADD BOOK")
    print("  All 7 fields are needed. Type /cancel at any prompt to abort.")
    title = ask("Book title (1-30 characters)", validator.validate_book_title)
    if title is None:
        return
    bid = ask("Book ID (letters, digits, hyphens)", validator.validate_book_id)
    if bid is None:
        return
    if book_service.get_book_by_id(bid) is not None:
        print(f"  ! Book ID '{bid}' already exists. Use 'Update' to change its details.")
        return
    author = ask("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return
    category = ask("Category (optional, max 10 characters)", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask("Publisher (optional, max 30 characters)", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
    if publish_time is None:
        return
    stock = ask("Stock quantity", validator.validate_non_negative_int)
    if stock is None:
        return
    print_result(book_service.add_book(
        title, bid, author,
        category or None, publisher or None, publish_time or None, stock,
    ))


def _bm_update():
    print_title("UPDATE BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    _print_book_detail(book)
    print("\n  Leave a field empty to keep its current value.")
    changes = {}
    checks = [
        ("book_name", "New title", validator.validate_book_title),
        ("auth", "New author", validator.validate_author),
        ("category", "New category", validator.validate_category),
        ("publisher", "New publisher", validator.validate_publisher),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_date),
        ("num_storage", "New stock quantity", validator.validate_non_negative_int),
    ]
    for key, label, validate_fn in checks:
        value = ask(label, validate_fn, optional=True)
        if value is None:
            return
        if value:
            changes[key] = value
    if not changes:
        print("  No changes were entered.")
        return
    result = book_service.update_book(bid, **changes)
    print_result(result)
    if result[0]:
        updated = book_service.get_book_by_id(bid)
        if updated is not None:
            print("\n  Current record:")
            _print_book_detail(updated)


def _bm_delete():
    print_title("DELETE BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    _print_book_detail(book)
    if not confirm(f"Permanently delete '{book.book_name}' (ID {bid})?"):
        print("  Cancelled.")
        return
    print_result(book_service.delete_book(bid))


def _bm_status():
    _book_status()


def _bm_import():
    print_title("IMPORT BOOKS (JSON / CSV)")
    path = _ask_path("Path to the file")
    if path is None:
        return
    print_result(data_io_service.import_books(path))


def _bm_export():
    print_title("EXPORT BOOKS (JSON)")
    path = data_io_service.export_books_json()
    if path:
        print_result((True, f"Books exported to {path}"))
    else:
        print_result((False, "Export failed. Check the file permissions and the log."))


def run_book_management_menu():
    Menu("BOOK MANAGEMENT", [
        ("1", "l", "List all books", _bm_list),
        ("2", "a", "Add a book", _bm_add),
        ("3", "e", "Update book information", _bm_update),
        ("4", "d", "Delete a book", _bm_delete),
        ("5", "s", "Search books", run_query_menu),
        ("6", "t", "Book status (details & circulation)", _bm_status),
        ("7", "i", "Import books (JSON/CSV)", _bm_import),
        ("8", "o", "Export books (JSON)", _bm_export),
    ]).run()


def _cm_active():
    print_title("ACTIVE LOANS")
    entries = borrow_service.get_active_loans()
    _print_entries(entries)
    print(f"\n  Active loans: {len(entries)}")


def _cm_overdue():
    print_title(f"OVERDUE LOANS (period {LOAN_PERIOD_DAYS} days)")
    _print_entries(borrow_service.get_active_loans(overdue_only=True))


def _cm_queue():
    print_title("RESERVATION QUEUE")
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _print_entries(borrow_service.get_reservation_queue(bid))


def _cm_return():
    print_title("PROCESS A RETURN FOR A USER")
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    print_result(borrow_service.return_book(sid, bid))


def run_circulation_menu():
    Menu("CIRCULATION MANAGEMENT", [
        ("1", "l", "Active loans", _cm_active),
        ("2", "o", "Overdue loans", _cm_overdue),
        ("3", "q", "Reservation queue for a book", _cm_queue),
        ("4", "r", "Process a return for a user", _cm_return),
    ]).run()


def _sm_overview():
    print_title("SYSTEM OVERVIEW")
    overview = stats_service.get_overview()
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Current reservations : {overview['active_reservations']}")


def _sm_low_stock():
    print_title(f"LOW STOCK BOOKS (stock below {LOW_STOCK_THRESHOLD})")
    rows = stats_service.get_low_stock_books()
    print_table(
        ["Book ID", "Title", "Current stock"],
        [[r["BookId"], r["BookName"], r["NumStorage"]] for r in rows],
    )


def _sm_frequency():
    print_title("CIRCULATION FREQUENCY (most circulated first)")
    rows = stats_service.get_circulation_frequency()
    print_table(
        ["Book ID", "Title", "Circulations"],
        [[r["BookId"], r["BookName"], r["circulations"]] for r in rows],
    )


def _sm_charts():
    print_title("GENERATE STATISTICAL CHARTS")
    paths = chart_generator.generate_database_charts()
    if not paths:
        print("  ! No charts were generated.")
        return
    for path in paths:
        print(f"  Saved: {path}")


def run_statistics_menu():
    Menu("SYSTEM STATISTICS", [
        ("1", "o", "Overview (books, users, loans, reservations)", _sm_overview),
        ("2", "l", "Low stock books", _sm_low_stock),
        ("3", "f", "Circulation frequency", _sm_frequency),
        ("4", "c", "Generate charts (PNG in data/charts)", _sm_charts),
    ]).run()


def _dm_export_users():
    print_title("EXPORT USERS (CSV)")
    path = data_io_service.export_users_csv()
    print_result((True, f"Users exported to {path}") if path else (False, "Export failed."))


def _dm_export_books():
    _bm_export()


def _dm_import_users():
    print_title("IMPORT USERS (JSON / CSV)")
    path = _ask_path("Path to the file")
    if path is None:
        return
    print_result(data_io_service.import_users(path))


def _dm_import_books():
    _bm_import()


def _dm_backup():
    print_title("BACKUP DATABASE")
    path = backup_manager.backup_database()
    if path:
        print_result((True, f"Backup created: {path}"))
    else:
        print_result((False, "Backup failed. Check the log for details."))


def _dm_restore():
    print_title("RESTORE DATABASE")
    backups = backup_manager.list_backups()
    if not backups:
        print("  ! No backup files found in data/backup.")
        return
    for index, path in enumerate(backups, 1):
        print(f"  [{index}] {os.path.basename(path)}")
    choice = ask(
        "Select backup number",
        lambda v: (v.isdigit() and 1 <= int(v) <= len(backups), "Enter a valid backup number."),
    )
    if choice is None:
        return
    if not confirm("Restoring replaces the current data (a safety backup is made first). Continue?"):
        print("  Cancelled.")
        return
    selected = backups[int(choice) - 1]
    if backup_manager.restore_database(selected):
        print_result((True, f"Database restored from {os.path.basename(selected)}."))
    else:
        print_result((False, "Restore failed. The current data was not changed."))


def _dm_list_backups():
    print_title("BACKUP FILES")
    backups = backup_manager.list_backups()
    print_table(["File", "Path"], [[os.path.basename(p), p] for p in backups])


def run_data_menu():
    Menu("DATA IMPORT/EXPORT & BACKUP", [
        ("1", "u", "Export users (CSV)", _dm_export_users),
        ("2", "b", "Export books (JSON)", _dm_export_books),
        ("3", "i", "Import users (JSON/CSV)", _dm_import_users),
        ("4", "m", "Import books (JSON/CSV)", _dm_import_books),
        ("5", "k", "Backup database now", _dm_backup),
        ("6", "r", "Restore database from backup", _dm_restore),
        ("7", "l", "List backup files", _dm_list_backups),
    ]).run()


def run_admin_menu():
    admin = auth_service.current_user
    Menu(f"ADMINISTRATOR MENU - {admin.name} ({admin.student_id})", [
        ("1", "u", "User management", run_user_management_menu),
        ("2", "b", "Book management", run_book_management_menu),
        ("3", "c", "Circulation management", run_circulation_menu),
        ("4", "s", "System statistics & charts", run_statistics_menu),
        ("5", "d", "Data import/export & backup", run_data_menu),
        ("6", "f", "Regular user functions", run_user_menu),
    ]).run()


class MainMenu:
    def run(self):
        run_main_menu()
