"""Administrator sub-menus: user, book, circulation, statistics and data management."""
from cli import views
from cli.console import confirm, pause, print_header, print_table, prompt, read_password, read_valid, report
from cli.menu import Menu
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID", 14), ("Name", "Name", 12), ("Role", "Role", 8),
    ("tel", "Contact", 20), ("CreateTime", "Created", 19),
]


def _admin_only():
    if auth_service.is_admin():
        return True
    report(False, "Access denied: administrator privileges are required.")
    return False


def _cancelled():
    print("  Operation cancelled.")
    pause()


def _user_rows(users):
    return [dict(user, Role="Admin" if user["IsAdmin"] else "User") for user in users]


# ----- user management ---------------------------------------------------
def _add_user():
    print_header("ADD USER ACCOUNT")
    student_id = read_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    name = read_valid("Name", validator.validate_name)
    if name is None:
        return _cancelled()
    password = read_password("Initial password")
    if password is None:
        return _cancelled()
    contact = read_valid("Contact (optional, Enter to skip)", validator.validate_tel)
    if contact is None:
        return _cancelled()
    ok, message = user_service.register_user(student_id, name, password, contact or None)
    report(ok, message)
    if ok and confirm("Grant administrator rights to this account?"):
        granted, message = user_service.set_user_role(student_id, True)
        report(granted, message)
    pause()


def _list_users():
    print_header("ALL USERS")
    print_table(_user_rows(user_service.get_all_users()), USER_COLUMNS)
    pause()


def _view_user():
    print_header("USER DETAILS")
    student_id = read_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return pause()
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {'Administrator' if user['IsAdmin'] else 'Regular user'}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    print(f"  Books on loan: {len(borrow_service.get_user_loans(user['StudentId']))}")
    pause()


def _update_user():
    print_header("UPDATE USER INFORMATION")
    student_id = read_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    if user_service.get_user_by_id(student_id) is None:
        report(False, "User not found.")
        return pause()
    print("  [1] Name   [2] Password   [3] Contact")
    choice = prompt("Field to update")
    if choice == "1":
        name = read_valid("New name", validator.validate_name)
        if name is None:
            return _cancelled()
        ok, message = user_service.update_user(student_id, name=name)
    elif choice == "2":
        password = read_password("New password")
        if password is None:
            return _cancelled()
        ok, message = user_service.update_user(student_id, password=password)
    elif choice == "3":
        contact = read_valid("New contact (Enter to clear)", validator.validate_tel)
        if contact is None:
            return _cancelled()
        ok, message = user_service.update_user(student_id, tel=contact)
    else:
        print("  Invalid choice.")
        return pause()
    report(ok, message)
    pause()


def _change_role():
    print_header("CHANGE PRIVILEGE LEVEL")
    student_id = read_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report(False, "User not found.")
        return pause()
    target_admin = not bool(user["IsAdmin"])
    current = "Administrator" if user["IsAdmin"] else "Regular user"
    new = "Administrator" if target_admin else "Regular user"
    if not confirm(f"Change {student_id} from {current} to {new}?"):
        return _cancelled()
    ok, message = user_service.set_user_role(student_id, target_admin)
    report(ok, message)
    pause()


def _delete_user():
    print_header("DELETE USER ACCOUNT")
    student_id = read_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    if user_service.get_user_by_id(student_id) is None:
        report(False, "User not found.")
        return pause()
    if not confirm(f"Permanently delete user {student_id}? This cannot be undone"):
        return _cancelled()
    ok, message = user_service.delete_user(student_id)
    report(ok, message)
    pause()


def run_user_management():
    if not _admin_only():
        return
    Menu("USER MANAGEMENT", [
        ("a", "Add user account", _add_user),
        ("l", "List all users", _list_users),
        ("v", "View user details", _view_user),
        ("e", "Update user information", _update_user),
        ("p", "Change privilege level", _change_role),
        ("d", "Delete user account", _delete_user),
    ]).run()


# ----- book management ---------------------------------------------------
def _add_book():
    print_header("ADD BOOK")
    specs = [
        ("Book title", validator.validate_book_name),
        ("Book ID (ISBN recommended)", validator.validate_book_id),
        ("Author", validator.validate_author),
        ("Category (optional)", validator.validate_category),
        ("Publisher (optional)", validator.validate_publisher),
        ("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date),
        ("Stock quantity", validator.validate_stock),
    ]
    values = []
    for label, validate in specs:
        value = read_valid(label, validate)
        if value is None:
            return _cancelled()
        values.append(value)
    title, book_id, author, category, publisher, publish_time, stock = values
    ok, message = book_service.add_book(title, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    report(ok, message)
    pause()


def _update_book():
    print_header("UPDATE BOOK")
    book_id = read_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return pause()
    print(f"  Current title: {book['BookName']} | author: {book['Auth']} | stock: {book['NumStorage']}")
    fields = {
        "1": ("book_name", "New title", validator.validate_book_name),
        "2": ("auth", "New author", validator.validate_author),
        "3": ("category", "New category (Enter to clear)", validator.validate_category),
        "4": ("publisher", "New publisher (Enter to clear)", validator.validate_publisher),
        "5": ("publish_time", "New publication date YYYY-MM-DD (Enter to clear)",
              validator.validate_optional_date),
        "6": ("num_storage", "New stock quantity", validator.validate_stock),
    }
    print("  [1] Title  [2] Author  [3] Category  [4] Publisher  [5] Publication date  [6] Stock")
    choice = prompt("Field to update")
    if choice not in fields:
        print("  Invalid choice.")
        return pause()
    key, label, validate = fields[choice]
    value = read_valid(label, validate)
    if value is None:
        return _cancelled()
    if key == "num_storage":
        value = int(value)
    elif key in ("category", "publisher", "publish_time"):
        value = value or None
    ok, message = book_service.update_book(book_id, **{key: value})
    report(ok, message)
    pause()


def _delete_book():
    print_header("DELETE BOOK")
    book_id = read_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return pause()
    if not confirm(f"Permanently delete '{book['BookName']}' ({book_id})?"):
        return _cancelled()
    ok, message = book_service.delete_book(book_id)
    report(ok, message)
    pause()


def _list_books():
    print_header("ALL BOOKS")
    views.print_book_table(book_service.get_all_books())
    pause()


def run_book_management():
    if not _admin_only():
        return
    Menu("BOOK MANAGEMENT", [
        ("a", "Add book", _add_book),
        ("e", "Update book", _update_book),
        ("d", "Delete book", _delete_book),
        ("s", "Search books", views.search_books_interactive),
        ("l", "List all books", _list_books),
        ("t", "Book status & circulation", views.book_status_interactive),
    ]).run()


# ----- circulation management --------------------------------------------
def _list_loans():
    print_header("ACTIVE LOANS")
    views.print_loans(borrow_service.get_all_active_loans())
    pause()


def _force_return():
    print_header("RETURN ON BEHALF OF A STUDENT")
    student_id = read_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    book_id = read_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return _cancelled()
    if not confirm(f"Record the return of book {book_id} for student {student_id}?"):
        return _cancelled()
    ok, message = borrow_service.return_book(student_id, book_id)
    report(ok, message)
    pause()


def _student_history():
    print_header("STUDENT CIRCULATION HISTORY")
    student_id = read_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return _cancelled()
    views.print_history(student_id)
    pause()


def run_circulation():
    if not _admin_only():
        return
    Menu("CIRCULATION MANAGEMENT", [
        ("l", "List active loans (overdue flagged)", _list_loans),
        ("r", "Record a return on behalf of a student", _force_return),
        ("h", "View a student's circulation history", _student_history),
    ]).run()


# ----- statistics --------------------------------------------------------
def _overview():
    print_header("SYSTEM STATISTICS")
    data = stats_service.get_overview()
    if data is None:
        report(False, "Statistics are unavailable due to a database error.")
        return pause()
    print(f"  Book titles           : {data['total_books']}")
    print(f"  Copies in stock       : {data['total_copies']}")
    print(f"  Registered users      : {data['total_users']}")
    print(f"  Current loans         : {data['active_loans']}")
    print(f"  Current reservations  : {data['active_reservations']}")
    pause()


def _low_stock():
    print_header("LOW STOCK BOOKS (fewer than 3 copies)")
    print_table(stats_service.get_low_stock_books(), [
        ("BookId", "Book ID", 14), ("BookName", "Title", 30), ("NumStorage", "Stock", 8),
    ])
    pause()


def _frequency():
    print_header("CIRCULATION FREQUENCY")
    print_table(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID", 14), ("BookName", "Title", 30), ("times", "Times borrowed", 14),
    ])
    pause()


def _charts():
    print_header("GENERATE CHARTS")
    paths = stats_service.generate_charts()
    if not paths:
        report(False, "No charts were generated (no data or a chart error occurred).")
    for path in paths:
        report(True, f"Chart saved: {path}")
    pause()


def run_statistics():
    if not _admin_only():
        return
    Menu("SYSTEM STATISTICS", [
        ("s", "Overall statistics", _overview),
        ("l", "Low-stock books", _low_stock),
        ("f", "Circulation frequency ranking", _frequency),
        ("c", "Generate charts (PNG)", _charts),
    ]).run()


# ----- data management ---------------------------------------------------
def _export_users():
    path = data_io_service.export_users_csv()
    report(path is not None, f"Users exported to {path}" if path else "Export failed.")
    pause()


def _export_books():
    path = data_io_service.export_books_json()
    report(path is not None, f"Books exported to {path}" if path else "Export failed.")
    pause()


def _import_data():
    print_header("IMPORT DATA")
    path = read_valid("Path to a .json or .csv file",
                      lambda value: (True, "") if value.strip() else (False, "Path cannot be empty."))
    if path is None:
        return _cancelled()
    print("  [1] Books   [2] Users")
    kind = prompt("Data type")
    if kind == "1":
        ok, message = data_io_service.import_books(path)
    elif kind == "2":
        ok, message = data_io_service.import_users(path)
    else:
        print("  Invalid choice.")
        return pause()
    report(ok, message)
    pause()


def _backup():
    path = backup_service.backup_database()
    report(path is not None, f"Backup created: {path}" if path else "Backup failed.")
    pause()


def _list_backups():
    print_header("BACKUPS")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found.")
    for path in backups:
        print(f"  {path}")
    pause()


def _restore():
    print_header("RESTORE DATABASE")
    backups = backup_service.list_backups()
    if not backups:
        report(False, "No backups found in data/backup.")
        return pause()
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    choice = read_valid(
        "Backup number",
        lambda value: (True, "") if value.isdigit() and 1 <= int(value) <= len(backups)
        else (False, "Enter a number from the list."))
    if choice is None:
        return _cancelled()
    if not confirm("Restoring replaces the current data. Continue?"):
        return _cancelled()
    ok = backup_service.restore_database(backups[int(choice) - 1])
    report(ok, "Database restored successfully." if ok else "Restore failed.")
    pause()


def run_data():
    if not _admin_only():
        return
    Menu("DATA IMPORT / EXPORT & BACKUP", [
        ("u", "Export users to CSV", _export_users),
        ("o", "Export books to JSON", _export_books),
        ("i", "Import data file (JSON/CSV)", _import_data),
        ("k", "Create database backup", _backup),
        ("l", "List backups", _list_backups),
        ("r", "Restore database from backup", _restore),
    ]).run()
