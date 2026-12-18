"""Menu action handlers. Each function performs one user-facing operation."""

from cli.console import (
    ask,
    confirm,
    print_header,
    print_message,
    print_table,
    require_login,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("tel", "Contact"), ("CreateTime", "Created")]
BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Publish date"),
                ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]
LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("StudentId", "Student ID"),
                ("Name", "Borrower"), ("BorrowTime", "Borrowed on"), ("DueDate", "Due date"),
                ("Status", "Status")]


# ----- helpers -----------------------------------------------------------------

def _with_role(rows):
    for row in rows:
        row["Role"] = "Administrator" if int(row.get("IsAdmin") or 0) == 1 else "Regular"
    return rows


def _student_for_action():
    """Administrators enter any student ID; regular users act only on their own account."""
    if auth_service.is_admin():
        return ask("Student ID", validator.validate_student_id)
    return auth_service.current_user["StudentId"]


def _print_circulation(data):
    print("\n-- Currently borrowed --")
    print_table(data["current"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed on"), ("DueDate", "Due date"),
                                  ("Status", "Status")])
    print("\n-- Reservation queue --")
    reservations = [{**row, "QueueNumber": row["BookingState"]} for row in data["reservations"]]
    print_table(reservations, [("BookId", "Book ID"), ("BookName", "Title"),
                               ("QueueNumber", "Queue #"), ("BorrowTime", "Reserved on")])
    print("\n-- History (returned) --")
    print_table(data["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed on"), ("ReturnTime", "Returned on")])


def _collect_registration():
    """Prompt for the registration fields. Returns a tuple or None if passwords differ."""
    sid = ask("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = ask("Name (max 20 characters)", validator.validate_name)
    password = ask("Password (6-40 characters)", validator.validate_password, secret=True)
    confirm_password = ask("Confirm password", secret=True)
    if password != confirm_password:
        return None
    tel = ask("Contact (phone or email, optional)", validator.validate_tel, optional=True)
    return sid, name, password, tel


# ----- public actions ----------------------------------------------------------

def register_action():
    print_header("USER REGISTRATION")
    data = _collect_registration()
    if data is None:
        print_message(False, "Passwords do not match. Registration cancelled.")
        return None
    sid, name, password, tel = data
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print_message(ok, message)
    return None


@require_login()
def borrow_action():
    print_header("BORROW BOOK")
    sid = _student_for_action()
    bid = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, bid)
    print_message(ok, message)


@require_login()
def return_action():
    print_header("RETURN BOOK")
    sid = _student_for_action()
    bid = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    print_message(ok, message)


@require_login()
def reserve_action():
    print_header("RESERVE BOOK")
    sid = _student_for_action()
    bid = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, bid)
    print_message(ok, message)


@require_login()
def search_books_action():
    print_header("SEARCH BOOKS")
    print("  1) Title (fuzzy match)")
    print("  2) Author (exact)")
    print("  3) Category (exact)")
    print("  4) Book ID (exact)")
    print("  5) Publisher (exact)")
    fields = {"1": "title", "2": "author", "3": "category", "4": "book_id", "5": "publisher"}
    choice = ask("Search by (1-5)", lambda v: (v in fields, "Please choose a number from 1 to 5."))
    keyword = ask("Keyword")
    results = book_service.search_books(**{fields[choice]: keyword})
    print_table(results, BOOK_COLUMNS)


@require_login()
def my_history_action():
    print_header("CIRCULATION HISTORY")
    sid = _student_for_action()
    data = borrow_service.get_user_circulation(sid)
    if data is None:
        print_message(False, f"Student ID {sid} is not registered.")
        return
    _print_circulation(data)


@require_login()
def book_status_action():
    print_header("BOOK STATUS")
    bid = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print_message(False, f"Book ID {bid} does not exist.")
        return
    book = status["book"]
    print(f"Title      : {book['BookName']}")
    print(f"Book ID    : {book['BookId']}")
    print(f"Author     : {book['Auth']}")
    print(f"Category   : {book['Category'] or '-'}")
    print(f"Publisher  : {book['Publisher'] or '-'}")
    print(f"Published  : {book['PublishTime'] or '-'}")
    print(f"Stock      : {book['NumStorage']}   Available: {book['NumCanBorrow']}   "
          f"Reserved: {book['NumBookinged']}")
    print(f"Total borrow events: {status['total_borrows']}")
    print("\n-- Active loans --")
    print_table(status["active_loans"], [("StudentId", "Student ID"), ("Name", "Borrower"),
                                         ("BorrowTime", "Borrowed on")])
    print("\n-- Reservation queue --")
    print_table(status["reservations"], [("QueueNumber", "Queue #"), ("StudentId", "Student ID"),
                                         ("Name", "Name")])


# ----- user management (administrator) ----------------------------------------

@require_login(admin=True)
def add_user_action():
    print_header("ADD USER")
    data = _collect_registration()
    if data is None:
        print_message(False, "Passwords do not match. User not created.")
        return
    sid, name, password, tel = data
    ok, message = user_service.register_user(sid, name, password, tel or None)
    if ok and confirm("Grant administrator privilege to this user?"):
        _, privilege_message = user_service.set_privilege(sid, True)
        message += " " + privilege_message
    print_message(ok, message)


@require_login(admin=True)
def update_user_action():
    print_header("UPDATE USER")
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_message(False, "User not found.")
        return
    print(f"Current: name={user['Name']}, contact={user['tel'] or '-'}, "
          f"role={'Administrator' if int(user['IsAdmin'] or 0) else 'Regular'}")
    name = ask("New name (blank to keep)", validator.validate_name, optional=True)
    password = ask("New password (blank to keep)", validator.validate_password, optional=True, secret=True)
    tel = ask("New contact (blank to keep)", validator.validate_tel, optional=True)
    ok, message = user_service.update_user(sid, name or None, password or None, tel or None)
    print_message(ok, message)


@require_login(admin=True)
def delete_user_action():
    print_header("DELETE USER")
    sid = ask("Student ID", validator.validate_student_id)
    if sid == auth_service.current_student_id():
        print_message(False, "You cannot delete the account you are logged in with.")
        return
    if user_service.get_user_by_id(sid) is None:
        print_message(False, "User not found.")
        return
    if not confirm(f"Are you sure you want to permanently delete user {sid}?"):
        print("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    print_message(ok, message)


@require_login(admin=True)
def list_users_action():
    print_header("ALL USERS")
    print_table(_with_role(user_service.get_all_users()), USER_COLUMNS)


@require_login(admin=True)
def view_user_action():
    print_header("USER DETAILS")
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_message(False, "User not found.")
        return
    print(f"Student ID : {user['StudentId']}")
    print(f"Name       : {user['Name']}")
    print(f"Role       : {'Administrator' if int(user['IsAdmin'] or 0) else 'Regular user'}")
    print(f"Contact    : {user['tel'] or '-'}")
    print(f"Created    : {user['CreateTime']}")
    print(f"Updated    : {user['UpdateTime']}")
    circulation = borrow_service.get_user_circulation(sid)
    if circulation:
        print(f"Currently borrowed: {len(circulation['current'])}  "
              f"Reservations: {len(circulation['reservations'])}")


@require_login(admin=True)
def change_privilege_action():
    print_header("CHANGE PRIVILEGE")
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_message(False, "User not found.")
        return
    current = "Administrator" if int(user["IsAdmin"] or 0) else "Regular user"
    print(f"Current role: {current}")
    new_value = ask("New role (1 = administrator, 0 = regular user)",
                    lambda v: (v in ("0", "1"), "Please enter 0 or 1."))
    if not confirm(f"Change role of {sid} to {'administrator' if new_value == '1' else 'regular user'}?"):
        print("Change cancelled.")
        return
    ok, message = user_service.set_privilege(sid, new_value == "1")
    print_message(ok, message)


# ----- book management (administrator) ------------------------------------------

@require_login(admin=True)
def add_book_action():
    print_header("ADD BOOK")
    title = ask("Title (max 30 characters)", validator.validate_book_title)
    bid = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    author = ask("Author (max 20 characters)", validator.validate_author)
    category = ask("Category (optional, max 10)", validator.validate_category, optional=True)
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, optional=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date, optional=True)
    stock = ask("Stock quantity (blank = 0)", validator.validate_non_negative_int, optional=True)
    ok, message = book_service.add_book(title, bid, author, category or None, publisher or None,
                                        publish_time or None, stock or 0)
    print_message(ok, message)


@require_login(admin=True)
def update_book_action():
    print_header("UPDATE BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_message(False, "Book not found.")
        return
    print(f"Current: title={book['BookName']}, author={book['Auth']}, category={book['Category'] or '-'}, "
          f"publisher={book['Publisher'] or '-'}, published={book['PublishTime'] or '-'}, "
          f"stock={book['NumStorage']}")
    updates = {}
    value = ask("New title (blank to keep)", validator.validate_book_title, optional=True)
    if value:
        updates["book_name"] = value
    value = ask("New author (blank to keep)", validator.validate_author, optional=True)
    if value:
        updates["auth"] = value
    value = ask("New category (blank to keep)", validator.validate_category, optional=True)
    if value:
        updates["category"] = value
    value = ask("New publisher (blank to keep)", validator.validate_publisher, optional=True)
    if value:
        updates["publisher"] = value
    value = ask("New publication date (blank to keep)", validator.validate_optional_date, optional=True)
    if value:
        updates["publish_time"] = value
    value = ask("New stock quantity (blank to keep)", validator.validate_non_negative_int, optional=True)
    if value:
        updates["num_storage"] = value
    ok, message = book_service.update_book(bid, updates)
    print_message(ok, message)


@require_login(admin=True)
def delete_book_action():
    print_header("DELETE BOOK")
    bid = ask("Book ID", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_message(False, "Book not found.")
        return
    print(f"Book to delete: '{book['BookName']}' by {book['Auth']} (ID {bid})")
    if not confirm("Are you sure you want to delete this book?"):
        print("Deletion cancelled.")
        return
    ok, message = book_service.delete_book(bid)
    print_message(ok, message)


# ----- circulation management (administrator) -----------------------------------

@require_login(admin=True)
def list_active_loans_action():
    print_header("ACTIVE LOANS")
    loans = borrow_service.list_active_loans()
    print_table(loans, LOAN_COLUMNS)
    overdue = sum(1 for loan in loans if loan["Overdue"])
    print(f"Overdue items: {overdue}")


# ----- statistics (administrator) ------------------------------------------------

@require_login(admin=True)
def overview_action():
    print_header("SYSTEM OVERVIEW")
    overview = statistics_service.get_overview()
    if not overview:
        print_message(False, "Statistics are unavailable.")
        return
    print(f"Total books          : {overview['total_books']}")
    print(f"Total users          : {overview['total_users']}")
    print(f"Total copies         : {overview['total_copies']}")
    print(f"Available copies     : {overview['available_copies']}")
    print(f"Current loans        : {overview['active_loans']}")
    print(f"Current reservations : {overview['reservations']}")


@require_login(admin=True)
def low_stock_action():
    print_header("INSUFFICIENT STOCK (less than 5 copies)")
    print_table(statistics_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Stock")])


@require_login(admin=True)
def frequency_action():
    print_header("CIRCULATION FREQUENCY")
    print_table(statistics_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times borrowed")])


@require_login(admin=True)
def charts_action():
    print_header("GENERATE CHARTS")
    paths = statistics_service.generate_charts()
    if paths:
        for path in paths:
            print_message(True, f"Chart saved: {path}")
    else:
        print_message(False, "No charts were generated (no data or a write error occurred).")
    removed = chart_generator.cleanup_old_charts(max_age_days=30)
    print(f"Removed {removed} chart file(s) older than 30 days.")


# ----- data management (administrator) -------------------------------------------

@require_login(admin=True)
def backup_action():
    print_header("DATABASE BACKUP")
    path = data_service.backup_database()
    if path:
        print_message(True, f"Backup created: {path}")
    else:
        print_message(False, "Backup failed. See logs/system.log for details.")


@require_login(admin=True)
def restore_action():
    print_header("DATABASE RESTORE")
    backups = data_service.list_backups()
    if backups:
        print("Available backups:")
        for path in backups[:10]:
            print(f"  {path}")
    path = ask("Backup file path to restore")
    if not confirm("Restoring replaces the current database. Continue?"):
        print("Restore cancelled.")
        return
    ok = data_service.restore_database(path)
    print_message(ok, "Database restored successfully." if ok
                  else "Restore failed. Check the file and see logs/system.log.")


@require_login(admin=True)
def export_users_action():
    print_header("EXPORT USERS")
    path = ask("Output file (.csv or .json, blank for default)", optional=True)
    ok, message = data_service.export_users(path or None)
    print_message(ok, message)


@require_login(admin=True)
def export_books_action():
    print_header("EXPORT BOOKS")
    path = ask("Output file (.json or .csv, blank for default)", optional=True)
    ok, message = data_service.export_books(path or None)
    print_message(ok, message)


@require_login(admin=True)
def import_users_action():
    print_header("IMPORT USERS")
    path = ask("Input file (.json or .csv)", validator.validate_file_path)
    ok, message = data_service.import_users(path)
    print_message(ok, message)


@require_login(admin=True)
def import_books_action():
    print_header("IMPORT BOOKS")
    path = ask("Input file (.json or .csv)", validator.validate_file_path)
    ok, message = data_service.import_books(path)
    print_message(ok, message)
