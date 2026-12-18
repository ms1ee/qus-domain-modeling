"""Administrator submenus: user, book, circulation, statistics, data, backup and logs."""

from config.settings import FILE_PATHS, LIBRARY_RULES
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.console import ask, confirm, print_table, print_title, run_menu, show_result
from ui.views import book_status_flow, print_book_table, print_history, search_books_flow
from utils.backup import backup_manager
from utils.chart_generator import chart_generator
from utils.logger import LOG_FILE
from utils.validators import validator, clean_text


def _require_admin():
    if auth_service.is_admin():
        return True
    show_result(False, "Administrator privileges are required for this function.")
    return False


def _yes_no(value):
    return (clean_text(value).lower() in ("y", "n", "yes", "no"), "Please enter y or n.")


def _is_yes(value):
    return clean_text(value).lower() in ("y", "yes")


def _clean_path(value):
    return clean_text(value).strip('"').strip("'")


# ============================================================ user management
def create_user_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is not None:
        show_result(False, f"Student ID '{sid}' already exists.")
        return
    name = ask("Name", validator.validate_name)
    password = ask("Initial password (6-32 characters)", validator.validate_password, secret=True)
    tel = ask("Contact (optional)", validator.validate_tel, allow_empty=True)
    is_admin = _is_yes(ask("Grant administrator role? (y/n)", _yes_no))
    ok, message = user_service.create_user(sid, name, password, is_admin=is_admin, tel=tel or None)
    show_result(ok, message)


def list_users_flow():
    users = user_service.get_all_users()
    print_title(f"All users ({len(users)})")
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [(u["StudentId"], u["Name"], "Administrator" if u["IsAdmin"] == 1 else "Regular",
          u["tel"], u["CreateTime"]) for u in users],
    )


def view_user_flow():
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"No user with student ID '{sid}'.")
        return
    print_title(f"User details: {sid}")
    print(f"  Name     : {user['Name']}")
    print(f"  Role     : {'Administrator' if user['IsAdmin'] == 1 else 'Regular user'}")
    print(f"  Contact  : {user['tel'] or '-'}")
    print(f"  Created  : {user['CreateTime']}")
    print(f"  Updated  : {user['UpdateTime']}")


def update_user_flow():
    sid = ask("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"No user with student ID '{sid}'.")
        return
    print(f"  Current name: {user['Name']}   contact: {user['tel'] or '-'}")
    name = ask("New name (blank = keep)", validator.validate_name, allow_empty=True) or None
    password = ask("New password (blank = keep)", validator.validate_password,
                   allow_empty=True, secret=True) or None
    tel = ask("New contact (blank = keep)", validator.validate_tel, allow_empty=True) or None
    if name is None and password is None and tel is None:
        show_result(False, "No changes were entered.")
        return
    ok, message = user_service.update_user(sid, name=name, password=password, tel=tel)
    show_result(ok, message)


def delete_user_flow():
    sid = ask("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"No user with student ID '{sid}'.")
        return
    print(f"  About to delete: {user['StudentId']} ({user['Name']})")
    if not confirm("Deleting a user cannot be undone."):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    show_result(ok, message)


def change_role_flow():
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, f"No user with student ID '{sid}'.")
        return
    current = "Administrator" if user["IsAdmin"] == 1 else "Regular user"
    print(f"  Current role: {current}")
    choice = ask("New role: 1 = Regular user, 2 = Administrator",
                 lambda v: (v in ("1", "2"), "Please enter 1 or 2."))
    ok, message = user_service.set_admin_flag(sid, choice == "2")
    show_result(ok, message)


def run_user_management():
    if not _require_admin():
        return
    items = [
        ("1", "ad", "Create user account", create_user_flow),
        ("2", "ls", "List all users", list_users_flow),
        ("3", "vw", "View user details", view_user_flow),
        ("4", "ud", "Update user information", update_user_flow),
        ("5", "dl", "Delete user account", delete_user_flow),
        ("6", "rl", "Change user role (permission settings)", change_role_flow),
    ]
    run_menu("User Management", items)


# ============================================================== book management
def add_book_flow():
    title = ask("Book title (1-30 characters)", validator.validate_book_title)
    book_id = ask("Book ID (unique, letters/digits/hyphen, max 30)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        show_result(False, f"Book ID '{book_id}' already exists.")
        return
    author = ask("Author (1-20 characters)", validator.validate_author)
    category = ask("Category (optional, max 10)", validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional, max 30)", validator.validate_publisher, allow_empty=True)
    publish_time = ask("Publication date YYYY-MM-DD (optional)",
                       validator.validate_optional_date, allow_empty=True)
    stock = ask("Stock quantity (whole number, 0 or more)", validator.validate_stock)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None,
        publish_time or None, int(stock),
    )
    show_result(ok, message)


def update_book_flow():
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, f"Book ID '{book_id}' was not found.")
        return
    print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    print("  Leave a field blank to keep its current value.")
    changes = {}
    title = ask("New title", validator.validate_book_title, allow_empty=True)
    if title:
        changes["book_name"] = title
    author = ask("New author", validator.validate_author, allow_empty=True)
    if author:
        changes["auth"] = author
    category = ask("New category", validator.validate_category, allow_empty=True)
    if category:
        changes["category"] = category
    publisher = ask("New publisher", validator.validate_publisher, allow_empty=True)
    if publisher:
        changes["publisher"] = publisher
    publish_time = ask("New publication date YYYY-MM-DD", validator.validate_optional_date,
                       allow_empty=True)
    if publish_time:
        changes["publish_time"] = publish_time
    stock = ask("New stock quantity", validator.validate_stock, allow_empty=True)
    if stock:
        changes["num_storage"] = stock
    if not changes:
        show_result(False, "No changes were entered.")
        return
    ok, message = book_service.update_book(book_id, **changes)
    show_result(ok, message)


def delete_book_flow():
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, f"Book ID '{book_id}' was not found.")
        return
    print(f"  About to delete: '{book['BookName']}' (ID {book['BookId']})")
    if not confirm("Deleting a book removes its record permanently."):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)


def list_books_flow():
    books = book_service.get_all_books()
    print_title(f"All books ({len(books)})")
    print_book_table(books)


def import_books_flow():
    path = _clean_path(ask("Path to a JSON or CSV book file"))
    ok, message = data_service.import_books(path)
    show_result(ok, message)


def export_books_json_flow():
    ok, message = data_service.export_books_json()
    show_result(ok, message)


def export_books_csv_flow():
    ok, message = data_service.export_books_csv()
    show_result(ok, message)


def run_book_management():
    if not _require_admin():
        return
    items = [
        ("1", "ad", "Add a book", add_book_flow),
        ("2", "ud", "Update book information", update_book_flow),
        ("3", "dl", "Delete a book", delete_book_flow),
        ("4", "se", "Search books", search_books_flow),
        ("5", "ss", "Book status and circulation", lambda: book_status_flow(is_admin=True)),
        ("6", "ls", "List all books", list_books_flow),
        ("7", "im", "Import books (JSON/CSV)", import_books_flow),
        ("8", "ej", "Export books (JSON)", export_books_json_flow),
        ("9", "ec", "Export books (CSV)", export_books_csv_flow),
    ]
    run_menu("Book Management", items)


# ========================================================= circulation management
def show_active_loans_flow():
    loans = statistics_service.get_active_loans()
    print_title(f"Active loans ({len(loans)})")
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed On", "Due", "Status"],
        [(l["StudentId"], l["Name"], l["BookId"], l["BookName"], l["BorrowTime"],
          l["due_date"], "OVERDUE" if l["overdue"] else "On time") for l in loans],
    )


def show_queues_flow():
    queues = statistics_service.get_reservation_queues()
    print_title(f"Reservation queues ({len(queues)} entr(ies))")
    print_table(
        ["Book ID", "Title", "Queue No.", "Student ID", "Name"],
        [(q["BookId"], q["BookName"], q["BookingState"], q["StudentId"], q["Name"])
         for q in queues],
    )


def admin_cancel_reservation_flow():
    sid = ask("Student ID", validator.validate_student_id)
    bid = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, bid, enforce_identity=False)
    show_result(ok, message)


def view_user_history_flow():
    sid = ask("Student ID", validator.validate_student_id)
    print_history(borrow_service.get_user_history(sid))


def run_circulation_management():
    if not _require_admin():
        return
    items = [
        ("1", "al", "Active loans and due dates", show_active_loans_flow),
        ("2", "rq", "Reservation queues", show_queues_flow),
        ("3", "cr", "Cancel a user's reservation", admin_cancel_reservation_flow),
        ("4", "uh", "View a user's circulation history", view_user_history_flow),
    ]
    run_menu("Circulation Management", items)


# ================================================================ statistics
def show_overview_flow():
    o = statistics_service.get_overview()
    print_title("System Statistics")
    print(f"  Total book titles      : {o['total_titles']}")
    print(f"  Total copies           : {o['total_copies']}")
    print(f"  Copies available       : {o['available_copies']}")
    print(f"  Total registered users : {o['total_users']}")
    print(f"  Current loans          : {o['active_loans']}")
    print(f"  Current reservations   : {o['active_reservations']}")


def show_low_stock_flow():
    threshold = LIBRARY_RULES["low_stock_threshold"]
    rows = statistics_service.get_low_stock_books()
    print_title(f"Books with stock below {threshold}")
    print_table(["Book ID", "Title", "Current Stock"],
                [(r["BookId"], r["BookName"], r["NumStorage"]) for r in rows])


def show_frequency_flow():
    rows = statistics_service.get_circulation_frequency()
    print_title("Circulation frequency (highest first)")
    print_table(["Rank", "Book ID", "Title", "Circulations"],
                [(i, r["BookId"], r["BookName"], r["times"]) for i, r in enumerate(rows, 1)])


def generate_charts_flow():
    paths = chart_generator.generate_all_charts()
    if not paths:
        show_result(False, "No charts were generated (no data, or matplotlib is not installed).")
        return
    for path in paths:
        print(f"  saved: {path}")
    show_result(True, f"{len(paths)} chart(s) saved to {FILE_PATHS['charts_dir']}")


def run_statistics_menu():
    if not _require_admin():
        return
    items = [
        ("1", "ov", "Overview totals", show_overview_flow),
        ("2", "lo", "Low-stock books", show_low_stock_flow),
        ("3", "cf", "Circulation frequency", show_frequency_flow),
        ("4", "ch", "Generate statistical charts (PNG)", generate_charts_flow),
    ]
    run_menu("System Statistics", items)


# ================================================================ data & backup
def import_users_flow():
    path = _clean_path(ask("Path to a JSON or CSV user file"))
    ok, message = data_service.import_users(path)
    show_result(ok, message)


def export_users_flow():
    ok, message = data_service.export_users_csv()
    show_result(ok, message)


def run_data_menu():
    if not _require_admin():
        return
    items = [
        ("1", "iu", "Import users (JSON/CSV)", import_users_flow),
        ("2", "ib", "Import books (JSON/CSV)", import_books_flow),
        ("3", "eu", "Export users (CSV)", export_users_flow),
        ("4", "eb", "Export books (JSON)", export_books_json_flow),
        ("5", "ec", "Export books (CSV)", export_books_csv_flow),
    ]
    run_menu("Data Import / Export", items)


def create_backup_flow():
    path = backup_manager.create_backup()
    if path:
        show_result(True, f"Backup created: {path}")
    else:
        show_result(False, "Backup failed. See logs/system.log for details.")


def list_backups_flow():
    backups = backup_manager.list_backups()
    print_title(f"Backups in {FILE_PATHS['backup_dir']} ({len(backups)})")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    if not backups:
        print("  (no backups found)")


def restore_backup_flow():
    backups = backup_manager.list_backups()
    list_backups_flow()
    entry = _clean_path(ask("Enter a backup number from the list or a file path"))
    if entry.isdigit() and backups and 1 <= int(entry) <= len(backups):
        path = backups[int(entry) - 1]
    else:
        path = entry
    if not confirm("Restoring replaces the current database (a safety copy is made first)."):
        show_result(False, "Restore cancelled.")
        return
    ok = backup_manager.restore_backup(path)
    show_result(ok, "Database restored successfully." if ok
                else "Restore failed. The database was not changed.")


def run_backup_menu():
    if not _require_admin():
        return
    items = [
        ("1", "cb", "Create backup now", create_backup_flow),
        ("2", "lb", "List backups", list_backups_flow),
        ("3", "rb", "Restore from backup", restore_backup_flow),
    ]
    run_menu("Backup and Recovery", items)


def show_system_logs():
    if not _require_admin():
        return
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-30:]
    except FileNotFoundError:
        show_result(False, "The log file does not exist yet.")
        return
    except PermissionError:
        show_result(False, "Permission denied when reading the log file.")
        return
    except OSError as exc:
        show_result(False, f"Unable to read the log file: {exc}")
        return
    print_title("Last 30 log entries")
    for line in lines:
        print(line.rstrip())
