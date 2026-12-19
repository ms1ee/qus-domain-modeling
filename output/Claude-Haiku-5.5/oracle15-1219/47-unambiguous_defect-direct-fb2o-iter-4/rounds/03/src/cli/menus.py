"""Multi-level command-line menus for the Library Management System."""
import getpass
import os

from config.database_mode import db_mode_manager
from config.settings import BACKUP_DIR, FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import TABLE_NAMES, db_manager
from utils.logger import log_error
from utils.validators import validator


class CancelInput(Exception):
    """Raised when the user enters 0 at a prompt to cancel the current operation."""


class ExitApplication(Exception):
    """Raised when input is closed or interrupted so the program can exit cleanly."""


# ----------------------------------------------------------------- input helpers

def read_line(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def read_password(prompt):
    try:
        return getpass.getpass(f"{prompt}: ")
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()
    except Exception:
        return read_line(f"{prompt} (visible): ")


def ask(label, validate=None, allow_empty=False):
    """Prompt until a valid value is entered (real-time input validation)."""
    while True:
        raw = read_line(f"{label} (0 to cancel): ")
        if raw == "0":
            raise CancelInput()
        if not raw:
            if allow_empty:
                return ""
            print("  ! This field cannot be empty.")
            continue
        if validate is None:
            return raw
        ok, error = validate(raw)
        if ok:
            return raw
        print(f"  ! {error}")


def ask_new_password():
    while True:
        password = read_password("New password (6-20 characters, no spaces)")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  ! {error}")
            continue
        confirm = read_password("Confirm password")
        if confirm != password:
            print("  ! Passwords do not match. Please try again.")
            continue
        return password


def ask_yes_no(message):
    """Operation confirmation for critical actions."""
    answer = read_line(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    read_line("Press Enter to continue...")


def print_header(title):
    print("\n" + "=" * 64)
    print(f" {title}")
    print("=" * 64)


def report(ok, message):
    print(("[OK] " if ok else "[FAILED] ") + message)
    pause()


def print_books(books):
    if not books:
        print("  No books found.")
        return
    print(f"  {'Book ID':<14}{'Title':<26}{'Author':<14}{'Category':<11}"
          f"{'Total':>6}{'Avail':>7}{'Resv':>6}")
    print("  " + "-" * 84)
    for book in books:
        print(
            f"  {str(book['BookId'])[:13]:<14}{str(book['BookName'])[:25]:<26}"
            f"{str(book['Auth'] or '')[:13]:<14}{str(book['Category'] or '-')[:10]:<11}"
            f"{book['NumStorage']:>6}{book['NumCanBorrow']:>7}{book['NumBookinged']:>6}"
        )


def print_book_detail(book):
    fields = [
        ("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
        ("Category", "Category"), ("Publisher", "Publisher"),
        ("Publication date", "PublishTime"), ("Total copies", "NumStorage"),
        ("Available", "NumCanBorrow"), ("Reservations", "NumBookinged"),
        ("Created", "CreateTime"), ("Last updated", "UpdateTime"),
    ]
    for label, key in fields:
        print(f"  {label:<18}: {book.get(key) if book.get(key) not in (None, '') else '-'}")


def print_users(users):
    if not users:
        print("  No users found.")
        return
    print(f"  {'Student ID':<12}{'Name':<22}{'Role':<14}{'Contact':<28}")
    print("  " + "-" * 76)
    for user in users:
        role = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
        print(f"  {str(user['StudentId']):<12}{str(user['Name'])[:21]:<22}"
              f"{role:<14}{str(user.get('tel') or '-')[:27]:<28}")


def print_loans(entries):
    if not entries:
        print("  None.")
        return
    for entry in entries:
        flag = "  [OVERDUE]" if entry.get("Overdue") else ""
        print(f"  {str(entry['BookId'])[:13]:<14}{str(entry['BookName'])[:26]:<27}"
              f"borrowed {entry['BorrowTime']}  due {entry['DueDate']}{flag}")


def run_menu(title, options, back_label="Back", back_tokens=()):
    """Render a menu and dispatch options by number or shortcut key until back is chosen."""
    while True:
        print_header(title)
        for number, shortcut, label, _handler in options:
            print(f"  [{number}] {label:<40} (shortcut: {shortcut})")
        print(f"  [0] {back_label}")
        choice = read_line("Select an option: ").lower()
        if choice == "0" or choice in back_tokens:
            return
        handler = None
        for number, shortcut, _label, func in options:
            if choice in (number, shortcut):
                handler = func
                break
        if handler is None:
            print("  Invalid option. Enter a number or the shortcut key shown above.")
            pause()
            continue
        try:
            handler()
        except CancelInput:
            print("Operation cancelled.")
            pause()
        except ExitApplication:
            raise
        except Exception as exc:
            log_error("menu", f"{title}: {exc!r}")
            print("An unexpected error occurred. The operation was aborted; the system is still running.")
            pause()


def verify_identity():
    """Identity check before borrow/return/reserve: the student ID must match the logged-in user."""
    current = auth_service.current_user
    if current is None:
        print("[FAILED] You must be logged in to perform this operation.")
        pause()
        return None
    entered = ask("Confirm your student ID", validator.validate_student_id)
    if entered != current["StudentId"]:
        print("[FAILED] Identity verification failed: the student ID does not match your login.")
        pause()
        return None
    return entered


def ask_book_id(allow_empty=False):
    return ask("Book ID", validator.validate_book_id, allow_empty=allow_empty)


# ----------------------------------------------------------------- top level

def main_menu():
    run_menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            ("1", "l", "User login", login_screen),
            ("2", "r", "User registration", register_screen),
            ("3", "i", "System information", system_info_screen),
            ("4", "h", "Help information", help_menu),
        ],
        back_label="Exit system",
        back_tokens=("x", "q"),
    )


def run_application():
    try:
        main_menu()
    except ExitApplication:
        pass
    print("Goodbye!")


def login_screen():
    print_header("USER LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    password = read_password("Password")
    ok, message = auth_service.login(student_id, password)
    print(("[OK] " if ok else "[FAILED] ") + message)
    if not ok:
        pause()
        return
    pause()
    if auth_service.is_admin():
        admin_menu()
    else:
        user_menu()
    auth_service.logout()
    print("You have been logged out.")
    pause()


def register_screen():
    print_header("USER REGISTRATION")
    student_id = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact phone or e-mail (optional)", validator.validate_contact, allow_empty=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report(ok, message)


def system_info_screen():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.mode.upper()}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
        count = rows[0]["cnt"] if rows else "unavailable"
        print(f"\n  Table '{table}' - records: {count}")
        for column in db_manager.get_table_structure(table):
            flag = "PRIMARY KEY" if column.get("pk") else ""
            print(f"      {column.get('name', ''):<14} {column.get('type', ''):<14} {flag}")
    pause()


def help_menu():
    run_menu(
        "HELP",
        [
            ("1", "i", "Input format instructions", help_input_formats),
            ("2", "f", "Function descriptions", help_functions),
            ("3", "k", "Shortcut keys and navigation", help_shortcuts),
        ],
        back_label="Back to main menu",
    )


def help_input_formats():
    print_header("INPUT FORMAT INSTRUCTIONS")
    print("""  Student ID : 4-10 characters, letters and digits only.
  Name       : 1-20 characters; letters, spaces, '.', apostrophe or '-'.
  Password   : 6-20 characters, no spaces (MD5 hashed before storage).
  Contact    : optional; a phone number (e.g. +1 555-0100) or an e-mail address, max 30.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, max 10 characters.   Publisher: optional, max 30 characters.
  Pub. date  : optional, standard format YYYY-MM-DD (e.g. 2021-09-30).
  Quantity   : non-negative whole number.
  Import file: .json (a list of records) or .csv (header row with the same field names).
  Cancel     : type 0 at any prompt to cancel the current operation.""")
    pause()


def help_functions():
    print_header("FUNCTION DESCRIPTIONS")
    print("""  Regular users : borrow, return, reserve (queue when out of stock), query
                  (search books, book status, personal circulation history).
  Administrators: user management (list/add/update/privileges/delete), book
                  management (list/add/update/delete/search/status), circulation
                  management (active loans, overdue loans, reservation queue),
                  system statistics and PNG charts, data import/export, backup/restore.
  Limits        : regular users may hold 5 books at a time, administrators 10.
                  Loan period is 30 days. Stock below 3 is flagged as low stock.""")
    pause()


def help_shortcuts():
    print_header("SHORTCUT KEYS AND NAVIGATION")
    print("""  - Enter the number or the shortcut letter shown in brackets to choose an option.
  - Enter 0 to go back to the previous menu (or log out / exit at the top level).
  - Main menu also accepts 'x' or 'q' to exit the system.
  - Type 0 at any input prompt to cancel the current operation.
  - Press Ctrl+C at any time to exit the program safely.""")
    pause()


# ----------------------------------------------------------------- user menus

def user_menu():
    name = auth_service.current_user["Name"] if auth_service.current_user else "guest"
    run_menu(
        f"USER MENU - Welcome, {name}",
        [
            ("1", "b", "Borrow a book", borrow_screen),
            ("2", "r", "Return a book", return_screen),
            ("3", "v", "Reserve a book (queue)", reserve_screen),
            ("4", "q", "Query (search, book status, my records)", query_menu),
        ],
        back_label="Log out",
    )


def borrow_screen():
    print_header("BORROW A BOOK")
    sid = verify_identity()
    if sid is None:
        return
    book_id = ask_book_id()
    ok, message = borrow_service.borrow_book(sid, book_id)
    report(ok, message)


def return_screen():
    print_header("RETURN A BOOK")
    sid = verify_identity()
    if sid is None:
        return
    book_id = ask_book_id()
    ok, message = borrow_service.return_book(sid, book_id)
    report(ok, message)


def reserve_screen():
    print_header("RESERVE A BOOK")
    sid = verify_identity()
    if sid is None:
        return
    book_id = ask_book_id()
    ok, message = borrow_service.reserve_book(sid, book_id)
    report(ok, message)


def query_menu():
    run_menu(
        "QUERY MENU",
        [
            ("1", "s", "Search books", search_books_screen),
            ("2", "t", "Book status and circulation", book_status_screen),
            ("3", "m", "My circulation history", my_history_screen),
        ],
    )


def search_books_screen():
    print_header("SEARCH BOOKS (leave a field empty to skip it)")
    title = ask("Title keyword (fuzzy)",
                lambda v: validator.validate_optional_text(v, "Title", validator.TITLE_MAX),
                allow_empty=True)
    author = ask("Author (exact)",
                 lambda v: validator.validate_optional_text(v, "Author", validator.AUTHOR_MAX),
                 allow_empty=True)
    category = ask("Category (exact)",
                   lambda v: validator.validate_optional_text(v, "Category", validator.CATEGORY_MAX),
                   allow_empty=True)
    book_id = ask("Book ID (exact)", validator.validate_book_id, allow_empty=True)
    publisher = ask("Publisher (exact)",
                    lambda v: validator.validate_optional_text(v, "Publisher", validator.PUBLISHER_MAX),
                    allow_empty=True)
    results = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        book_id=book_id or None, publisher=publisher or None,
    )
    print(f"\n  {len(results)} book(s) found.")
    print_books(results)
    pause()


def book_status_screen():
    print_header("BOOK STATUS")
    book_id = ask_book_id()
    detail = book_service.get_book_status(book_id)
    if detail is None:
        report(False, "Book not found.")
        return
    print()
    print_book_detail(detail["book"])
    print("\n  Current loans:")
    for loan in detail["loans"] or []:
        print(f"    - {loan['Name']} ({loan['StudentId']}) since {loan['BorrowTime']}")
    if not detail["loans"]:
        print("    None.")
    print("  Reservation queue:")
    for item in detail["reservations"] or []:
        print(f"    {item['QueuePosition']}. {item['Name']} ({item['StudentId']})")
    if not detail["reservations"]:
        print("    Empty.")
    pause()


def my_history_screen():
    current = auth_service.current_user
    if current is None:
        report(False, "You must be logged in.")
        return
    data = borrow_service.get_user_circulation(current["StudentId"])
    print_header("MY CIRCULATION RECORDS")
    print("  Currently borrowed:")
    print_loans(data["borrowed"])
    print("\n  Reservations:")
    for entry in data["reserved"]:
        print(f"    queue position {entry['BookingState']}: {entry['BookName']} ({entry['BookId']})")
    if not data["reserved"]:
        print("    None.")
    print("\n  Past records:")
    for entry in data["history"]:
        print(f"    {entry['BookName']} ({entry['BookId']}) borrowed {entry['BorrowTime']}, "
              f"returned {entry.get('ReturnTime') or '-'}")
    if not data["history"]:
        print("    None.")
    pause()


# ----------------------------------------------------------------- admin menus

def admin_menu():
    name = auth_service.current_user["Name"] if auth_service.current_user else "admin"
    run_menu(
        f"ADMINISTRATOR MENU - {name}",
        [
            ("1", "u", "User management", user_management_menu),
            ("2", "b", "Book management", book_management_menu),
            ("3", "c", "Circulation management", circulation_menu),
            ("4", "s", "System statistics and charts", statistics_menu),
            ("5", "d", "Data import/export and backup", data_menu),
            ("6", "m", "Regular user functions", user_menu),
        ],
        back_label="Log out",
    )


def user_management_menu():
    run_menu(
        "USER MANAGEMENT",
        [
            ("1", "l", "List all users", list_users_screen),
            ("2", "a", "Add a user", add_user_screen),
            ("3", "u", "Update user information", update_user_screen),
            ("4", "p", "Change privilege level", change_role_screen),
            ("5", "d", "Delete a user", delete_user_screen),
        ],
    )


def list_users_screen():
    print_header("ALL USERS")
    print_users(user_service.get_all_users())
    pause()


def add_user_screen():
    print_header("ADD A USER")
    student_id = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact phone or e-mail (optional)", validator.validate_contact, allow_empty=True)
    is_admin = ask_yes_no("Grant administrator privileges?")
    ok, message = user_service.admin_create_user(student_id, name, password, tel or None, is_admin)
    report(ok, message)


def update_user_screen():
    print_header("UPDATE USER")
    student_id = ask("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    print_users([user])
    name = ask("New name (Enter to keep)", validator.validate_name, allow_empty=True)
    new_password = read_password("New password (Enter to keep)")
    if new_password:
        ok, error = validator.validate_password(new_password)
        if not ok:
            report(False, error)
            return
    tel = ask("New contact (Enter to keep)", validator.validate_contact, allow_empty=True)
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=new_password or None,
        tel=tel or None,
    )
    report(ok, message)


def change_role_screen():
    print_header("CHANGE PRIVILEGE LEVEL")
    student_id = ask("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    currently_admin = int(user.get("IsAdmin") or 0) == 1
    target = not currently_admin
    print(f"  Current role: {'Administrator' if currently_admin else 'Regular user'}")
    if not ask_yes_no(f"Change role to {'Administrator' if target else 'Regular user'}?"):
        report(False, "Operation not confirmed; no changes were made.")
        return
    ok, message = user_service.set_user_role(student_id, target)
    report(ok, message)


def delete_user_screen():
    print_header("DELETE A USER")
    student_id = ask("Student ID of the user", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    print_users([user])
    if not ask_yes_no(f"Permanently delete user {student_id}? This cannot be undone"):
        report(False, "Deletion not confirmed; nothing was deleted.")
        return
    ok, message = user_service.delete_user(student_id)
    report(ok, message)


def book_management_menu():
    run_menu(
        "BOOK MANAGEMENT",
        [
            ("1", "l", "List all books", list_books_screen),
            ("2", "a", "Add a book", add_book_screen),
            ("3", "u", "Update book information", update_book_screen),
            ("4", "d", "Delete a book", delete_book_screen),
            ("5", "s", "Search books", search_books_screen),
            ("6", "t", "Book status and circulation", book_status_screen),
        ],
    )


def list_books_screen():
    print_header("ALL BOOKS")
    print_books(book_service.get_all_books())
    pause()


def add_book_screen():
    print_header("ADD A BOOK")
    book_id = ask_book_id()
    if book_service.get_book_by_id(book_id) is not None:
        report(False, "A book with this ID already exists. Use 'Update book information' instead.")
        return
    title = ask("Title (1-30 characters)", validator.validate_book_title)
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional, max 10)",
                   lambda v: validator.validate_optional_text(v, "Category", validator.CATEGORY_MAX),
                   allow_empty=True)
    publisher = ask("Publisher (optional, max 30)",
                    lambda v: validator.validate_optional_text(v, "Publisher", validator.PUBLISHER_MAX),
                    allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)",
                       validator.validate_optional_date, allow_empty=True)
    stock = ask("Stock quantity (non-negative integer)", validator.validate_quantity)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None,
        publish_time or None, int(stock),
    )
    report(ok, message)


def update_book_screen():
    print_header("UPDATE BOOK")
    book_id = ask_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    print_book_detail(book)
    print("\n  Press Enter to keep the current value of any field.")
    updates = {}
    title = ask("New title", validator.validate_book_title, allow_empty=True)
    if title:
        updates["book_name"] = title
    author = ask("New author", validator.validate_author, allow_empty=True)
    if author:
        updates["auth"] = author
    category = ask("New category",
                   lambda v: validator.validate_optional_text(v, "Category", validator.CATEGORY_MAX),
                   allow_empty=True)
    if category:
        updates["category"] = category
    publisher = ask("New publisher",
                    lambda v: validator.validate_optional_text(v, "Publisher", validator.PUBLISHER_MAX),
                    allow_empty=True)
    if publisher:
        updates["publisher"] = publisher
    publish_time = ask("New publication date YYYY-MM-DD", validator.validate_optional_date,
                       allow_empty=True)
    if publish_time:
        updates["publish_time"] = publish_time
    stock = ask("New stock quantity", validator.validate_quantity, allow_empty=True)
    if stock:
        updates["num_storage"] = stock
    if not updates:
        report(False, "No changes were provided.")
        return
    ok, message = book_service.update_book(book_id, updates)
    report(ok, message)


def delete_book_screen():
    print_header("DELETE A BOOK")
    book_id = ask_book_id()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    print_book_detail(book)
    if not ask_yes_no(f"Permanently delete book '{book['BookName']}' ({book_id})?"):
        report(False, "Deletion not confirmed; nothing was deleted.")
        return
    ok, message = book_service.delete_book(book_id)
    report(ok, message)


def circulation_menu():
    run_menu(
        "CIRCULATION MANAGEMENT",
        [
            ("1", "l", "List all active loans", loans_screen),
            ("2", "o", "List overdue loans", overdue_screen),
            ("3", "q", "Show reservation queue for a book", queue_screen),
        ],
    )


def loans_screen():
    print_header("ACTIVE LOANS")
    print_loans(borrow_service.get_active_loans())
    pause()


def overdue_screen():
    print_header("OVERDUE LOANS")
    print_loans(borrow_service.get_active_loans(overdue_only=True))
    pause()


def queue_screen():
    print_header("RESERVATION QUEUE")
    book_id = ask_book_id()
    queue = borrow_service.get_reservation_queue(book_id)
    if not queue:
        print("  No reservations for this book.")
    for item in queue:
        print(f"  {item['QueuePosition']}. {item['Name']} ({item['StudentId']})")
    pause()


def statistics_menu():
    run_menu(
        "SYSTEM STATISTICS",
        [
            ("1", "s", "Overall summary", summary_screen),
            ("2", "l", "Low-stock books", low_stock_screen),
            ("3", "f", "Circulation frequency ranking", frequency_screen),
            ("4", "c", "Chart: circulation frequency (bar)", chart_circulation_screen),
            ("5", "p", "Chart: available vs on loan (pie)", chart_stock_screen),
            ("6", "w", "Chart: low-stock books (bar)", chart_low_stock_screen),
        ],
    )


def summary_screen():
    summary = stats_service.get_summary()
    print_header("SYSTEM SUMMARY")
    print(f"  Book titles        : {summary['books']}")
    print(f"  Total copies       : {summary['copies']}")
    print(f"  Available copies   : {summary['available']}")
    print(f"  Registered users   : {summary['users']}")
    print(f"  Current loans      : {summary['loans']}")
    print(f"  Reservations       : {summary['reservations']}")
    print(f"  Overdue loans      : {summary['overdue']}")
    pause()


def low_stock_screen():
    print_header(f"BOOKS WITH INSUFFICIENT STOCK (stock < {LOW_STOCK_THRESHOLD})")
    rows = stats_service.get_low_stock_books()
    if not rows:
        print("  No books with insufficient stock.")
    for row in rows:
        print(f"  {row['BookName']:<40} current stock: {row['NumStorage']}")
    pause()


def frequency_screen():
    print_header("CIRCULATION FREQUENCY RANKING")
    rows = stats_service.get_circulation_frequency()
    if not rows:
        print("  No books in the system.")
    for rank, row in enumerate(rows, start=1):
        print(f"  {rank:>3}. {str(row['BookName'])[:40]:<41} {row['BookId']:<14} "
              f"circulations: {row['frequency']}")
    pause()


def _chart_result(path):
    report(bool(path), f"Chart saved to {path}" if path else "No data available to chart.")


def chart_circulation_screen():
    from utils.chart_generator import chart_generator
    _chart_result(chart_generator.generate_circulation_bar_chart())


def chart_stock_screen():
    from utils.chart_generator import chart_generator
    _chart_result(chart_generator.generate_stock_pie_chart())


def chart_low_stock_screen():
    from utils.chart_generator import chart_generator
    _chart_result(chart_generator.generate_low_stock_chart())


def data_menu():
    run_menu(
        "DATA IMPORT/EXPORT AND BACKUP",
        [
            ("1", "e", "Export users to CSV", export_users_screen),
            ("2", "j", "Export books to JSON", export_books_json_screen),
            ("3", "k", "Export books to CSV", export_books_csv_screen),
            ("4", "i", "Import users or books (JSON/CSV)", import_screen),
            ("5", "b", "Backup database now", backup_screen),
            ("6", "r", "Restore database from backup", restore_screen),
            ("7", "l", "List backup files", list_backups_screen),
            ("8", "c", "Clean old chart files", clean_charts_screen),
        ],
    )


def export_users_screen():
    ok, message = data_service.export_users_csv()
    report(ok, message)


def export_books_json_screen():
    ok, message = data_service.export_books_json()
    report(ok, message)


def export_books_csv_screen():
    ok, message = data_service.export_books_csv()
    report(ok, message)


def import_screen():
    print_header("IMPORT DATA")
    path = ask("Path to a .json or .csv file")
    kind = ask("Import type: 'u' for users, 'b' for books",
               lambda v: (v.lower() in ("u", "b"), "Please enter u or b."))
    if kind.lower() == "u":
        ok, message = data_service.import_users(path)
    else:
        ok, message = data_service.import_books(path)
    report(ok, message)


def backup_screen():
    path = backup_service.backup_database()
    report(bool(path), f"Backup saved to {path}" if path else "Backup failed; see the system log.")


def restore_screen():
    print_header("RESTORE FROM BACKUP")
    files = backup_service.list_backups()
    if not files:
        report(False, "No backup files were found in data/backup.")
        return
    for index, name in enumerate(files, start=1):
        print(f"  [{index}] {name}")
    choice = ask("Enter the backup number or file name")
    if choice.isdigit() and 1 <= int(choice) <= len(files):
        path = os.path.join(BACKUP_DIR, files[int(choice) - 1])
    else:
        path = choice if os.path.isabs(choice) else os.path.join(BACKUP_DIR, choice)
    if not ask_yes_no("This will overwrite the current database. Continue?"):
        report(False, "Restore not confirmed; the database was not changed.")
        return
    ok, message = backup_service.restore_database(path)
    report(ok, message)


def list_backups_screen():
    print_header("BACKUP FILES")
    files = backup_service.list_backups()
    if not files:
        print("  No backup files found.")
    for name in files:
        print(f"  {name}")
    pause()


def clean_charts_screen():
    from utils.chart_generator import chart_generator
    removed = chart_generator.clean_old_charts()
    report(True, f"Removed {removed} outdated chart file(s).")
