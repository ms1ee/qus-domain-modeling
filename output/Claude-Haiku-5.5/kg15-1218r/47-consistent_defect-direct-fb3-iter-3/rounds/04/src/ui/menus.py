"""Menu trees: main menu, regular user menu, administrator menu and sub-menus."""
from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, BACKUP_INTERVAL_HOURS, FILE_PATHS, LOAN_DAYS, \
    MAX_BORROW_ADMIN, MAX_BORROW_REGULAR, MAX_SAME_BOOK_BORROW, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import ExitRequested, console
from ui.menu import Menu
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.validators import parse_non_negative_int, validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                "Stock", "Available", "Reserved"]
BOOK_FIELDS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
               ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
               ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]

HELP_TEXT = """
HELP - Library Management System
Input formats:
  Student ID : 1-30 letters or digits, no spaces or symbols.
  Password   : 6-40 characters (stored as an MD5 hash).
  Name       : 1-20 characters (letters, Chinese characters, spaces, . ' -).
  Contact    : optional phone number or e-mail address (max 30 characters).
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Dates      : YYYY-MM-DD, must be a real calendar date.
  Quantities : non-negative whole numbers.
Functions:
  Regular users : borrow (max {regular} books, max {same} copies of one title), return,
                  reserve (queue when out of stock), my records, search, book status.
  Administrators: user management, book management, circulation management,
                  statistics & charts, data import/export, backup & recovery,
                  plus all regular user functions (up to {admin} books).
  Loans last {loan} days.
Shortcut keys:
  Type the number or the letter in brackets. b = back, q = quit, ? = help,
  /back = cancel the current entry.
""".format(regular=MAX_BORROW_REGULAR, same=MAX_SAME_BOOK_BORROW, admin=MAX_BORROW_ADMIN,
           loan=LOAN_DAYS)


def _show(ok, message):
    console.show_result(ok, message)


def _back():
    return "back"


def _exit_system():
    raise ExitRequested()


def _current_id():
    return auth_service.current_user["StudentId"]


# ---------------------------------------------------------------- main menu
def run_main_menu():
    Menu("MAIN MENU - Library Management System", [
        ("l", "User login", _login),
        ("r", "User registration", _public_register),
        ("i", "System information", _system_info),
        ("h", "Help information", _show_help),
        ("x", "Exit system", _exit_system),
    ], allow_back=False).run()


def _show_help():
    print(HELP_TEXT)
    console.pause()


def _system_info():
    print("\n--- System information ---")
    print(f"  Version        : {APP_VERSION}")
    print(f"  Database mode  : {db_mode_manager.mode or 'unknown'}")
    print(f"  Database file  : {db_manager.db_path}")
    print(f"  Operation log  : {FILE_PATHS['operation_log']}")
    print(f"  System log     : {FILE_PATHS['system_log']}")
    print(f"  Charts folder  : {FILE_PATHS['chart_dir']}")
    print(f"  Backup folder  : {FILE_PATHS['backup_dir']}")
    print("  Table structure:")
    for table, columns in db_manager.get_table_structure().items():
        names = ", ".join(name for name, *_ in columns) or "(missing)"
        print(f"    {table}: {names}")
    console.pause()


def _login():
    sid = console.ask("Student ID", validator.validate_student_id)
    password = console.read_password("Password")
    ok, message = auth_service.login(sid, password)
    _show(ok, message)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("You have been logged out.")
    return None


def _ask_new_password():
    while True:
        password = console.read_password("Password (6-40 characters)")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  ! {message}")
            continue
        again = console.read_password("Confirm password")
        if again != password:
            print("  ! Passwords do not match, please try again.")
            continue
        return password


def _prompt_new_user():
    sid = console.ask("Student ID (letters/digits, 1-30)", validator.validate_student_id)
    name = console.ask("Name (1-20 characters)", validator.validate_name)
    password = _ask_new_password()
    tel = console.ask("Contact (phone/e-mail, optional)", validator.validate_tel, allow_empty=True)
    return sid, name, password, tel or None


def _public_register():
    sid, name, password, tel = _prompt_new_user()
    ok, message = user_service.register_user(sid, name, password, tel)
    _show(ok, message)
    return None


# ---------------------------------------------------------------- user menu
def user_menu(is_sub=False):
    label = "Back to previous menu" if is_sub else "Logout"
    name = auth_service.current_user["Name"]
    Menu(f"USER MENU - {name} ({_current_id()})", [
        ("w", "Borrow a book", _user_borrow),
        ("r", "Return a book", _user_return),
        ("v", "Reserve a book (queue)", _user_reserve),
        ("c", "Cancel my reservation", _user_cancel_reservation),
        ("m", "My circulation records", _user_records),
        ("s", "Search books", _search_books),
        ("t", "Book status query", _book_status),
        ("o", label, _back),
    ]).run()
    return None


def _user_borrow():
    book_id = console.ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_id(), book_id)
    _show(ok, message)


def _user_return():
    book_id = console.ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_id(), book_id)
    _show(ok, message)


def _user_reserve():
    book_id = console.ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_id(), book_id)
    _show(ok, message)


def _user_cancel_reservation():
    book_id = console.ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_current_id(), book_id)
    _show(ok, message)


def _user_records():
    records = borrow_service.get_user_records(_current_id())
    print("\n-- Currently borrowed --")
    console.print_rows(records["borrowing"],
                       ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                       ["Book ID", "Title", "Borrowed", "Due", "Overdue"])
    print("\n-- Reservations --")
    console.print_rows(records["reservations"], ["BookId", "BookName", "BookingState"],
                       ["Book ID", "Title", "Queue #"])
    print("\n-- Returned history --")
    console.print_rows(records["history"], ["BookId", "BookName", "BorrowTime", "ReturnTime"],
                       ["Book ID", "Title", "Borrowed", "Returned"])
    return None


def _book_status():
    book_id = console.ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        _show(False, "Book not found.")
        return None
    print("\n--- Book details ---")
    console.show_fields(book, BOOK_FIELDS)
    print("\n--- Circulation status ---")
    console.print_rows(borrow_service.get_book_circulation(book["BookId"]),
                       ["StudentId", "Name", "BorrowTime", "ReturnTime", "Status"],
                       ["Student ID", "Name", "Borrowed", "Returned", "Status"])
    return None


def _search_and_print(kind):
    if kind == "title":
        keyword = console.ask("Title keyword", validator.validate_keyword)
        rows = book_service.search_by_title(keyword)
    elif kind == "author":
        author = console.ask("Author name (exact)", validator.validate_author)
        rows = book_service.search_by_author(author)
    elif kind == "category":
        category = console.ask("Category (exact)", validator.validate_category)
        rows = book_service.search_by_category(category)
    elif kind == "id":
        book_id = console.ask("Book ID (exact)", validator.validate_book_id)
        rows = book_service.search_by_book_id(book_id)
    else:
        publisher = console.ask("Publisher (exact)", validator.validate_publisher)
        rows = book_service.search_by_publisher(publisher)
    console.print_rows(rows, BOOK_COLUMNS, BOOK_HEADERS)
    return None


def _search_books():
    Menu("SEARCH BOOKS", [
        ("t", "By title (fuzzy match)", lambda: _search_and_print("title")),
        ("a", "By author (exact)", lambda: _search_and_print("author")),
        ("c", "By category", lambda: _search_and_print("category")),
        ("i", "By book ID (exact)", lambda: _search_and_print("id")),
        ("p", "By publisher", lambda: _search_and_print("publisher")),
        ("o", "Back", _back),
    ], help_text="Choose how to search. Results are listed after the query.").run()
    return None


# ---------------------------------------------------------------- admin menu
def admin_menu():
    name = auth_service.current_user["Name"]
    Menu(f"ADMINISTRATOR MENU - {name} ({_current_id()})", [
        ("u", "User management", user_management_menu),
        ("k", "Book management", book_management_menu),
        ("c", "Circulation management", circulation_menu),
        ("s", "System statistics & charts", statistics_menu),
        ("d", "Data import / export", data_menu),
        ("p", "Backup & recovery", backup_menu),
        ("f", "Regular user functions", lambda: user_menu(is_sub=True)),
        ("o", "Logout", _back),
    ]).run()
    return None


def user_management_menu():
    Menu("USER MANAGEMENT", [
        ("l", "List all users", _list_users),
        ("r", "Register a new user", _admin_register),
        ("v", "View user details", _view_user),
        ("u", "Update user information", _update_user),
        ("g", "Grant / revoke administrator", _change_role),
        ("d", "Delete user", _delete_user),
    ]).run()
    return None


def _list_users():
    console.print_rows(user_service.get_all_users(),
                       ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"],
                       ["Student ID", "Name", "Admin", "Contact", "Created"])
    return None


def _admin_register():
    sid, name, password, tel = _prompt_new_user()
    ok, message = user_service.register_user(sid, name, password, tel)
    _show(ok, message)


def _view_user():
    sid = console.ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        _show(False, "User not found.")
        return None
    console.show_fields(user, [("StudentId", "Student ID"), ("Name", "Name"),
                               ("IsAdmin", "Admin (1=yes)"), ("tel", "Contact"),
                               ("CreateTime", "Created"), ("UpdateTime", "Updated")])
    return None


def _update_user():
    sid = console.ask("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        _show(False, "User not found.")
        return None
    print("Leave a field empty to keep its current value.")
    name = console.ask("New name", validator.validate_name, allow_empty=True)
    change_pw = console.confirm("Change the password?")
    password = _ask_new_password() if change_pw else None
    tel = console.ask("New contact", validator.validate_tel, allow_empty=True)
    ok, message = user_service.update_user(sid, name or None, password, tel or None)
    _show(ok, message)
    return None


def _change_role():
    sid = console.ask("Student ID", validator.validate_student_id)
    answer = console.ask("Grant administrator rights? (y/n)", validator.validate_yes_no)
    ok, message = user_service.set_user_role(sid, answer.lower() in ("y", "yes"))
    _show(ok, message)
    return None


def _delete_user():
    sid = console.ask("Student ID", validator.validate_student_id)
    if sid == _current_id():
        _show(False, "You cannot delete the account you are logged in with.")
        return None
    if user_service.get_user_by_id(sid) is None:
        _show(False, "User not found.")
        return None
    if not console.confirm(f"Permanently delete user {sid} and their circulation history?"):
        print("Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(sid)
    _show(ok, message)
    return None


def book_management_menu():
    Menu("BOOK MANAGEMENT", [
        ("a", "Add a book", _book_add),
        ("u", "Update book information", _book_update),
        ("d", "Delete a book", _book_delete),
        ("s", "Search books", _search_books),
        ("l", "List all books", _list_books),
        ("t", "Book status query", _book_status),
    ]).run()
    return None


def _list_books():
    console.print_rows(book_service.get_all_books(), BOOK_COLUMNS, BOOK_HEADERS)
    return None


def _book_add():
    title = console.ask("Book title (1-30)", validator.validate_book_title)
    book_id = console.ask("Book ID (letters/digits/hyphen, 1-30)", validator.validate_book_id)
    author = console.ask("Author (1-20)", validator.validate_author)
    category = console.ask("Category (optional, 1-10)", validator.validate_category, allow_empty=True)
    publisher = console.ask("Publisher (optional, 1-30)", validator.validate_publisher, allow_empty=True)
    publish_time = console.ask("Publication date YYYY-MM-DD (optional)",
                               validator.validate_optional_date, allow_empty=True)
    stock = console.ask("Stock quantity (non-negative integer)", validator.validate_stock)
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None,
                                        parse_non_negative_int(stock))
    _show(ok, message)
    return None


def _book_update():
    book_id = console.ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        _show(False, "Book not found.")
        return None
    console.show_fields(book, BOOK_FIELDS)
    print("Leave a field empty to keep its current value.")
    changes = {}
    title = console.ask("New title", validator.validate_book_title, allow_empty=True)
    if title:
        changes["book_name"] = title
    author = console.ask("New author", validator.validate_author, allow_empty=True)
    if author:
        changes["auth"] = author
    category = console.ask("New category", validator.validate_category, allow_empty=True)
    if category:
        changes["category"] = category
    publisher = console.ask("New publisher", validator.validate_publisher, allow_empty=True)
    if publisher:
        changes["publisher"] = publisher
    publish_time = console.ask("New publication date", validator.validate_optional_date, allow_empty=True)
    if publish_time:
        changes["publish_time"] = publish_time
    stock = console.ask("New stock quantity", validator.validate_stock, allow_empty=True)
    if stock:
        changes["num_storage"] = parse_non_negative_int(stock)
    if not changes:
        print("No changes were made.")
        return None
    ok, message = book_service.update_book(book_id, **changes)
    _show(ok, message)
    return None


def _book_delete():
    book_id = console.ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        _show(False, "Book not found.")
        return None
    if not console.confirm(f"Delete '{book['BookName']}' (ID {book['BookId']})?"):
        print("Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book_id)
    _show(ok, message)
    return None


def circulation_menu():
    Menu("CIRCULATION MANAGEMENT", [
        ("l", "Active loans", _active_loans),
        ("o", "Overdue loans", _overdue_loans),
        ("r", "Reservation queue of a book", _reservation_queue),
        ("w", "Borrow a book for a student", _admin_borrow),
        ("e", "Return a book for a student", _admin_return),
        ("c", "Cancel a student's reservation", _admin_cancel_reservation),
    ]).run()
    return None


def _active_loans():
    console.print_rows(borrow_service.get_active_loans(),
                       ["StudentId", "Name", "BookId", "BookName", "BorrowTime"],
                       ["Student ID", "Name", "Book ID", "Title", "Borrowed"])
    return None


def _overdue_loans():
    console.print_rows(stats_service.get_overdue_loans(),
                       ["StudentId", "Name", "BookId", "BookName", "BorrowTime"],
                       ["Student ID", "Name", "Book ID", "Title", "Borrowed"])
    return None


def _reservation_queue():
    book_id = console.ask("Book ID", validator.validate_book_id)
    console.print_rows(borrow_service.get_reservation_queue(book_id),
                       ["QueuePosition", "StudentId", "Name", "ReservedOn"],
                       ["Queue #", "Student ID", "Name", "Reserved on"])
    return None


def _admin_borrow():
    sid = console.ask("Student ID", validator.validate_student_id)
    book_id = console.ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, book_id)
    _show(ok, message)
    return None


def _admin_return():
    sid = console.ask("Student ID", validator.validate_student_id)
    book_id = console.ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, book_id)
    _show(ok, message)
    return None


def _admin_cancel_reservation():
    sid = console.ask("Student ID", validator.validate_student_id)
    book_id = console.ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, book_id)
    _show(ok, message)
    return None


def statistics_menu():
    Menu("SYSTEM STATISTICS", [
        ("s", "Summary", _stats_summary),
        ("l", "Low-stock books", _stats_low_stock),
        ("f", "Circulation frequency", _stats_frequency),
        ("c", "Generate charts (PNG)", _stats_charts),
    ]).run()
    return None


def _stats_summary():
    summary = stats_service.get_summary()
    print("\n--- Summary ---")
    labels = [("total_books", "Book titles"), ("total_copies", "Total copies"),
              ("available_copies", "Available copies"), ("total_users", "Registered users"),
              ("active_loans", "Current loans"), ("active_reservations", "Current reservations"),
              ("overdue_loans", "Overdue loans")]
    for key, label in labels:
        print(f"  {label:<22}: {summary[key]}")
    return None


def _stats_low_stock():
    print(f"\n--- Books with stock below {LOW_STOCK_THRESHOLD} ---")
    console.print_rows(stats_service.get_low_stock_books(),
                       ["BookName", "NumStorage"], ["Title", "Stock"])
    return None


def _stats_frequency():
    print("\n--- Circulation frequency (most circulated first) ---")
    console.print_rows(stats_service.get_circulation_frequency(),
                       ["BookId", "BookName", "CirculationCount"],
                       ["Book ID", "Title", "Circulations"])
    return None


def _stats_charts():
    paths = chart_generator.generate_all()
    if not paths:
        _show(False, "No data available to chart, or chart generation failed.")
        return None
    print("Charts saved:")
    for path in paths:
        print(f"  {path}")
    _show(True, f"{len(paths)} chart(s) generated.")
    return None


def data_menu():
    Menu("DATA IMPORT / EXPORT", [
        ("e", "Export users (CSV)", _export_users),
        ("j", "Export books (JSON)", _export_books),
        ("i", "Import users (JSON or CSV file)", _import_users),
        ("m", "Import books (JSON or CSV file)", _import_books),
    ], help_text="Import files must be .json or .csv. Example users: evaluation/test_users.json").run()
    return None


def _export_users():
    path = data_service.export_users_csv()
    if path:
        _show(True, f"Users exported to {path}")
    else:
        _show(False, "Export failed. Check the export folder permissions.")
    return None


def _export_books():
    path = data_service.export_books_json()
    if path:
        _show(True, f"Books exported to {path}")
    else:
        _show(False, "Export failed. Check the export folder permissions.")
    return None


def _import_users():
    path = console.ask("Path to users file (.json/.csv)", validator.validate_file_path)
    ok, message = data_service.import_users(path)
    _show(ok, message)
    return None


def _import_books():
    path = console.ask("Path to books file (.json/.csv)", validator.validate_file_path)
    ok, message = data_service.import_books(path)
    _show(ok, message)
    return None


def backup_menu():
    Menu("BACKUP & RECOVERY", [
        ("n", "Back up now", _backup_now),
        ("l", "List backups", _list_backups),
        ("r", "Restore from a backup", _restore_backup),
        ("a", "Automatic backup status", _auto_backup_status),
    ]).run()
    return None


def _backup_now():
    path = backup_service.backup_database()
    if path:
        _show(True, f"Backup created: {path}")
    else:
        _show(False, "Backup failed. See logs/system.log for details.")
    return None


def _list_backups():
    backups = backup_service.list_backups()
    if not backups:
        print("  (no backup files found)")
    for path in backups:
        print(f"  {path}")
    return None


def _restore_backup():
    _list_backups()
    path = console.ask("Backup file path to restore", validator.validate_file_path)
    if not console.confirm("Restoring overwrites the current database. Continue?"):
        print("Restore cancelled.")
        return None
    ok = backup_service.restore_database(path)
    _show(ok, "Database restored from backup." if ok else "Restore failed. The backup may be invalid.")
    return None


def _auto_backup_status():
    state = "running" if backup_service.auto_backup_running() else "stopped"
    print(f"  Automatic backup: {state}, interval {BACKUP_INTERVAL_HOURS} hour(s)")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']}")
    return None
