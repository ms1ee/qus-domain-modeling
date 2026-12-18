"""Multi-level command-line menus. Administrator functions are guarded by permission checks."""
from datetime import date, timedelta

from config.settings import BACKUP_DIR, CHART_DIR, LOAN_DAYS, LOG_FILE, MAX_BORROW_ADMIN, MAX_BORROW_USER
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.book_service import book_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager, describe_schema
from utils.validators import validator
from ui.console import (
    ask_keep,
    ask_validated,
    choose,
    confirm,
    pause,
    print_section,
    print_table,
    read_input,
    read_password,
)


# ---------------------------------------------------------------- helpers

def _max_len(limit):
    def check(value):
        if len(value) > limit:
            return False, f"Input cannot exceed {limit} characters."
        return True, ""
    return check


def _require_admin():
    if not auth_service.is_admin():
        print("  [!] Permission denied: administrator privileges are required.")
        pause()
        return False
    return True


def _sid():
    return auth_service.current_user.student_id


def _due_date(borrow_time):
    try:
        return (date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_DAYS)).isoformat()
    except ValueError:
        return "unknown"


def _is_overdue(borrow_time):
    try:
        return date.today() > date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_DAYS)
    except ValueError:
        return False


def _show_book_detail(book):
    print_section(f"Book details: {book.book_name}")
    fields = [
        ("Book ID", book.book_id),
        ("Title", book.book_name),
        ("Author", book.auth),
        ("Category", book.category or "-"),
        ("Publisher", book.publisher or "-"),
        ("Publication date", book.publish_time or "-"),
        ("Stock quantity", book.num_storage),
        ("Available to borrow", book.num_can_borrow),
        ("Reservation queue", book.num_booking),
    ]
    for label, value in fields:
        print(f"  {label:<20}: {value}")


def _book_rows(books):
    return [[b.book_id, b.book_name, b.auth, b.category or "-", b.publisher or "-",
             b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booking] for b in books]


BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Pub. date", "Stock", "Available", "Queue"]


def _search_books_flow():
    print_section("Book search (leave a field blank to skip it)")
    title = ask_validated("Title keyword (partial match)", _max_len(30), optional=True)
    author = ask_validated("Author (exact)", _max_len(20), optional=True)
    category = ask_validated("Category (exact)", _max_len(10), optional=True)
    book_id = ask_validated("Book ID (exact)", _max_len(30), optional=True)
    publisher = ask_validated("Publisher (exact)", _max_len(30), optional=True)
    books = book_service.search_books(title=title, author=author, category=category,
                                      book_id=book_id, publisher=publisher)
    print(f"  {len(books)} book(s) found.")
    print_table(BOOK_HEADERS, _book_rows(books))
    pause()


def _show_book_status(book_id):
    info = borrow_service.get_book_circulation(book_id)
    if info is None:
        print("  [!] Book not found.")
        return
    _show_book_detail(info["book"])
    print_section("Current loans")
    rows = [[r["StudentId"], r["UserName"] or "-", r["BorrowTime"], _due_date(r["BorrowTime"]),
             "OVERDUE" if _is_overdue(r["BorrowTime"]) else "On loan"] for r in info["loans"]]
    print_table(["Student ID", "Name", "Borrowed", "Due", "Status"], rows)
    print_section("Reservation queue")
    rows = [[r["BookingState"], r["StudentId"], r["UserName"] or "-"] for r in info["reservations"]]
    print_table(["Queue", "Student ID", "Name"], rows)


def _show_history(student_id):
    history = borrow_service.get_history(student_id)
    print_section(f"Currently borrowed ({len(history['current'])}/{MAX_BORROW_USER} for regular users)")
    rows = [[r["BookId"], r["BookName"], r["BorrowTime"], _due_date(r["BorrowTime"]),
             "OVERDUE" if _is_overdue(r["BorrowTime"]) else "On loan"] for r in history["current"]]
    print_table(["Book ID", "Title", "Borrowed", "Due", "Status"], rows)
    print_section("Reservations")
    rows = [[r["BookId"], r["BookName"], r["BookingState"]] for r in history["reservations"]]
    print_table(["Book ID", "Title", "Queue number"], rows)
    print_section("Past records (returned)")
    rows = [[r["BookId"], r["BookName"], r["BorrowTime"], r["ReturnTime"]] for r in history["past"]]
    print_table(["Book ID", "Title", "Borrowed", "Returned"], rows)


def _show_user(user):
    print_section(f"User: {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.admin else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")


# ---------------------------------------------------------------- start-up menus

def main_menu():
    while True:
        choice = choose("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            ("1", "l", "User login"),
            ("2", "r", "User registration"),
            ("3", "i", "System information"),
            ("4", "h", "Help"),
            ("0", "q", "Exit system"),
        ])
        if choice == "1":
            login_flow()
        elif choice == "2":
            register_flow()
        elif choice == "3":
            system_info()
        elif choice == "4":
            help_menu()
        elif choice == "0":
            if confirm("Are you sure you want to exit the system?"):
                print("Goodbye!")
                return


def ask_new_password():
    while True:
        first = read_password("Password (6-32 characters): ")
        ok, error = validator.validate_password(first)
        if not ok:
            print(f"  [!] {error}")
            continue
        second = read_password("Confirm password: ")
        if first != second:
            print("  [!] Passwords do not match. Please try again.")
            continue
        return first


def register_flow():
    print_section("User registration")
    sid = ask_validated("Student ID (letters/digits, 1-20 chars)", validator.validate_student_id)
    name = ask_validated("Name (1-20 chars)", validator.validate_name)
    pwd = ask_new_password()
    tel = ask_validated("Contact phone/email (optional)", validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(sid, name, pwd, tel or None)
    print(f"  {msg}")
    pause()


def login_flow():
    print_section("User login")
    sid = ask_validated("Student ID", validator.validate_student_id)
    pwd = read_password("Password: ")
    ok, msg = auth_service.login(sid, pwd)
    print(f"  {msg}")
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def system_info():
    print_section("System information")
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file      : {LOG_FILE}")
    print(f"  Chart folder  : {CHART_DIR}")
    print(f"  Backup folder : {BACKUP_DIR} ({len(backup_service.list_backups())} backup(s))")
    for table, columns in describe_schema().items():
        print_section(f"Table: {table}")
        print_table(["Column", "Type", "Primary key"],
                    [[name, ctype or "-", "yes" if pk else "no"] for name, ctype, pk in columns])
    pause()


def help_menu():
    while True:
        choice = choose("HELP", [
            ("1", "f", "Input format instructions"),
            ("2", "d", "Function descriptions"),
            ("3", "k", "Shortcut keys"),
            ("0", "x", "Back to previous menu"),
        ])
        if choice == "0":
            return
        if choice == "1":
            print_section("Input formats")
            print("  Student ID : 1-20 letters or digits, no special characters.")
            print("  Password   : 6-32 characters.")
            print("  Name       : 1-20 characters (letters, digits, spaces, . ' -).")
            print("  Contact    : optional phone number or email, up to 30 characters.")
            print("  Book ID    : 1-30 characters, ISBN recommended (letters, digits, - . _).")
            print("  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.")
            print("  Dates      : YYYY-MM-DD, must be a real calendar date.")
            print("  Stock      : non-negative integer.")
        elif choice == "2":
            print_section("Function descriptions")
            print("  Regular users : borrow (max 5), return, reserve out-of-stock books, query history,")
            print("                  book status and search.")
            print("  Administrators: user management, book management, circulation management,")
            print("                  statistics and charts, data import/export, backup/restore, and")
            print("                  all regular user functions.")
            print(f"  Loan period   : {LOAN_DAYS} days. Admin borrow limit: {MAX_BORROW_ADMIN} books.")
        elif choice == "3":
            print_section("Shortcut keys")
            print("  Every menu option can be selected by its number or its shortcut letter.")
            print("  Main menu: l login, r register, i system info, h help, q exit.")
            print("  User menu: b borrow, r return, v reserve, f query, x logout.")
            print("  Admin menu: u users, k books, c circulation, s statistics, d data, m user functions, x logout.")
            print("  Ctrl+C at any prompt exits the program safely.")
        pause()


# ---------------------------------------------------------------- user menus

def user_menu():
    user = auth_service.current_user
    while True:
        choice = choose(f"USER MENU - {user.name} ({user.student_id})", [
            ("1", "b", "Borrow book"),
            ("2", "r", "Return book"),
            ("3", "v", "Reserve book / cancel reservation"),
            ("4", "f", "Query (history, book status, search)"),
            ("0", "x", "Back / logout"),
        ])
        if choice == "0":
            return
        if choice == "1":
            bid = ask_validated("Book ID to borrow", validator.validate_book_id)
            ok, msg = borrow_service.borrow_book(_sid(), bid)
            print(f"  {msg}")
            pause()
        elif choice == "2":
            bid = ask_validated("Book ID to return", validator.validate_book_id)
            ok, msg = borrow_service.return_book(_sid(), bid)
            print(f"  {msg}")
            pause()
        elif choice == "3":
            reservation_menu()
        elif choice == "4":
            query_menu()


def reservation_menu():
    while True:
        choice = choose("RESERVATION", [
            ("1", "r", "Reserve an out-of-stock book"),
            ("2", "c", "Cancel my reservation"),
            ("0", "x", "Back"),
        ])
        if choice == "0":
            return
        bid = ask_validated("Book ID", validator.validate_book_id)
        if choice == "1":
            ok, msg = borrow_service.reserve_book(_sid(), bid)
        else:
            ok, msg = borrow_service.cancel_reservation(_sid(), bid)
        print(f"  {msg}")
        pause()


def query_menu():
    while True:
        choice = choose("QUERY", [
            ("1", "h", "My borrowing history"),
            ("2", "b", "Book status (circulation)"),
            ("3", "s", "Search books"),
            ("0", "x", "Back"),
        ])
        if choice == "0":
            return
        if choice == "1":
            _show_history(_sid())
            pause()
        elif choice == "2":
            bid = ask_validated("Book ID", validator.validate_book_id)
            _show_book_status(bid)
            pause()
        elif choice == "3":
            _search_books_flow()


# ---------------------------------------------------------------- admin menus

def admin_menu():
    user = auth_service.current_user
    while True:
        choice = choose(f"ADMINISTRATOR MENU - {user.name} ({user.student_id})", [
            ("1", "u", "User management"),
            ("2", "k", "Book management"),
            ("3", "c", "Circulation management"),
            ("4", "s", "System statistics"),
            ("5", "d", "Data import / export / backup"),
            ("6", "m", "Regular user functions"),
            ("0", "x", "Back / logout"),
        ])
        if choice == "0":
            return
        if not _require_admin():
            continue
        if choice == "1":
            user_management_menu()
        elif choice == "2":
            book_management_menu()
        elif choice == "3":
            circulation_menu()
        elif choice == "4":
            statistics_menu()
        elif choice == "5":
            data_menu()
        elif choice == "6":
            user_menu()


def user_management_menu():
    while True:
        choice = choose("USER MANAGEMENT", [
            ("1", "l", "List all users"),
            ("2", "v", "View user details"),
            ("3", "a", "Add user"),
            ("4", "e", "Update user"),
            ("5", "p", "Change user permission"),
            ("6", "del", "Delete user"),
            ("0", "x", "Back"),
        ])
        if choice == "0":
            return
        if not _require_admin():
            continue
        if choice == "1":
            users = user_service.get_all_users()
            print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                        [[u.student_id, u.name, "Admin" if u.admin else "User", u.tel or "-",
                          u.create_time or "-"] for u in users])
            pause()
        elif choice == "2":
            sid = ask_validated("Student ID", validator.validate_student_id)
            user = user_service.get_user_by_id(sid)
            if user is None:
                print("  [!] User not found.")
            else:
                _show_user(user)
            pause()
        elif choice == "3":
            register_flow()
        elif choice == "4":
            sid = ask_validated("Student ID to update", validator.validate_student_id)
            user = user_service.get_user_by_id(sid)
            if user is None:
                print("  [!] User not found.")
                pause()
                continue
            _show_user(user)
            print("  Press Enter to keep the current value.")
            name = ask_keep("New name", user.name, validator.validate_name)
            tel = ask_keep("New contact", user.tel, validator.validate_tel)
            pwd = None
            if confirm("Change the password?"):
                pwd = ask_new_password()
            if name is None and tel is None and pwd is None:
                print("  No changes were made.")
            elif confirm("Save changes?"):
                ok, msg = user_service.update_user(sid, name=name, password=pwd, tel=tel)
                print(f"  {msg}")
            pause()
        elif choice == "5":
            sid = ask_validated("Student ID", validator.validate_student_id)
            user = user_service.get_user_by_id(sid)
            if user is None:
                print("  [!] User not found.")
                pause()
                continue
            make_admin = confirm(f"Grant administrator privileges to {sid}? (No = regular user)")
            if confirm("Apply this permission change?"):
                ok, msg = user_service.set_permission(sid, make_admin)
                print(f"  {msg}")
            pause()
        elif choice == "6":
            sid = ask_validated("Student ID to delete", validator.validate_student_id)
            if confirm(f"Permanently delete user {sid} and their circulation history?"):
                ok, msg = user_service.delete_user(sid)
                print(f"  {msg}")
            pause()


def book_management_menu():
    while True:
        choice = choose("BOOK MANAGEMENT", [
            ("1", "a", "Add book"),
            ("2", "e", "Update book"),
            ("3", "del", "Delete book"),
            ("4", "s", "Search books"),
            ("5", "v", "View book status"),
            ("6", "l", "List all books"),
            ("0", "x", "Back"),
        ])
        if choice == "0":
            return
        if not _require_admin():
            continue
        if choice == "1":
            _add_book_flow()
        elif choice == "2":
            _update_book_flow()
        elif choice == "3":
            _delete_book_flow()
        elif choice == "4":
            _search_books_flow()
        elif choice == "5":
            bid = ask_validated("Book ID", validator.validate_book_id)
            _show_book_status(bid)
            pause()
        elif choice == "6":
            print_table(BOOK_HEADERS, _book_rows(book_service.get_all_books()))
            pause()


def _add_book_flow():
    print_section("Add new book")
    title = ask_validated("Book title (1-30 chars)", validator.validate_book_title)
    bid = ask_validated("Book ID (ISBN recommended, 1-30 chars)", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print("  [!] A book with this ID already exists.")
        pause()
        return
    author = ask_validated("Author (1-20 chars)", validator.validate_author)
    category = ask_validated("Category (optional, max 10 chars)", validator.validate_category, optional=True)
    publisher = ask_validated("Publisher (optional, max 30 chars)", validator.validate_publisher, optional=True)
    publish_time = ask_validated("Publication date YYYY-MM-DD (optional)", validator.validate_date, optional=True)
    stock = ask_validated("Stock quantity (non-negative integer)", validator.validate_quantity)
    ok, msg = book_service.add_book(title, bid, author, category or None, publisher or None,
                                    publish_time or None, validator.to_int(stock))
    print(f"  {msg}")
    pause()


def _update_book_flow():
    print_section("Update book")
    bid = ask_validated("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  [!] Book not found.")
        pause()
        return
    _show_book_detail(book)
    print("  Press Enter to keep the current value.")
    title = ask_keep("New title", book.book_name, validator.validate_book_title)
    author = ask_keep("New author", book.auth, validator.validate_author)
    category = ask_keep("New category", book.category, validator.validate_category)
    publisher = ask_keep("New publisher", book.publisher, validator.validate_publisher)
    pubdate = ask_keep("New publication date", book.publish_time, validator.validate_date)
    stock = ask_keep("New stock quantity", book.num_storage, validator.validate_quantity)
    if all(v is None for v in (title, author, category, publisher, pubdate, stock)):
        print("  No changes were made.")
    elif confirm("Save these changes?"):
        ok, msg = book_service.update_book(
            bid, book_name=title, auth=author, category=category, publisher=publisher,
            publish_time=pubdate, num_storage=stock,
        )
        print(f"  {msg}")
    pause()


def _delete_book_flow():
    print_section("Delete book")
    bid = ask_validated("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  [!] Book not found.")
        pause()
        return
    _show_book_detail(book)
    if confirm(f"Permanently delete '{book.book_name}'? This cannot be undone"):
        ok, msg = book_service.delete_book(bid)
        print(f"  {msg}")
    else:
        print("  Deletion cancelled.")
    pause()


def circulation_menu():
    while True:
        choice = choose("CIRCULATION MANAGEMENT", [
            ("1", "l", "List all active loans"),
            ("2", "r", "Return a book on behalf of a user"),
            ("0", "x", "Back"),
        ])
        if choice == "0":
            return
        if not _require_admin():
            continue
        if choice == "1":
            rows = [[r["StudentId"], r["UserName"] or "-", r["BookId"], r["BookName"],
                     r["BorrowTime"], "OVERDUE" if _is_overdue(r["BorrowTime"]) else "On loan"]
                    for r in borrow_service.list_active_loans()]
            print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Status"], rows)
            pause()
        elif choice == "2":
            sid = ask_validated("Student ID", validator.validate_student_id)
            bid = ask_validated("Book ID", validator.validate_book_id)
            ok, msg = borrow_service.return_book(sid, bid)
            print(f"  {msg}")
            pause()


def statistics_menu():
    while True:
        choice = choose("SYSTEM STATISTICS", [
            ("1", "s", "Summary (books, users, loans, reservations)"),
            ("2", "w", "Low-stock books (stock below 3)"),
            ("3", "f", "Circulation frequency"),
            ("4", "c", "Generate charts (PNG)"),
            ("0", "x", "Back"),
        ])
        if choice == "0":
            return
        if not _require_admin():
            continue
        if choice == "1":
            s = stats_service.summary()
            print_section("Summary")
            print(f"  Total books         : {s['total_books']}")
            print(f"  Total users         : {s['total_users']}")
            print(f"  Current loans       : {s['current_loans']}")
            print(f"  Reservations        : {s['reservations']}")
            pause()
        elif choice == "2":
            print_section("Books with insufficient stock (stock < 3)")
            print_table(["Book ID", "Title", "Current stock"],
                        [[r["BookId"], r["BookName"], r["NumStorage"]] for r in stats_service.low_stock_books()])
            pause()
        elif choice == "3":
            print_section("Circulation frequency (most circulated first)")
            print_table(["Book ID", "Title", "Times circulated"],
                        [[r["BookId"], r["BookName"], r["Times"]] for r in stats_service.circulation_frequency()])
            pause()
        elif choice == "4":
            paths = stats_service.generate_charts()
            if paths:
                print("  Charts saved:")
                for p in paths:
                    print(f"    {p}")
            else:
                print("  [!] No charts were generated (no data, or matplotlib is not installed).")
            pause()


def data_menu():
    while True:
        choice = choose("DATA IMPORT / EXPORT / BACKUP", [
            ("1", "eu", "Export users to CSV"),
            ("2", "bj", "Export books to JSON"),
            ("3", "bc", "Export books to CSV"),
            ("4", "iu", "Import users (JSON/CSV)"),
            ("5", "ib", "Import books (JSON/CSV)"),
            ("6", "bk", "Back up database now"),
            ("7", "rs", "Restore database from backup"),
            ("0", "x", "Back"),
        ])
        if choice == "0":
            return
        if not _require_admin():
            continue
        if choice in ("1", "2", "3"):
            defaults = {"1": "data/exports/users.csv", "2": "data/exports/books.json",
                        "3": "data/exports/books.csv"}
            path = read_input(f"Output file [{defaults[choice]}]: ") or defaults[choice]
            if choice == "1":
                ok = data_io_service.export_users_csv(path)
            elif choice == "2":
                ok = data_io_service.export_books_json(path)
            else:
                ok = data_io_service.export_books_csv(path)
            print(f"  {'Export saved to ' + path if ok else 'Export failed. Check the path and permissions.'}")
            pause()
        elif choice in ("4", "5"):
            path = read_input("Input file path (.json or .csv): ")
            if not path:
                print("  [!] A file path is required.")
            elif choice == "4":
                ok, msg = data_io_service.import_users(path)
                print(f"  {msg}")
            else:
                ok, msg = data_io_service.import_books(path)
                print(f"  {msg}")
            pause()
        elif choice == "6":
            path = backup_service.backup_database()
            print(f"  Backup saved to {path}" if path else "  [!] Backup failed.")
            pause()
        elif choice == "7":
            backups = backup_service.list_backups()
            if not backups:
                print("  [!] No backups found in " + BACKUP_DIR)
                pause()
                continue
            print_table(["#", "Backup file"], [[i + 1, b] for i, b in enumerate(backups)])
            raw = read_input("Enter backup number to restore: ")
            if not raw.isdigit() or not (1 <= int(raw) <= len(backups)):
                print("  [!] Invalid selection.")
            elif confirm("Restoring overwrites the current database. Continue?"):
                ok = backup_service.restore_database(backups[int(raw) - 1])
                print("  Database restored successfully." if ok else "  [!] Restore failed.")
            pause()
