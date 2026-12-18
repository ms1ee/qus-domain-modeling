"""Interactive flows: collect input through the console and call the service layer."""
import os

from cli.console import (
    CancelInput,
    ask,
    ask_field,
    ask_password,
    ask_yes_no,
    pause,
    print_header,
    print_result,
    print_table,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"]
SEARCH_OPTIONS = [
    ("Title (fuzzy, partial match)", "title"),
    ("Author (exact)", "author"),
    ("Category (exact)", "category"),
    ("Book ID (exact)", "book_id"),
    ("Publisher (exact)", "publisher"),
]
UPDATE_OPTIONS = {
    "1": ("Title (1-30 characters)", "book_name", lambda v: validator.validate_text(v, "Title", 30), False),
    "2": ("Author (1-20 characters)", "auth", lambda v: validator.validate_text(v, "Author", 20), False),
    "3": ("Category (max 10, may be cleared)", "category", lambda v: validator.validate_text(v, "Category", 10, required=False), True),
    "4": ("Publisher (max 30, may be cleared)", "publisher", lambda v: validator.validate_text(v, "Publisher", 30, required=False), True),
    "5": ("Publication date YYYY-MM-DD (may be cleared)", "publish_time", validator.validate_date, True),
    "6": ("Stock quantity (copies owned)", "num_storage", validator.validate_stock, False),
}


def _me():
    return auth_service.current_user.student_id


def _ask_book_id():
    return ask_field("Book ID", validator.validate_book_id)


def _ask_student_id(label="Student ID"):
    return ask_field(label, validator.validate_student_id)


def _book_row(book):
    return [
        book.book_id,
        book.book_name,
        book.author,
        book.category or "-",
        book.publisher or "-",
        book.publish_time or "-",
        book.num_storage,
        book.num_can_borrow,
        book.num_booked,
    ]


def _show_book(book):
    print(f"  Book ID    : {book.book_id}")
    print(f"  Title      : {book.book_name}")
    print(f"  Author     : {book.author}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publish_time or '-'}")
    print(f"  Stock      : {book.num_storage} total, {book.num_can_borrow} available, {book.num_booked} reserved")


def _loan_row(record):
    due = str(record.due_date) if record.due_date else "-"
    return [record.student_id, record.book_id, record.book_name or "-", record.borrow_time or "-", due, record.status_text]


# ----- account and information -----------------------------------------------
def register_flow():
    print_header("New Account Registration")
    print("  Type /cancel at any prompt to abort.")
    try:
        sid = ask_field("Student ID (4-10 letters/digits)", validator.validate_student_id)
        if user_service.get_user_by_id(sid) is not None:
            print_result(False, f"Student ID '{sid}' is already registered.")
            return
        name = ask_field("Name (1-20 characters)", validator.validate_name)
        pwd = ask_password("Password (6-32 characters, no spaces)", confirm=True)
        tel = ask_field("Contact phone or e-mail", validator.validate_tel, optional=True)
        ok, msg = user_service.register_user(sid, name, pwd, tel or None)
        print_result(ok, msg)
    except CancelInput:
        print("  Registration cancelled.")


def system_info():
    print_header("System Information")
    print(f"  Database mode : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'CONNECTED' if db_manager.test_connection() else 'UNAVAILABLE'}")
    for table, columns in db_manager.describe_table_structure().items():
        count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        total = count[0]["c"] if count else 0
        print(f"\n  Table '{table}' ({total} rows)")
        print_table(
            ["Column", "Type", "Not Null", "Primary Key"],
            [[c["name"], c["type"] or "-", "yes" if c["notnull"] else "no", "yes" if c["pk"] else "no"] for c in columns],
        )
    print(f"\n  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Chart folder  : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']} ({len(data_service.list_backups())} backup(s))")
    pause()


# ----- circulation (regular user) --------------------------------------------
def _book_action(title, action, on_behalf=False):
    print_header(title)
    print("  Type /cancel at any prompt to abort.")
    try:
        sid = _ask_student_id("Student ID of the borrower") if on_behalf else _me()
        bid = _ask_book_id()
    except CancelInput:
        print("  Cancelled.")
        return
    ok, msg = action(sid, bid)
    print_result(ok, msg)


def borrow_flow():
    _book_action("Borrow a Book", borrow_service.borrow_book)


def return_flow():
    _book_action("Return a Book", borrow_service.return_book)


def reserve_flow():
    _book_action("Reserve a Book", borrow_service.reserve_book)


def cancel_reservation_flow():
    _book_action("Cancel a Reservation", borrow_service.cancel_reservation)


def history_flow():
    print_header("My Circulation History")
    history = borrow_service.get_user_history(_me())
    print("\n  Currently borrowed:")
    print_table(["Book ID", "Title", "Borrowed", "Due", "Status"], [_loan_row(r)[1:] for r in history["borrowed"]])
    print("\n  Reservations:")
    print_table(["Book ID", "Title", "Queue #"], [[r.book_id, r.book_name or "-", r.booking_state] for r in history["reserved"]])
    print("\n  Returned (past):")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[r.book_id, r.book_name or "-", r.borrow_time or "-", r.return_time or "-"] for r in history["returned"]],
    )
    pause()


# ----- query -------------------------------------------------------------------
def search_flow():
    print_header("Book Search")
    print("  Conditions are combined with AND. Type /cancel to abort.")
    filters = {}
    try:
        while True:
            for number, (label, _) in enumerate(SEARCH_OPTIONS, start=1):
                print(f"  {number}. {label}")
            choice = ask("Select search field (number): ")
            if not choice.isdigit() or not 1 <= int(choice) <= len(SEARCH_OPTIONS):
                print("  ! Invalid field choice.")
                continue
            field = SEARCH_OPTIONS[int(choice) - 1][1]
            keyword = ask_field(
                f"Keyword for {field}",
                lambda v: (len(v) <= 30, "Keyword must be 30 characters or fewer."),
            )
            filters[field] = keyword
            if not ask_yes_no("Add another condition?"):
                break
    except CancelInput:
        print("  Search cancelled.")
        return
    results = book_service.advanced_search(filters)
    print_table(BOOK_HEADERS, [_book_row(b) for b in results])
    print(f"  {len(results)} book(s) found.")
    pause()


def book_status_flow():
    print_header("Book Status")
    try:
        bid = _ask_book_id()
    except CancelInput:
        print("  Cancelled.")
        return
    status = book_service.get_book_status(bid)
    if status is None:
        print_result(False, f"Book '{bid}' was not found.")
        return
    _show_book(status["book"])
    print(f"  Total circulation records: {status['total_circulations']}")
    print("\n  Current borrowers:")
    print_table(
        ["Student ID", "Borrowed", "Due", "Status"],
        [[r.student_id, r.borrow_time or "-", str(r.due_date) if r.due_date else "-", r.status_text] for r in status["borrowers"]],
    )
    print("\n  Reservation queue:")
    print_table(
        ["Position", "Student ID", "Reserved On"],
        [[r.booking_state, r.student_id, r.borrow_time or "-"] for r in status["queue"]],
    )
    pause()


# ----- book management (administrator) -----------------------------------------
def add_book_flow():
    print_header("Add a New Book")
    print("  Type /cancel at any prompt to abort.")
    try:
        bid = ask_field("Book ID (ISBN recommended, max 30)", validator.validate_book_id)
        if book_service.get_book_by_id(bid) is not None:
            print_result(False, f"Book ID '{bid}' already exists. Use update to modify it.")
            return
        title = ask_field("Title (1-30 characters)", lambda v: validator.validate_text(v, "Title", 30))
        author = ask_field("Author (1-20 characters)", lambda v: validator.validate_text(v, "Author", 20))
        category = ask_field("Category (max 10)", lambda v: validator.validate_text(v, "Category", 10, required=False), optional=True)
        publisher = ask_field("Publisher (max 30)", lambda v: validator.validate_text(v, "Publisher", 30, required=False), optional=True)
        publish = ask_field("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
        stock = ask_field("Stock quantity (non-negative integer)", validator.validate_stock)
    except CancelInput:
        print("  Cancelled.")
        return
    ok, msg = book_service.add_book(title, bid, author, category or None, publisher or None, publish or None, int(stock))
    print_result(ok, msg)


def update_book_flow():
    print_header("Update Book")
    print("  Type /cancel at any prompt to abort.")
    try:
        bid = _ask_book_id()
        book = book_service.get_book_by_id(bid)
        if book is None:
            print_result(False, f"Book '{bid}' was not found.")
            return
        while True:
            print()
            _show_book(book)
            for key, (label, _, _, _) in UPDATE_OPTIONS.items():
                print(f"  {key}. {label}")
            print("  0. Finish")
            choice = ask("Select field to change: ")
            if choice == "0":
                break
            if choice not in UPDATE_OPTIONS:
                print("  ! Invalid choice.")
                continue
            label, field, check, optional = UPDATE_OPTIONS[choice]
            value = ask_field(f"New value for {label.split(' (')[0]}", check, optional=optional)
            ok, msg = book_service.update_book(bid, **{field: value})
            print_result(ok, msg)
            book = book_service.get_book_by_id(bid)
    except CancelInput:
        print("  Update cancelled.")


def delete_book_flow():
    print_header("Delete Book")
    try:
        bid = _ask_book_id()
    except CancelInput:
        print("  Cancelled.")
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        print_result(False, f"Book '{bid}' was not found.")
        return
    _show_book(book)
    if not ask_yes_no(f"Permanently delete '{book.book_name}' ({bid})?"):
        print("  Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    print_result(ok, msg)


def list_books_flow():
    print_header("All Books")
    print_table(BOOK_HEADERS, [_book_row(b) for b in book_service.get_all_books()])
    pause()


# ----- user management (administrator) -----------------------------------------
def list_users_flow():
    print_header("All Users")
    rows = [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"] for u in user_service.get_all_users()]
    print_table(["Student ID", "Name", "Role", "Contact", "Created"], rows)
    pause()


def view_user_flow():
    print_header("User Details")
    try:
        sid = _ask_student_id()
    except CancelInput:
        print("  Cancelled.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    loans = [r for r in borrow_service.get_active_loans() if r.student_id == user.student_id]
    print(f"  Active loans: {len(loans)}")
    pause()


def update_user_flow():
    print_header("Update User Profile")
    print("  Press Enter to keep the current value. Type /cancel to abort.")
    try:
        sid = _ask_student_id()
        if user_service.get_user_by_id(sid) is None:
            print_result(False, "User not found.")
            return
        name = ask_field("New name", validator.validate_name, optional=True)
        pwd = ask_password("New password", optional=True)
        tel = ask_field("New contact", validator.validate_tel, optional=True)
    except CancelInput:
        print("  Update cancelled.")
        return
    ok, msg = user_service.update_user(sid, name or None, pwd or None, tel or None)
    print_result(ok, msg)


def delete_user_flow():
    print_header("Delete User Account")
    try:
        sid = _ask_student_id()
    except CancelInput:
        print("  Cancelled.")
        return
    if sid == _me():
        print_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  About to delete {user.name} ({sid}, {user.role_name}).")
    if not ask_yes_no("Are you sure you want to delete this account?"):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print_result(ok, msg)


def set_role_flow():
    print_header("Change User Permission")
    try:
        sid = _ask_student_id()
    except CancelInput:
        print("  Cancelled.")
        return
    if sid == _me():
        print_result(False, "You cannot change your own permission level.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Current role: {user.role_name}")
    choice = ask("New role - 1: Administrator, 0: Regular User (Enter to cancel): ")
    if choice not in ("0", "1"):
        print("  Cancelled or invalid selection.")
        return
    if not ask_yes_no(f"Change {sid} to {'Administrator' if choice == '1' else 'Regular User'}?"):
        print("  Change cancelled.")
        return
    ok, msg = user_service.set_admin_flag(sid, choice == "1")
    print_result(ok, msg)


# ----- circulation management (administrator) ----------------------------------
def list_loans_flow():
    print_header("Active Loans")
    loans = borrow_service.get_active_loans()
    print_table(
        ["Student ID", "Book ID", "Title", "Borrowed", "Due", "Status"],
        [_loan_row(r) for r in loans],
    )
    print(f"  {len(loans)} active loan(s).")
    pause()


def admin_return_flow():
    _book_action("Return a Book on Behalf of a User", borrow_service.return_book, on_behalf=True)


# ----- statistics and charts ---------------------------------------------------
def summary_flow():
    print_header("System Statistics")
    s = stats_service.get_summary()
    print(f"  Total books         : {s['total_books']}")
    print(f"  Total users         : {s['total_users']}")
    print(f"  Active loans        : {s['active_loans']}")
    print(f"  Reservations queued : {s['reservations']}")
    print(f"  Copies in stock     : {s['total_copies']} ({s['copies_on_loan']} on loan)")
    print(f"\n  Low-stock books (fewer than {LOW_STOCK_THRESHOLD} available):")
    print_table(["Book ID", "Title", "Available"], [[r["BookId"], r["BookName"], r["Stock"]] for r in s["low_stock"]])
    print("\n  Circulation frequency (most circulated first):")
    print_table(["Book ID", "Title", "Circulations"], [[r["BookId"], r["BookName"], r["Times"]] for r in s["frequency"]])
    pause()


def charts_flow():
    print_header("Generate Statistical Charts")
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data, or the output folder is not writable).")
        return
    for path in paths:
        print_result(True, f"Saved {path}")
    pause()


# ----- data management (administrator) -----------------------------------------
def _ask_path(label):
    return ask(f"{label}: ").strip().strip('"').strip("'")


def export_users_flow():
    print_header("Export Users (CSV)")
    path = data_service.export_users_csv()
    print_result(bool(path), f"Exported to {path}" if path else "Export failed. See the log for details.")
    pause()


def export_books_flow():
    print_header("Export Books (JSON)")
    path = data_service.export_books_json()
    print_result(bool(path), f"Exported to {path}" if path else "Export failed. See the log for details.")
    pause()


def import_users_flow():
    print_header("Import Users (JSON or CSV)")
    path = _ask_path("Path to file")
    if not path:
        print("  Cancelled.")
        return
    ok, msg = data_service.import_users(path)
    print_result(ok, msg)
    pause()


def import_books_flow():
    print_header("Import Books (JSON or CSV)")
    path = _ask_path("Path to file")
    if not path:
        print("  Cancelled.")
        return
    ok, msg = data_service.import_books(path)
    print_result(ok, msg)
    pause()


def backup_flow():
    print_header("Back Up Database")
    path = data_service.backup_database()
    print_result(bool(path), f"Backup saved to {path}" if path else "Backup failed. See the log for details.")
    pause()


def restore_flow():
    print_header("Restore Database from Backup")
    backups = data_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        pause()
        return
    for number, path in enumerate(backups, start=1):
        print(f"  {number}. {os.path.basename(path)}")
    choice = ask("Select backup number (Enter to cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        print("  Cancelled or invalid selection.")
        return
    target = backups[int(choice) - 1]
    if not ask_yes_no("Restore from this backup? Current data will be replaced (a safety backup is made first)"):
        print("  Restore cancelled.")
        return
    ok = data_service.restore_database(target)
    print_result(ok, "Database restored successfully." if ok else "Restore failed. See the log for details.")
    pause()
