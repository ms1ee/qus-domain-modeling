"""Multi-level command-line menus.

Levels: main menu -> administrator / regular user menu -> function menus -> actions.
"""
from config.database_mode import db_mode_manager
from config.settings import (FILE_PATHS, LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN,
                             MAX_BORROW_REGULAR, MAX_COPIES_PER_USER)
from cli.console import (BackRequested, ask, back_safe, confirm, pause, print_error,
                         print_header, print_info, print_success, read_choice, run_section)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_error
from utils.validators import validator

# ---------------------------------------------------------------- table layouts
BOOK_COLUMNS = [("Book ID", "BookId", 16), ("Title", "BookName", 30), ("Author", "Auth", 14),
                ("Category", "Category", 11), ("Publisher", "Publisher", 18),
                ("Stock", "NumStorage", 7), ("Avail", "NumCanBorrow", 7), ("Reserved", "NumBookinged", 9)]
USER_COLUMNS = [("Student ID", "StudentId", 16), ("Name", "Name", 16),
                ("Role", "Role", 15), ("Contact", "tel", 28)]
LOAN_COLUMNS = [("Student ID", "StudentId", 15), ("Book ID", "BookId", 16), ("Title", "BookName", 28),
                ("Borrowed", "BorrowTime", 12), ("Due", "DueDate", 12), ("Status", "Status", 10)]
HISTORY_COLUMNS = [("Book ID", "BookId", 16), ("Title", "BookName", 28), ("Borrowed", "BorrowTime", 12),
                   ("Returned", "ReturnTime", 12), ("Status", "Status", 10)]
RESERVATION_COLUMNS = [("Queue", "QueuePosition", 7), ("Book ID", "BookId", 16), ("Title", "BookName", 28),
                       ("Student ID", "StudentId", 15), ("Reserved on", "BorrowTime", 12)]
QUEUE_COLUMNS = [("Queue", "QueuePosition", 7), ("Student ID", "StudentId", 15), ("Name", "Name", 16)]
BOOK_LOAN_COLUMNS = [("Student ID", "StudentId", 15), ("Name", "Name", 16), ("Borrowed", "BorrowTime", 12)]
LOW_STOCK_COLUMNS = [("Book ID", "BookId", 16), ("Title", "BookName", 34), ("Stock", "NumStorage", 8)]
FREQUENCY_COLUMNS = [("Book ID", "BookId", 16), ("Title", "BookName", 34), ("Times borrowed", "Times", 15)]


def print_table(columns, rows):
    if not rows:
        print_info("No records found.")
        return
    header = "".join(f"{title:<{width}}" for title, _, width in columns)
    print(header)
    print("-" * len(header))
    for row in rows:
        cells = []
        for _, key, width in columns:
            value = row.get(key)
            text = "" if value is None else str(value)
            if len(text) >= width:
                text = text[: width - 2] + ".."
            cells.append(f"{text:<{width}}")
        print("".join(cells))
    print(f"Total: {len(rows)} record(s)")


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def _required(label):
    def check(value):
        if str(value).strip() == "":
            return False, f"{label} cannot be empty."
        return True, ""
    return check


def _ask_yes_no(prompt):
    answer = ask(prompt, check=lambda v: (v.lower() in ("y", "n", "yes", "no"), "Please answer y or n."))
    return answer.lower().startswith("y")


def _ask_optional_field(prompt, check):
    """Return None to keep the value, '' to clear it, or the new valid value."""
    while True:
        raw = ask(prompt, optional=True)
        if raw == "":
            return None
        if raw == "-":
            return ""
        ok, message = check(raw)
        if ok:
            return raw
        print_error(message)


def _ask_student_id(allow_self=False):
    current = auth_service.current_user
    if allow_self and current is not None:
        value = ask("Student ID (press Enter for your own)", check=validator.validate_student_id, optional=True)
        return value or current["StudentId"]
    return ask("Student ID", check=validator.validate_student_id)


def _section(permission, action):
    run_section(action, allowed=auth_service.has_permission(permission))


# ---------------------------------------------------------------- help texts
MAIN_OPTIONS = [("1", "l", "Login"), ("2", "r", "Register new account"), ("3", "s", "System information"),
                ("4", "x", "Help information"), ("5", "e", "Exit system")]
MAIN_HELP = ("Main menu: type a number or its shortcut key.\n"
             "  1/l login   2/r register   3/s system information   4/x help   5/e exit\n"
             "  h help   q quit the program at any menu.")
ADMIN_OPTIONS = [("1", "u", "User management"), ("2", "k", "Book management"),
                 ("3", "c", "Circulation management"), ("4", "t", "System statistics and charts"),
                 ("5", "x", "Data import/export and backup"),
                 ("6", "r", "Regular user functions (borrow/return/reserve/query)")]
ADMIN_HELP = ("Administrator menu: manage users, books, circulation, statistics and data.\n"
              "Option 6 opens the regular user functions. b logs out and returns to the main menu.")
FUNCTION_OPTIONS = [("1", "w", "Borrow a book"), ("2", "u", "Return a book"),
                    ("3", "v", "Reserve an out-of-stock book"), ("4", "c", "Cancel a reservation"),
                    ("5", "s", "Query: search books, status, my records")]
FUNCTION_HELP = (f"Borrow: up to {MAX_BORROW_REGULAR} books (administrators {MAX_BORROW_ADMIN}); "
                 f"max {MAX_COPIES_PER_USER} copies of the same title.\n"
                 f"Loan period is {LOAN_PERIOD_DAYS} days. Reservations join a queue for out-of-stock books.\n"
                 "Press Enter at the student ID prompt to use your own ID.")
QUERY_OPTIONS = [("1", "f", "Search books (multi-condition)"), ("2", "d", "Book status and circulation"),
                 ("3", "m", "My loans and circulation history"), ("4", "r", "My reservations")]
QUERY_HELP = ("Search: fill any of title (partial), author, category, book ID, publisher (exact). "
              "Leave a field empty to skip it.")
USER_MGMT_OPTIONS = [("1", "l", "List all users"), ("2", "a", "Add new user"),
                     ("3", "v", "View user details"), ("4", "e", "Edit user information"),
                     ("5", "d", "Delete user"), ("6", "p", "Change privilege level")]
USER_MGMT_HELP = "User management: CRUD operations on accounts and privilege levels (administrator/regular)."
BOOK_MGMT_OPTIONS = [("1", "a", "Add book"), ("2", "e", "Modify book"), ("3", "d", "Delete book"),
                     ("4", "s", "Search books"), ("5", "i", "Book details and status"),
                     ("6", "l", "List all books")]
BOOK_MGMT_HELP = ("Book management. Deleting a book is only allowed when it has no circulation records. "
                  "Modification keeps stock consistent with loans and reservations.")
CIRC_OPTIONS = [("1", "l", "List all active loans"), ("2", "o", "List overdue loans"),
                ("3", "r", "Process a return"), ("4", "w", "View reservation queues"),
                ("5", "n", "Borrow on behalf of a student")]
CIRC_HELP = "Circulation management: monitor loans, overdue items and reservation queues."
STAT_OPTIONS = [("1", "v", "Overview statistics (counts, low stock, frequency)"),
                ("2", "g", "Generate statistical charts (PNG)")]
STAT_HELP = "Statistics: low stock = fewer than 5 copies; charts are saved to data/charts."
DATA_OPTIONS = [("1", "u", "Export users to CSV"), ("2", "k", "Export books to JSON"),
                ("3", "i", "Import users (JSON or CSV)"), ("4", "m", "Import books (JSON or CSV)"),
                ("5", "p", "Backup database now"), ("6", "f", "Restore database from backup"),
                ("7", "l", "List backups"), ("8", "a", "Automatic backup status / start")]
DATA_HELP = ("Data management. Imports accept a .json file (a list of records or {\"records\": [...]}) "
             "or a .csv file with a header row.")
HELP_OPTIONS = [("1", "i", "Input format instructions"), ("2", "f", "Function descriptions"),
                ("3", "k", "Shortcut keys"), ("4", "p", "Role permissions")]
HELP_TEXTS = {
    "1": ("Input formats:\n"
          "  Student ID : 1-20 letters or digits, no spaces or symbols\n"
          "  Password   : 6-40 characters (stored as MD5 hash)\n"
          "  Name       : 1-20 characters; Chinese, English letters, single spaces\n"
          "  Contact    : phone number or e-mail address, up to 30 characters (optional)\n"
          "  Book ID    : 1-30 letters, digits, '-' or '_' (ISBN recommended)\n"
          "  Title      : 1-30 characters | Author: 1-20 | Category: 1-10 | Publisher: 1-30\n"
          "  Dates      : YYYY-MM-DD, real calendar dates only\n"
          "  Quantity   : non-negative whole number"),
    "2": ("Functions:\n"
          "  Borrow     : borrow one copy; checks stock, duplicate copies and borrowing limits\n"
          "  Return     : return a copy; reservation queue holders are notified\n"
          "  Reserve    : join the queue for an out-of-stock book\n"
          "  Query      : search books, view book status, personal history and reservations\n"
          "  Admin      : users, books, circulation, statistics/charts, import/export and backups"),
    "3": ("Shortcut keys (menus):\n"
          "  Number or letter shortcut selects an option (shown in brackets)\n"
          "  h  show help for the current menu\n"
          "  b  go back to the previous menu (logs out from the role menu)\n"
          "  q  quit the program\n"
          "  At text prompts type /back to cancel the current operation"),
    "4": ("Role permissions:\n"
          "  Regular user : borrow, return, reserve, query\n"
          "  Administrator: user management, book management, circulation management,\n"
          "                 system statistics, data export/import/backup, plus regular functions"),
}
HELP_OVERVIEW = "Help: choose a topic. Type b to return to the main menu."


# ---------------------------------------------------------------- main flow
def run():
    while True:
        try:
            choice = read_choice("MAIN MENU", MAIN_OPTIONS, MAIN_HELP)
            if choice == "1":
                login_flow()
            elif choice == "2":
                register_flow()
            elif choice == "3":
                system_info()
            elif choice == "4":
                help_menu()
            elif choice == "5":
                break
        except BackRequested:
            print_info("You are already at the main menu.")
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("main menu", repr(exc))
            print_error("An unexpected error occurred. The operation was cancelled.")
    print("\nGoodbye! The library system has been closed.")


@back_safe
def register_flow():
    print_header("USER REGISTRATION")
    print_info("Type /back at any prompt to cancel.")
    sid = ask("Student ID (1-20 letters or digits)", check=validator.validate_student_id)
    name = ask("Name", check=validator.validate_name)
    password = ask("Password (6-40 characters)", secret=True, check=validator.validate_password)
    confirm_password = ask("Confirm password", secret=True)
    if confirm_password != password:
        print_error("Passwords do not match. Registration cancelled.")
        return
    tel = ask("Contact phone or e-mail (optional)", check=validator.validate_tel, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    _report(ok, message)


@back_safe
def login_flow():
    print_header("USER LOGIN")
    print_info("Type /back at any prompt to return to the main menu.")
    sid = ask("Student ID", check=validator.validate_student_id)
    password = ask("Password", secret=True, check=_required("Password"))
    ok, message = auth_service.login(sid, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            functions_menu("REGULAR USER MENU")
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def system_info():
    print_header("SYSTEM INFORMATION")
    print(f"Database mode    : {db_mode_manager.current_mode or 'not selected'}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log directory    : {FILE_PATHS['log_dir']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Charts directory : {FILE_PATHS['charts_dir']}")
    print(f"Total books      : {statistics_service.count_books()}")
    print(f"Total users      : {statistics_service.count_users()}")
    print(f"Loan period      : {LOAN_PERIOD_DAYS} days")
    print(f"Borrow limits    : regular {MAX_BORROW_REGULAR}, administrator {MAX_BORROW_ADMIN}")
    print(f"Copies per user  : {MAX_COPIES_PER_USER}")
    pause()


def help_menu():
    while True:
        choice = read_choice("HELP", HELP_OPTIONS, HELP_OVERVIEW)
        print("\n" + HELP_TEXTS[choice])
        pause()


# ---------------------------------------------------------------- role menus
def functions_menu(title):
    while True:
        choice = read_choice(title, FUNCTION_OPTIONS, FUNCTION_HELP)
        if choice == "1":
            _section("borrow", borrow_flow)
        elif choice == "2":
            _section("return", return_flow)
        elif choice == "3":
            _section("reserve", reserve_flow)
        elif choice == "4":
            _section("reserve", cancel_flow)
        elif choice == "5":
            _section("query", query_menu)


def admin_menu():
    while True:
        choice = read_choice("ADMINISTRATOR MENU", ADMIN_OPTIONS, ADMIN_HELP)
        if choice == "1":
            _section("user_management", user_management_menu)
        elif choice == "2":
            _section("book_management", book_management_menu)
        elif choice == "3":
            _section("circulation_management", circulation_menu)
        elif choice == "4":
            _section("system_statistics", statistics_menu)
        elif choice == "5":
            _section("data_export", data_menu)
        elif choice == "6":
            _section("borrow", lambda: functions_menu("REGULAR FUNCTIONS (ADMINISTRATOR)"))


# ---------------------------------------------------------------- circulation functions
@back_safe
def borrow_flow():
    print_header("BORROW A BOOK")
    sid = _ask_student_id(allow_self=True)
    bid = ask("Book ID", check=validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, bid)
    _report(ok, message)


@back_safe
def return_flow():
    print_header("RETURN A BOOK")
    sid = _ask_student_id(allow_self=True)
    bid = ask("Book ID", check=validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    _report(ok, message)


@back_safe
def reserve_flow():
    print_header("RESERVE A BOOK")
    print_info("Reservations are accepted only for books that are currently out of stock.")
    sid = _ask_student_id(allow_self=True)
    bid = ask("Book ID", check=validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, bid)
    _report(ok, message)


@back_safe
def cancel_flow():
    print_header("CANCEL A RESERVATION")
    sid = _ask_student_id(allow_self=True)
    bid = ask("Book ID", check=validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, bid)
    _report(ok, message)


def query_menu():
    while True:
        choice = read_choice("QUERY MENU", QUERY_OPTIONS, QUERY_HELP)
        if choice == "1":
            search_books_flow()
        elif choice == "2":
            book_status_flow()
        elif choice == "3":
            my_records_flow()
        elif choice == "4":
            my_reservations_flow()


@back_safe
def search_books_flow():
    print_header("SEARCH BOOKS")
    print_info("Leave a field empty to skip it. All filled conditions must match.")
    title = ask("Title keyword (partial match)", optional=True)
    author = ask("Author (exact)", optional=True)
    category = ask("Category (exact)", optional=True)
    book_id = ask("Book ID (exact)", optional=True)
    publisher = ask("Publisher (exact)", optional=True)
    rows = book_service.search_books(title or None, author or None, category or None,
                                     book_id or None, publisher or None)
    print_table(BOOK_COLUMNS, rows)


@back_safe
def book_status_flow():
    print_header("BOOK STATUS")
    bid = ask("Book ID", check=validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print_error(f"Book {bid} not found.")
        return
    print_book_detail(status)


def print_book_detail(status):
    book = status["book"]
    print_header("BOOK DETAILS")
    fields = [("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"), ("Category", "Category"),
              ("Publisher", "Publisher"), ("Publication date", "PublishTime"),
              ("Total stock", "NumStorage"), ("Available now", "NumCanBorrow"),
              ("Reservations", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"{label:<20}: {value if value not in (None, '') else '-'}")
    print(f"{'Total loans (history)':<20}: {status['total_loans']}")
    print_header("CURRENTLY BORROWED BY")
    print_table(BOOK_LOAN_COLUMNS, status["loans"])
    print_header("RESERVATION QUEUE")
    print_table(QUEUE_COLUMNS, status["reservations"])
    pause()


@back_safe
def my_records_flow():
    print_header("MY LOANS AND HISTORY")
    sid = _ask_student_id(allow_self=True)
    print_header("CURRENT LOANS")
    print_table(LOAN_COLUMNS, borrow_service.get_active_loans(sid))
    print_header("RETURNED HISTORY")
    print_table(HISTORY_COLUMNS, borrow_service.get_returned_history(sid))
    pause()


@back_safe
def my_reservations_flow():
    print_header("MY RESERVATIONS")
    sid = _ask_student_id(allow_self=True)
    print_table(RESERVATION_COLUMNS, borrow_service.get_user_reservations(sid))
    pause()


# ---------------------------------------------------------------- user management
def user_management_menu():
    while True:
        choice = read_choice("USER MANAGEMENT", USER_MGMT_OPTIONS, USER_MGMT_HELP)
        if choice == "1":
            list_users()
        elif choice == "2":
            add_user_flow()
        elif choice == "3":
            view_user_flow()
        elif choice == "4":
            edit_user_flow()
        elif choice == "5":
            delete_user_flow()
        elif choice == "6":
            change_privilege_flow()


def _role_label(user):
    return "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular"


def list_users():
    rows = user_service.get_all_users()
    for row in rows:
        row["Role"] = _role_label(row)
    print_table(USER_COLUMNS, rows)


@back_safe
def add_user_flow():
    print_header("ADD NEW USER")
    sid = ask("Student ID", check=validator.validate_student_id)
    name = ask("Name", check=validator.validate_name)
    password = ask("Password (6-40 characters)", secret=True, check=validator.validate_password)
    tel = ask("Contact (optional)", check=validator.validate_tel, optional=True)
    make_admin = _ask_yes_no("Grant administrator privileges? (y/n)")
    ok, message = user_service.register_user(sid, name, password, tel or None)
    if ok and make_admin:
        _, admin_message = user_service.set_admin_flag(sid, True)
        message = f"{message} {admin_message}"
    _report(ok, message)


@back_safe
def view_user_flow():
    sid = ask("Student ID", check=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error(f"User {sid} not found.")
        return
    print_header("USER DETAILS")
    print(f"Student ID : {user['StudentId']}")
    print(f"Name       : {user['Name']}")
    print(f"Role       : {_role_label(user)}")
    print(f"Contact    : {user['tel'] or '-'}")
    print(f"Created    : {user['CreateTime']}")
    print(f"Updated    : {user['UpdateTime']}")


@back_safe
def edit_user_flow():
    print_header("EDIT USER")
    sid = ask("Student ID of the user", check=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error(f"User {sid} not found.")
        return
    print_info("Press Enter to keep the current value. Enter '-' to clear the contact.")
    name = ask(f"New name [{user['Name']}]", check=validator.validate_name, optional=True)
    password = ask("New password (Enter to keep)", secret=True, optional=True)
    if password and not validator.validate_password(password)[0]:
        print_error(validator.validate_password(password)[1])
        return
    tel_raw = ask(f"New contact [{user['tel'] or '-'}]", optional=True)
    tel = None
    if tel_raw == "-":
        tel = ""
    elif tel_raw:
        ok, message = validator.validate_tel(tel_raw)
        if not ok:
            print_error(message)
            return
        tel = tel_raw
    ok, message = user_service.update_user(sid, name=name or None, password=password or None, tel=tel)
    _report(ok, message)


@back_safe
def delete_user_flow():
    print_header("DELETE USER")
    sid = ask("Student ID of the user to delete", check=validator.validate_student_id)
    current = auth_service.current_user
    if current is not None and sid == current["StudentId"]:
        print_error("You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error(f"User {sid} not found.")
        return
    print(f"User: {user['StudentId']} ({user['Name']}, {_role_label(user)})")
    if not confirm(f"Delete user {sid}?"):
        print_info("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    _report(ok, message)


@back_safe
def change_privilege_flow():
    print_header("CHANGE PRIVILEGE LEVEL")
    sid = ask("Student ID of the user", check=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error(f"User {sid} not found.")
        return
    print(f"Current role: {_role_label(user)}")
    value = ask("New role: 1 = administrator, 0 = regular user",
                check=lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    current = auth_service.current_user
    if current is not None and sid == current["StudentId"] and value == "0":
        print_error("You cannot remove your own administrator privileges.")
        return
    if not confirm(f"Change role of {sid} to {'administrator' if value == '1' else 'regular user'}?"):
        print_info("Change cancelled.")
        return
    ok, message = user_service.set_admin_flag(sid, value == "1")
    _report(ok, message)


# ---------------------------------------------------------------- book management
def book_management_menu():
    while True:
        choice = read_choice("BOOK MANAGEMENT", BOOK_MGMT_OPTIONS, BOOK_MGMT_HELP)
        if choice == "1":
            add_book_flow()
        elif choice == "2":
            modify_book_flow()
        elif choice == "3":
            delete_book_flow()
        elif choice == "4":
            search_books_flow()
        elif choice == "5":
            book_status_flow()
        elif choice == "6":
            print_table(BOOK_COLUMNS, book_service.get_all_books())


@back_safe
def add_book_flow():
    print_header("ADD BOOK")
    title = ask("Book title (1-30 characters)", check=validator.validate_book_name)
    book_id = ask("Book ID (ISBN recommended)", check=validator.validate_book_id)
    author = ask("Author (1-20 characters)", check=validator.validate_author)
    category = ask("Category (optional, 1-10 characters)", check=validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, 1-30 characters)", check=validator.validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", check=validator.validate_date, optional=True)
    stock = ask("Stock quantity", check=validator.validate_quantity)
    ok, message = book_service.add_book(title, book_id, author, category or None, publisher or None,
                                        publish_time or None, int(stock))
    _report(ok, message)


@back_safe
def modify_book_flow():
    print_header("MODIFY BOOK")
    bid = ask("Book ID to modify", check=validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error(f"Book {bid} not found.")
        return
    print(f"Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    print_info("Press Enter to keep a value. Enter '-' to clear an optional field.")
    title = ask(f"Title [{book['BookName']}]", check=validator.validate_book_name, optional=True)
    author = ask(f"Author [{book['Auth']}]", check=validator.validate_author, optional=True)
    category = _ask_optional_field(f"Category [{book['Category'] or '-'}]", validator.validate_category)
    publisher = _ask_optional_field(f"Publisher [{book['Publisher'] or '-'}]", validator.validate_publisher)
    publish_time = _ask_optional_field(f"Publication date [{book['PublishTime'] or '-'}]",
                                       validator.validate_date)
    stock = ask(f"Stock quantity [{book['NumStorage']}]", check=validator.validate_quantity, optional=True)
    ok, message = book_service.update_book(
        bid,
        book_name=title or None,
        auth=author or None,
        category=category,
        publisher=publisher,
        publish_time=publish_time,
        num_storage=int(stock) if stock else None)
    _report(ok, message)


@back_safe
def delete_book_flow():
    print_header("DELETE BOOK")
    bid = ask("Book ID to delete", check=validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_error(f"Book {bid} not found.")
        return
    print(f"Book: '{book['BookName']}' by {book['Auth']} (stock {book['NumStorage']})")
    if not confirm(f"Delete book {bid}?"):
        print_info("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(bid)
    _report(ok, message)


# ---------------------------------------------------------------- circulation management
def circulation_menu():
    while True:
        choice = read_choice("CIRCULATION MANAGEMENT", CIRC_OPTIONS, CIRC_HELP)
        if choice == "1":
            print_table(LOAN_COLUMNS, borrow_service.get_all_active_loans())
        elif choice == "2":
            print_table(LOAN_COLUMNS, borrow_service.get_overdue_loans())
        elif choice == "3":
            _section_flow(return_flow)
        elif choice == "4":
            print_table(RESERVATION_COLUMNS, borrow_service.get_all_reservations())
        elif choice == "5":
            _section_flow(borrow_flow)


def _section_flow(flow):
    flow()


# ---------------------------------------------------------------- statistics
def statistics_menu():
    while True:
        choice = read_choice("SYSTEM STATISTICS", STAT_OPTIONS, STAT_HELP)
        if choice == "1":
            show_overview()
        elif choice == "2":
            generate_charts()


def show_overview():
    overview = statistics_service.get_overview()
    print_header("SYSTEM OVERVIEW")
    rows = [("Total books", overview["total_books"]),
            ("Total users", overview["total_users"]),
            ("Total copies", overview["total_copies"]),
            ("Available copies", overview["available_copies"]),
            ("Current loans", overview["active_loans"]),
            ("Overdue loans", overview["overdue_loans"]),
            ("Current reservations", overview["reservations"])]
    for label, value in rows:
        print(f"{label:<24}: {value}")
    print_header(f"BOOKS WITH INSUFFICIENT STOCK (fewer than 5 copies)")
    print_table(LOW_STOCK_COLUMNS, overview["low_stock"])
    print_header("CIRCULATION FREQUENCY (sorted, highest first)")
    print_table(FREQUENCY_COLUMNS, overview["frequency"])
    pause()


def generate_charts():
    overview = statistics_service.get_overview()
    category_rows = statistics_service.category_distribution()
    paths = chart_generator.generate_all_charts(overview, category_rows)
    if not paths:
        print_error("No charts were generated (no data, or matplotlib is not installed).")
        return
    print_success(f"{len(paths)} chart(s) saved as PNG:")
    for path in paths:
        print(f"  - {path}")


# ---------------------------------------------------------------- data management
def data_menu():
    while True:
        choice = read_choice("DATA IMPORT / EXPORT / BACKUP", DATA_OPTIONS, DATA_HELP)
        if choice == "1":
            export_users_flow()
        elif choice == "2":
            export_books_flow()
        elif choice == "3":
            import_flow(data_service.import_users, "users")
        elif choice == "4":
            import_flow(data_service.import_books, "books")
        elif choice == "5":
            backup_now_flow()
        elif choice == "6":
            restore_flow()
        elif choice == "7":
            list_backups_flow()
        elif choice == "8":
            auto_backup_flow()


@back_safe
def export_users_flow():
    path = ask("Output file path (Enter for default data/export/users_export.csv)", optional=True)
    ok, message = data_service.export_users_csv(path or None)
    _report(ok, message)


@back_safe
def export_books_flow():
    path = ask("Output file path (Enter for default data/export/books_export.json)", optional=True)
    ok, message = data_service.export_books_json(path or None)
    _report(ok, message)


@back_safe
def import_flow(importer, label):
    path = ask(f"Path to the {label} file (.json or .csv)", check=_required("File path"))
    ok, message = importer(path)
    _report(ok, message)


def backup_now_flow():
    path = backup_service.backup_database()
    if path:
        print_success(f"Backup created: {path}")
    else:
        print_error("Backup failed. See logs/system.log for details.")


@back_safe
def restore_flow():
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found in data/backup.")
        return
    list_backups_flow()
    choice = ask("Enter the backup number to restore", check=_required("Backup number"))
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print_error("Invalid backup number.")
        return
    target = backups[int(choice) - 1]
    if not confirm(f"Restoring replaces the current database with {target}."):
        print_info("Restore cancelled.")
        return
    ok = backup_service.restore_database(target)
    _report(ok, "Database restored successfully." if ok else "Restore failed. See logs/system.log.")


def list_backups_flow():
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found.")
        return
    print_header("BACKUP FILES")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")


def auto_backup_flow():
    if backup_service.is_periodic_running():
        print_info("Automatic periodic backup is already running.")
        return
    started = backup_service.start_periodic_backup()
    _report(started, "Automatic periodic backup started (daily)." if started
            else "Could not start automatic backup.")


def _ask_student_for_menu():
    return ask("Student ID", check=validator.validate_student_id)
