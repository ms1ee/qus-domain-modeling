"""Administrator menus: users, books, circulation, statistics, data, backup and logs."""
from cli.common import (
    BOOK_COLUMNS,
    Menu,
    ask,
    ask_new_password,
    ask_path,
    ask_valid,
    ask_yes_no,
    collect_fields,
    confirm,
    pause,
    print_header,
    print_table,
    report,
    require_admin,
    text_or_dash,
)
from cli.user_menu import print_book_details, run_user_menu, search_flow, show_book_status, show_records, status_flow
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.logger import read_recent_logs
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID", 14),
    ("Name", "Name", 14),
    ("Role", "Role", 6),
    ("tel", "Contact", 18),
    ("CreateTime", "Created", 19),
]
LOW_STOCK_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 30),
    ("NumStorage", "Stock", 6),
]
FREQUENCY_COLUMNS = [
    ("Rank", "Rank", 5),
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 30),
    ("Times", "Loans", 6),
]
ACTIVE_LOAN_COLUMNS = [
    ("StudentId", "Student ID", 12),
    ("Name", "Name", 12),
    ("BookId", "Book ID", 12),
    ("BookName", "Title", 24),
    ("BorrowTime", "Borrowed", 11),
    ("DueDate", "Due", 11),
    ("Status", "Status", 9),
]


def _user_rows(users):
    return [dict(user, Role="Admin" if user["IsAdmin"] == 1 else "User") for user in users]


def _current_id():
    return auth_service.current_user["StudentId"]


# ---------------------------------------------------------------- user management

@require_admin
def list_users_flow():
    print_header("ALL USERS")
    print_table(_user_rows(user_service.get_all_users()), USER_COLUMNS)


@require_admin
def add_user_flow():
    print_header("ADD USER")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print("  Operation cancelled.")
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        print("  Operation cancelled.")
        return
    password = ask_new_password()
    tel = ask_valid("Contact phone/email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        print("  Operation cancelled.")
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report(ok, message)
    if ok and ask_yes_no("Grant administrator rights to this user?"):
        ok, message = user_service.set_admin_flag(student_id, True)
        report(ok, message)


@require_admin
def update_user_flow():
    print_header("UPDATE USER")
    student_id = ask_valid("Student ID of the user", validator.validate_student_id)
    if student_id is None:
        print("  Operation cancelled.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    print(f"  Current name: {user['Name']}   Contact: {text_or_dash(user['tel'])}")
    name = ask_valid("New name (empty keeps current)", validator.validate_name, optional=True)
    if name is None:
        print("  Operation cancelled.")
        return
    password = None
    if ask_yes_no("Change the password?"):
        password = ask_new_password()
    tel = ask_valid("New contact (empty keeps current)", validator.validate_tel, optional=True)
    if tel is None:
        print("  Operation cancelled.")
        return
    ok, message = user_service.update_user(
        student_id, name=name or None, password=password, tel=tel or None
    )
    report(ok, message)


@require_admin
def delete_user_flow():
    print_header("DELETE USER")
    student_id = ask_valid("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        print("  Operation cancelled.")
        return
    if student_id == _current_id():
        report(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    if not confirm(f"Delete user {student_id} ({user['Name']}) and their circulation history?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    report(ok, message)


@require_admin
def set_permission_flow():
    print_header("SET USER PERMISSION")
    student_id = ask_valid("Student ID of the user", validator.validate_student_id)
    if student_id is None:
        print("  Operation cancelled.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return
    current_role = "Administrator" if user["IsAdmin"] == 1 else "Regular user"
    print(f"  Current role: {current_role}")
    make_admin = ask_yes_no("Grant administrator rights? (no = regular user)")
    if make_admin == (user["IsAdmin"] == 1):
        print("  No change needed.")
        return
    if not make_admin and student_id == _current_id():
        report(False, "You cannot remove your own administrator rights while logged in.")
        return
    ok, message = user_service.set_admin_flag(student_id, make_admin)
    report(ok, message)


@require_admin
def run_user_management():
    Menu("USER MANAGEMENT", [
        ("1", "l", "List all users", list_users_flow),
        ("2", "a", "Add user", add_user_flow),
        ("3", "u", "Update user", update_user_flow),
        ("4", "d", "Delete user", delete_user_flow),
        ("5", "p", "Set user permission", set_permission_flow),
    ]).run()


# ---------------------------------------------------------------- book management

@require_admin
def list_books_flow():
    print_header("ALL BOOKS")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


@require_admin
def add_book_flow():
    print_header("ADD BOOK")
    values = collect_fields([
        ("book_id", "Book ID (ISBN recommended)", validator.validate_book_id, False),
        ("book_name", "Title", validator.validate_book_name, False),
        ("auth", "Author", validator.validate_author, False),
        ("category", "Category (optional)", validator.validate_category, True),
        ("publisher", "Publisher (optional)", validator.validate_publisher, True),
        ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_date, True),
        ("stock", "Stock quantity", validator.validate_non_negative_int, False),
    ])
    if values is None:
        print("  Operation cancelled.")
        return
    ok, message = book_service.add_book(
        values["book_name"],
        values["book_id"],
        values["auth"],
        values["category"] or None,
        values["publisher"] or None,
        values["publish_time"] or None,
        values["stock"],
    )
    report(ok, message)


@require_admin
def update_book_flow():
    print_header("UPDATE BOOK")
    book_id = ask_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        print("  Operation cancelled.")
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "No book with that ID exists.")
        return
    print_book_details(book)
    print("  Leave a field empty to keep its current value.")
    values = collect_fields([
        ("book_name", "New title", validator.validate_book_name, True),
        ("auth", "New author", validator.validate_author, True),
        ("category", "New category", validator.validate_category, True),
        ("publisher", "New publisher", validator.validate_publisher, True),
        ("publish_time", "New publication date YYYY-MM-DD", validator.validate_date, True),
        ("stock", "New stock quantity", validator.validate_non_negative_int, True),
    ])
    if values is None:
        print("  Operation cancelled.")
        return
    ok, message = book_service.update_book(
        book_id,
        book_name=values["book_name"] or None,
        auth=values["auth"] or None,
        category=values["category"] or None,
        publisher=values["publisher"] or None,
        publish_time=values["publish_time"] or None,
        num_storage=values["stock"] or None,
    )
    report(ok, message)


@require_admin
def delete_book_flow():
    print_header("DELETE BOOK")
    book_id = ask_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        print("  Operation cancelled.")
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "No book with that ID exists.")
        return
    if not confirm(f"Delete book '{book['BookName']}' ({book_id})? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    report(ok, message)


@require_admin
def run_book_management():
    Menu("BOOK MANAGEMENT", [
        ("1", "l", "List all books", list_books_flow),
        ("2", "s", "Search books", search_flow),
        ("3", "a", "Add book", add_book_flow),
        ("4", "u", "Update book", update_book_flow),
        ("5", "d", "Delete book", delete_book_flow),
        ("6", "t", "Book status details", status_flow),
    ]).run()


# ---------------------------------------------------------------- circulation management

@require_admin
def list_active_loans_flow():
    print_header("ACTIVE LOANS")
    loans = statistics_service.get_active_loans()
    if loans is None:
        report(False, "Could not load active loans.")
        return
    print_table(loans, ACTIVE_LOAN_COLUMNS)


@require_admin
def view_user_records_flow():
    print_header("USER CIRCULATION RECORDS")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        print("  Operation cancelled.")
        return
    if user_service.get_user_by_id(student_id) is None:
        report(False, "User not found.")
        return
    show_records(student_id)
    pause()


@require_admin
def borrow_for_user_flow():
    print_header("BORROW BOOK FOR A USER")
    values = collect_fields([
        ("student_id", "Student ID", validator.validate_student_id, False),
        ("book_id", "Book ID", validator.validate_book_id, False),
    ])
    if values is None:
        print("  Operation cancelled.")
        return
    ok, message = borrow_service.borrow_book(values["student_id"], values["book_id"])
    report(ok, message)


@require_admin
def return_for_user_flow():
    print_header("RETURN BOOK FOR A USER")
    values = collect_fields([
        ("student_id", "Student ID", validator.validate_student_id, False),
        ("book_id", "Book ID", validator.validate_book_id, False),
    ])
    if values is None:
        print("  Operation cancelled.")
        return
    ok, message = borrow_service.return_book(values["student_id"], values["book_id"])
    report(ok, message)


@require_admin
def run_circulation_management():
    Menu("CIRCULATION MANAGEMENT", [
        ("1", "l", "List active loans", list_active_loans_flow),
        ("2", "v", "View a user's records", view_user_records_flow),
        ("3", "b", "Borrow book for a user", borrow_for_user_flow),
        ("4", "r", "Return book for a user", return_for_user_flow),
        ("5", "s", "Search books", search_flow),
    ]).run()


# ---------------------------------------------------------------- statistics

@require_admin
def statistics_flow():
    print_header("SYSTEM STATISTICS")
    summary = statistics_service.get_summary()
    if summary is None:
        report(False, "Could not load statistics.")
        pause()
        return
    print(f"  Total books      : {summary['total_books']}")
    print(f"  Total users      : {summary['total_users']}")
    print(f"  Current loans    : {summary['active_loans']}")
    print(f"  Reservations     : {summary['reservations']}")

    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(statistics_service.get_low_stock_books(LOW_STOCK_THRESHOLD), LOW_STOCK_COLUMNS)

    frequency = statistics_service.get_circulation_frequency() or []
    ranked = [dict(row, Rank=index) for index, row in enumerate(frequency, start=1)]
    print("\n  Circulation frequency (most borrowed first):")
    print_table(ranked, FREQUENCY_COLUMNS)

    if ask_yes_no("Generate statistical charts (PNG in data/charts)?"):
        paths = statistics_service.generate_charts()
        if paths:
            for path in paths:
                report(True, f"Chart saved: {path}")
        else:
            report(False, "No charts were generated (no data, or an error occurred).")
    pause()


# ---------------------------------------------------------------- data import / export

@require_admin
def export_users_flow():
    path = ask_path("Output CSV file", "data/users_export.csv")
    ok, message = data_io_service.export_users_csv(path)
    report(ok, message)


@require_admin
def export_books_flow():
    path = ask_path("Output JSON file", "data/books_export.json")
    ok, message = data_io_service.export_books_json(path)
    report(ok, message)


@require_admin
def import_flow(kind):
    print_header(f"IMPORT {kind.upper()}")
    print("  Accepted formats: .json (list, or object with a 'users'/'books' list) or .csv with a header row.")
    path = ask("Path to the file").strip().strip("\"'")
    if not path:
        print("  Operation cancelled.")
        return
    ok, message = data_io_service.import_records(path, kind)
    report(ok, message)


@require_admin
def run_data_menu():
    Menu("DATA IMPORT / EXPORT", [
        ("1", "u", "Export users (CSV)", export_users_flow),
        ("2", "b", "Export books (JSON)", export_books_flow),
        ("3", "i", "Import users (JSON/CSV)", lambda: import_flow("users")),
        ("4", "k", "Import books (JSON/CSV)", lambda: import_flow("books")),
    ]).run()


# ---------------------------------------------------------------- backup, logs

@require_admin
def backup_now_flow():
    path = backup_service.create_backup()
    if path:
        report(True, f"Backup saved to {path}")
    else:
        report(False, "Backup failed. See the system log for details.")


@require_admin
def list_backups_flow():
    backups = backup_service.list_backups()
    if not backups:
        print(f"  No backups found in {FILE_PATHS['backup_dir']}.")
    for path in backups:
        print(f"  {path}")


@require_admin
def restore_flow():
    list_backups_flow()
    path = ask("Backup file to restore (path)").strip().strip("\"'")
    if not path:
        print("  Operation cancelled.")
        return
    if not confirm("Restoring replaces the current database contents. Continue?"):
        print("  Restore cancelled.")
        return
    ok, message = backup_service.restore_backup(path)
    report(ok, message)


@require_admin
def run_backup_menu():
    Menu("BACKUP AND RECOVERY", [
        ("1", "b", "Create backup now", backup_now_flow),
        ("2", "l", "List backups", list_backups_flow),
        ("3", "r", "Restore from backup", restore_flow),
    ]).run()


@require_admin
def show_logs_flow():
    lines = read_recent_logs(40)
    if lines is None:
        report(False, f"Log file {FILE_PATHS['log_file']} is not available.")
        return
    print_header("RECENT SYSTEM LOG ENTRIES")
    if not lines:
        print("  (the log is empty)")
    for line in lines:
        print("  " + line.rstrip())
    pause()


# ---------------------------------------------------------------- top-level admin menu

@require_admin
def run_admin_menu():
    user = auth_service.current_user
    Menu(f"ADMIN MENU - {user['Name']} ({user['StudentId']})", [
        ("1", "u", "User management", run_user_management),
        ("2", "b", "Book management", run_book_management),
        ("3", "c", "Circulation management", run_circulation_management),
        ("4", "s", "System statistics", statistics_flow),
        ("5", "e", "Data import / export", run_data_menu),
        ("6", "k", "Backup and recovery", run_backup_menu),
        ("7", "l", "System logs", show_logs_flow),
        ("8", "r", "Regular user functions", lambda: run_user_menu(exit_label="Back")),
    ], exit_label="Logout / back").run()
