"""Multi-level command-line menus: main -> administrator/user -> management submenus."""
import os

from cli.console import (ask_valid, confirm, pause, print_banner, print_result, print_table,
                         read_choice, read_input, read_password, run_menu, safe_call)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
                ("NumStorage", "Total"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]
LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("DueDate", "Due date"), ("Overdue", "Overdue")]
ALL_LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                    ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                    ("Overdue", "Overdue")]
RESERVE_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue no.")]
HISTORY_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                   ("ReturnTime", "Returned")]
USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("tel", "Contact"), ("CreateTime", "Created")]


# ---------- validation helpers ----------

def _required(check, label):
    def wrapper(value):
        if not str(value or "").strip():
            return False, f"{label} cannot be empty."
        return check(value)
    return wrapper


def _existing_file(value):
    if not os.path.isfile(value.strip()):
        return False, "File not found. Please enter a valid file path."
    return True, ""


def _check_new_student_id(value):
    ok, err = validator.validate_student_id(value)
    if not ok:
        return ok, err
    if user_service.get_user_by_id(value) is not None:
        return False, "This student ID is already registered."
    return True, ""


def _check_new_book_id(value):
    ok, err = validator.validate_book_id(value)
    if not ok:
        return ok, err
    if book_service.get_book_by_id(value) is not None:
        return False, "This book ID already exists. Use the update function instead."
    return True, ""


def _ask_new_password():
    while True:
        password = read_password("Password (6-20 characters, no spaces): ")
        ok, err = validator.validate_password(password)
        if not ok:
            print(f"  Error: {err}")
            continue
        if read_password("Confirm password: ") != password:
            print("  Error: the passwords do not match.")
            continue
        return password


def _ask_path(label, default):
    value = read_input(f"{label} [{default}]: ")
    return value or default


# ---------- main menu ----------

def main_menu():
    while True:
        print_banner("LIBRARY MANAGEMENT SYSTEM - MAIN MENU")
        print("  1. Login              [l]")
        print("  2. Register           [r]")
        print("  3. System information [i]")
        print("  4. Help               [h]")
        print("  0. Exit               [q]")
        choice = read_choice("Select an option: ")
        if choice in ("1", "l"):
            safe_call(_login_flow)
        elif choice in ("2", "r"):
            safe_call(_register_flow)
        elif choice in ("3", "i"):
            safe_call(_system_info)
        elif choice in ("4", "h"):
            safe_call(help_menu)
        elif choice in ("0", "q", "exit"):
            print("\n  Goodbye!")
            return
        else:
            print("  Invalid option. Please try again.")


def _login_flow():
    print_banner("USER LOGIN")
    student_id = read_input("Student ID: ")
    password = read_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(f"\n  {message}")
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            _admin_menu()
        else:
            _user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def _register_flow():
    print_banner("USER REGISTRATION")
    print("  Enter your details. Type 'cancel' at any prompt to abort.")
    student_id = ask_valid("Student ID (4-10 letters/digits): ", _check_new_student_id)
    name = ask_valid("Name: ", validator.validate_name)
    password = _ask_new_password()
    tel = ask_valid("Contact (phone or email, optional): ", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print_result(ok, message)
    pause()


def _system_info():
    print_banner("SYSTEM INFORMATION")
    print(f"  Database mode  : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file  : {db_manager.db_path}")
    print(f"  Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file       : {FILE_PATHS['log_file']}")
    print(f"  Chart folder   : {FILE_PATHS['chart_dir']}")
    print(f"  Backup folder  : {FILE_PATHS['backup_dir']}")
    print(f"  Total books    : {book_service.count_books()}")
    print(f"  Total users    : {user_service.count_users()}")
    pause()


# ---------- help ----------

def help_menu():
    run_menu("HELP", [
        ("f", "Input format instructions", _help_formats),
        ("d", "Function descriptions", _help_functions),
        ("k", "Shortcut key prompts", _help_shortcuts),
    ])


def _help_formats():
    print_banner("INPUT FORMAT INSTRUCTIONS")
    print("""  Student ID : 4-10 characters, letters and digits only.
  Name       : 1-20 characters; letters (Chinese or English), spaces, '.', ''' and '-'.
  Password   : 6-20 characters, no spaces.
  Contact    : optional, up to 30 characters (phone number or e-mail).
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.
               Characters < > ; ' " \\ ` are not allowed.
  Dates      : YYYY-MM-DD (for example 2024-03-15); the date must exist.
  Stock      : a whole number, 0 or greater.
  Import     : JSON (a list of records, or an object with a 'books'/'users' list)
               or CSV (first line is the header). Fields: BookName, BookId, Auth,
               Category, Publisher, PublishTime, NumStorage for books;
               StudentId, Name, Password, tel, IsAdmin for users.
               Exported user files contain no passwords, so a password must be added
               before importing them again.""")
    pause()


def _help_functions():
    print_banner("FUNCTION DESCRIPTIONS")
    print("""  Regular users : borrow, return and reserve books; query books and view your history.
  Administrators: user management, book management, circulation management on behalf of
                  students, system statistics and charts, data import/export and backup,
                  plus all regular user functions.
  Borrowing     : 30-day loan period; limit of 5 books for users and 10 for administrators.
                  A book with no copies left can be reserved; reservations form a queue.
  Returning     : the first reserver in the queue is automatically assigned the returned copy.
  Backups       : a database backup is made at startup if none exists in the last 24 hours,
                  and then once every 24 hours while the system runs.""")
    pause()


def _help_shortcuts():
    print_banner("SHORTCUT KEYS")
    print("""  Main menu : 1/l login, 2/r register, 3/i system information, 4/h help, 0/q exit.
  Other menus: type the number or the letter shown in brackets.
  0 or 'back' returns to the previous menu. 'h' shows the shortcuts of the current menu.
  'cancel' at any input prompt cancels the current operation.
  Ctrl+C exits the program at any time.""")
    pause()


# ---------- user menus ----------

def _user_menu():
    run_menu("USER MENU", [
        ("b", "Borrow a book", _user_borrow),
        ("r", "Return a book", _user_return),
        ("v", "Reserve a book", _user_reserve),
        ("q", "Query books and my records", _query_menu),
    ])


def _current_student():
    return auth_service.operator_id()


def _user_borrow():
    print_banner("BORROW BOOK")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_student(), book_id)
    print_result(ok, message)
    pause()


def _user_return():
    print_banner("RETURN BOOK")
    records = borrow_service.get_user_records(_current_student())
    print("  Books you currently have on loan:")
    print_table(records["borrowed"], LOAN_COLUMNS)
    if not records["borrowed"]:
        pause()
        return
    book_id = ask_valid("Book ID to return: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_student(), book_id)
    print_result(ok, message)
    pause()


def _user_reserve():
    print_banner("RESERVE BOOK")
    print("  Reservations are only accepted for books that are currently out of stock.")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_student(), book_id)
    print_result(ok, message)
    pause()


def _query_menu():
    run_menu("QUERY", [
        ("s", "Search books", _search_menu),
        ("d", "Book details and circulation status", _book_status),
        ("r", "My circulation history", _my_history),
    ])


def _show_books(rows, heading):
    print_banner(heading)
    if not rows:
        print("  No matching books found.")
    else:
        print_table(rows, BOOK_COLUMNS)
    pause()


def _search_menu():
    run_menu("SEARCH BOOKS", [
        ("t", "By title (fuzzy match)", _search_by_title),
        ("a", "By author (exact match)", _search_by_author),
        ("c", "By category", _search_by_category),
        ("i", "By book ID (exact match)", _search_by_id),
        ("p", "By publisher", _search_by_publisher),
        ("l", "List all books", _list_books),
    ])


def _search_by_title():
    keyword = ask_valid("Title keyword: ", _required(validator.validate_book_title, "Keyword"))
    _show_books(book_service.search_by_title(keyword), f"Books whose title contains '{keyword}'")


def _search_by_author():
    author = ask_valid("Author name: ", _required(validator.validate_author, "Author"))
    _show_books(book_service.search_by_author(author), f"Books by '{author}'")


def _search_by_category():
    category = ask_valid("Category: ", _required(validator.validate_category, "Category"))
    _show_books(book_service.search_by_category(category), f"Books in category '{category}'")


def _search_by_id():
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    _show_books(book_service.search_by_id(book_id), f"Book with ID '{book_id}'")


def _search_by_publisher():
    publisher = ask_valid("Publisher: ", _required(validator.validate_publisher, "Publisher"))
    _show_books(book_service.search_by_publisher(publisher), f"Books from '{publisher}'")


def _list_books():
    _show_books(book_service.get_all_books(), "ALL BOOKS")


def _book_status():
    print_banner("BOOK STATUS")
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    detail = book_service.get_book_detail(book_id)
    if detail is None:
        print_result(False, "Book not found.")
        pause()
        return
    book = detail["book"]
    print_banner(f"BOOK DETAILS: {book['BookId']}")
    fields = [("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
              ("Publisher", "Publisher"), ("Publication date", "PublishTime"),
              ("Total copies", "NumStorage"), ("Available copies", "NumCanBorrow"),
              ("Reservations", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<18}: {'-' if value in (None, '') else value}")
    if auth_service.is_admin():
        circulation = detail["circulation"]
        active = [row for row in circulation if row["BorrowState"] == 1]
        queued = [row for row in circulation if row["BookingState"] and row["BookingState"] > 0]
        print("\n  Current loans:")
        print_table(active, [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")])
        print("\n  Reservation queue:")
        print_table(queued, [("StudentId", "Student ID"), ("Name", "Name"), ("BookingState", "Queue no.")])
    pause()


def _my_history():
    records = borrow_service.get_user_records(_current_student())
    print_banner("MY CIRCULATION HISTORY")
    print("  Currently borrowed:")
    print_table(records["borrowed"], LOAN_COLUMNS)
    print("\n  Reservations:")
    print_table(records["reserved"], RESERVE_COLUMNS)
    print("\n  Returned history:")
    print_table(records["returned"], HISTORY_COLUMNS)
    pause()


# ---------- administrator menus ----------

def _admin_menu():
    run_menu("ADMINISTRATOR MENU", [
        ("u", "User management", _user_management_menu),
        ("b", "Book management", _book_management_menu),
        ("c", "Circulation management", _circulation_menu),
        ("s", "System statistics and charts", _stats_menu),
        ("d", "Data import/export and backup", _data_menu),
        ("f", "Regular user functions", _user_menu),
    ])


def _user_management_menu():
    run_menu("USER MANAGEMENT", [
        ("l", "List all users", _list_users),
        ("v", "View a user", _view_user),
        ("n", "Register a new user", _register_flow),
        ("e", "Update user information", _update_user),
        ("p", "Change user privilege level", _change_privilege),
        ("x", "Delete a user account", _delete_user),
    ])


def _user_rows(users):
    return [dict(user, Role="Administrator" if int(user["IsAdmin"] or 0) else "Regular user")
            for user in users]


def _list_users():
    print_banner("ALL USERS")
    print_table(_user_rows(user_service.get_all_users()), USER_COLUMNS)
    pause()


def _view_user():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
    else:
        print_table(_user_rows([user]), USER_COLUMNS + [("UpdateTime", "Updated")])
    pause()


def _update_user():
    print_banner("UPDATE USER")
    student_id = ask_valid("Student ID of the user: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    print(f"  Current name: {user['Name']}   Current contact: {user['tel'] or '-'}")
    name = ask_valid("New name (blank to keep): ", validator.validate_name, optional=True)
    tel = ask_valid("New contact (blank to keep): ", validator.validate_tel, optional=True)
    new_password = None
    if confirm("Change the password?"):
        new_password = _ask_new_password()
    ok, message = user_service.update_user(student_id, name=name or None, tel=tel or None,
                                           password=new_password)
    print_result(ok, message)
    pause()


def _change_privilege():
    print_banner("CHANGE PRIVILEGE LEVEL")
    student_id = ask_valid("Student ID of the user: ", validator.validate_student_id)
    if student_id == _current_student():
        print_result(False, "You cannot change your own privilege level.")
        pause()
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) else "Regular user"
    print(f"  Current role: {current}")
    level = ask_valid("New role (1 = administrator, 0 = regular user): ",
                      lambda v: (v in ("0", "1"), "Please enter 0 or 1."))
    if not confirm("Apply this change?"):
        print("  Cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(student_id, level == "1")
    print_result(ok, message)
    pause()


def _delete_user():
    print_banner("DELETE USER")
    student_id = ask_valid("Student ID of the user to delete: ", validator.validate_student_id)
    if student_id == _current_student():
        print_result(False, "You cannot delete your own account while logged in.")
        pause()
        return
    if user_service.get_user_by_id(student_id) is None:
        print_result(False, "User not found.")
        pause()
        return
    if not confirm(f"Are you sure you want to delete user {student_id}? This cannot be undone"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)
    pause()


def _book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        ("a", "Add a book", _add_book),
        ("l", "List all books", _list_books),
        ("s", "Search books", _search_menu),
        ("v", "View book details and circulation", _book_status),
        ("u", "Update book information", _update_book),
        ("x", "Delete a book", _delete_book),
    ])


def _add_book():
    print_banner("ADD BOOK")
    title = ask_valid("Title: ", validator.validate_book_title)
    book_id = ask_valid("Book ID (letters, digits, hyphens): ", _check_new_book_id)
    author = ask_valid("Author: ", validator.validate_author)
    category = ask_valid("Category (optional): ", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher (optional): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional): ", validator.validate_date,
                             optional=True)
    stock = ask_valid("Stock quantity (whole number, 0 or more): ", validator.validate_non_negative_int)
    ok, message = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                        publish_time or None, int(stock))
    print_result(ok, message)
    pause()


def _update_book():
    print_banner("UPDATE BOOK")
    book_id = ask_valid("Book ID to update: ", validator.validate_book_id)
    detail = book_service.get_book_detail(book_id)
    if detail is None:
        print_result(False, "Book not found.")
        pause()
        return
    book = detail["book"]
    print(f"  Current: '{book['BookName']}' by {book['Auth']}, total {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    title = ask_valid("New title (blank to keep): ", validator.validate_book_title, optional=True)
    author = ask_valid("New author (blank to keep): ", validator.validate_author, optional=True)
    category = ask_valid("New category (blank to keep): ", validator.validate_category, optional=True)
    publisher = ask_valid("New publisher (blank to keep): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("New publication date (blank to keep): ", validator.validate_date,
                             optional=True)
    stock = ask_valid("New total stock (blank to keep): ", validator.validate_non_negative_int,
                      optional=True)
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock) if stock else None,
    )
    print_result(ok, message)
    pause()


def _delete_book():
    print_banner("DELETE BOOK")
    book_id = ask_valid("Book ID to delete: ", validator.validate_book_id)
    detail = book_service.get_book_detail(book_id)
    if detail is None:
        print_result(False, "Book not found.")
        pause()
        return
    print(f"  Book: '{detail['book']['BookName']}' ({book_id})")
    if not confirm("Are you sure you want to delete this book? This cannot be undone"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    print_result(ok, message)
    pause()


def _circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        ("b", "Borrow a book for a student", _admin_borrow),
        ("r", "Return a book for a student", _admin_return),
        ("v", "Reserve a book for a student", _admin_reserve),
        ("l", "View all current loans", _all_loans),
        ("o", "View overdue loans", _overdue_loans),
    ])


def _admin_borrow():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print_result(ok, message)
    pause()


def _admin_return():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)
    pause()


def _admin_reserve():
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print_result(ok, message)
    pause()


def _all_loans():
    print_banner("CURRENT LOANS")
    print_table(borrow_service.get_all_active_loans(), ALL_LOAN_COLUMNS)
    pause()


def _overdue_loans():
    print_banner("OVERDUE LOANS")
    print_table(borrow_service.get_overdue_loans(), ALL_LOAN_COLUMNS)
    pause()


def _stats_menu():
    run_menu("SYSTEM STATISTICS", [
        ("s", "Overall summary", _summary),
        ("w", "Books with insufficient stock", _low_stock),
        ("f", "Circulation frequency ranking", _frequency),
        ("c", "Generate statistical charts (PNG)", _charts),
    ])


def _summary():
    stats = stats_service.get_summary()
    print_banner("SYSTEM STATISTICS SUMMARY")
    print(f"  Total books             : {stats['total_books']}")
    print(f"  Total users             : {stats['total_users']}")
    print(f"  Current loans           : {stats['current_loans']}")
    print(f"  Reservations            : {stats['reservations']}")
    print(f"  Overdue loans           : {stats['overdue_loans']}")
    print(f"  Books with low stock    : {stats['low_stock_books']}")
    pause()


def _low_stock():
    print_banner(f"BOOKS WITH STOCK BELOW {LOW_STOCK_THRESHOLD}")
    print_table(stats_service.get_low_stock_books(LOW_STOCK_THRESHOLD),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumCanBorrow", "Current stock")])
    pause()


def _frequency():
    print_banner("CIRCULATION FREQUENCY (SORTED)")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Circulation count")])
    pause()


def _charts():
    paths = stats_service.generate_charts()
    print_banner("STATISTICAL CHARTS")
    if not paths:
        print("  No charts were generated (no data, or matplotlib is unavailable).")
    for path in paths:
        print(f"  Saved: {path}")
    pause()


def _data_menu():
    run_menu("DATA IMPORT/EXPORT AND BACKUP", [
        ("u", "Export users (CSV)", _export_users),
        ("b", "Export books (JSON or CSV)", _export_books),
        ("i", "Import users (JSON or CSV)", _import_users),
        ("m", "Import books (JSON or CSV)", _import_books),
        ("k", "Backup database now", _backup_now),
        ("r", "Restore database from a backup", _restore_backup),
    ])


def _export_users():
    print_banner("EXPORT USERS")
    default = os.path.join(FILE_PATHS["export_dir"], "users_export.csv")
    path = _ask_path("Output file", default)
    ok, message = import_export_service.export_users(path, "csv")
    print_result(ok, message)
    pause()


def _export_books():
    print_banner("EXPORT BOOKS")
    fmt = read_choice("Format (json/csv) [json]: ") or "json"
    if fmt not in ("json", "csv"):
        print_result(False, "Please choose json or csv.")
        pause()
        return
    default = os.path.join(FILE_PATHS["export_dir"], f"books_export.{fmt}")
    path = _ask_path("Output file", default)
    ok, message = import_export_service.export_books(path, fmt)
    print_result(ok, message)
    pause()


def _import_users():
    print_banner("IMPORT USERS")
    path = ask_valid("File to import (.json or .csv): ", _existing_file).strip()
    ok, message = import_export_service.import_users(path)
    print_result(ok, message)
    pause()


def _import_books():
    print_banner("IMPORT BOOKS")
    path = ask_valid("File to import (.json or .csv): ", _existing_file).strip()
    ok, message = import_export_service.import_books(path)
    print_result(ok, message)
    pause()


def _backup_now():
    path = backup_service.backup_database()
    print_result(path is not None, f"Backup created: {path}" if path else
                 "Backup failed. See logs/system.log for details.")
    pause()


def _restore_backup():
    print_banner("RESTORE DATABASE")
    backups = backup_service.list_backups()
    if not backups:
        print_result(False, "No backup files were found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask_valid("Select a backup number: ",
                       lambda v: (v.isdigit() and 1 <= int(v) <= len(backups),
                                  "Please enter a valid backup number."))
    if not confirm("This will overwrite the current database. Continue"):
        print("  Restore cancelled.")
        pause()
        return
    ok, message = backup_service.restore_database(backups[int(choice) - 1])
    print_result(ok, message)
    pause()
