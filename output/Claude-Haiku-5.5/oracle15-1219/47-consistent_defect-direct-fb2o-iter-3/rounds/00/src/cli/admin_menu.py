"""Administrator menus: user management, book management, circulation, statistics and data."""
from cli.forms import prompt_book_changes, prompt_new_book, prompt_new_password, prompt_student_id, read_secret
from cli.menu import (
    BOOK_COLUMNS,
    BOOK_HEADERS,
    MenuItem,
    confirm,
    print_header,
    print_table,
    prompt,
    prompt_valid,
    run_menu,
    show_result,
)
from cli.user_menu import run_user_menu, search_action, status_action
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.validators import validator


# ----- user management -----------------------------------------------------
def list_users_action():
    users = user_service.get_all_users()
    print_table(users, ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"],
                ["Student ID", "Name", "Admin", "Contact", "Created"])
    print(f"  Total users: {len(users)}")


def view_user_action():
    sid = prompt_student_id("Student ID: ")
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    for key in ("StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"):
        print(f"  {key:<12}: {user.get(key) if user.get(key) is not None else '-'}")


def register_user_action():
    sid = prompt_student_id()
    name = prompt_valid("Name (1-20 characters): ", validator.validate_name)
    password = prompt_new_password()
    tel = prompt_valid("Contact (optional, Enter to skip): ", validator.validate_tel, optional=True)
    show_result(user_service.register_user(sid, name, password, tel))


def update_user_action():
    sid = prompt_student_id("Student ID to update: ")
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    print(f"  Current name: {user['Name']}   contact: {user.get('tel') or '-'}")
    name = prompt_valid("New name (Enter to keep): ", validator.validate_name, optional=True)
    tel = prompt_valid("New contact (Enter to keep): ", validator.validate_tel, optional=True)
    password = prompt_valid("New password (Enter to keep): ", validator.validate_password,
                            optional=True, reader=read_secret)
    if name is None and tel is None and password is None:
        print("  No changes were entered.")
        return
    show_result(user_service.update_user(sid, name=name, tel=tel, password=password))


def change_role_action():
    sid = prompt_student_id("Student ID: ")
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  ! User not found.")
        return
    current = "administrator" if int(user.get("IsAdmin") or 0) == 1 else "regular user"
    print(f"  Current role: {current}")
    make_admin = confirm("Grant administrator privileges? (answer n to make a regular user)")
    show_result(user_service.set_user_role(sid, make_admin))


def delete_user_action():
    sid = prompt_student_id("Student ID to delete: ")
    if user_service.get_user_by_id(sid) is None:
        print("  ! User not found.")
        return
    if confirm(f"Permanently delete user {sid}? This cannot be undone"):
        show_result(user_service.delete_user(sid))
    else:
        print("  Deletion cancelled.")


def user_management_menu():
    run_menu("USER MANAGEMENT", [
        MenuItem("List all users", "l", list_users_action),
        MenuItem("View user details", "v", view_user_action),
        MenuItem("Register a new user", "n", register_user_action),
        MenuItem("Update user information", "e", update_user_action),
        MenuItem("Change user role (permissions)", "r", change_role_action),
        MenuItem("Delete user", "x", delete_user_action),
    ], back_label="Back")


# ----- book management -----------------------------------------------------
def add_book_action():
    data = prompt_new_book()
    show_result(book_service.add_book(**data))


def modify_book_action():
    bid = prompt_valid("Book ID to modify: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    print(f"  Editing '{book['BookName']}' (ID: {bid}). Press Enter to keep a value.")
    show_result(book_service.update_book(bid, **prompt_book_changes(book)))


def delete_book_action():
    bid = prompt_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  ! Book not found.")
        return
    if confirm(f"Delete '{book['BookName']}' (ID: {bid})? This cannot be undone"):
        show_result(book_service.delete_book(bid))
    else:
        print("  Deletion cancelled.")


def book_management_menu():
    run_menu("BOOK MANAGEMENT", [
        MenuItem("Add a book", "a", add_book_action),
        MenuItem("Modify book information", "m", modify_book_action),
        MenuItem("Delete a book", "d", delete_book_action),
        MenuItem("Search / list books", "s", search_action),
        MenuItem("Book status and circulation", "t", status_action),
    ], back_label="Back")


# ----- circulation management ---------------------------------------------
def list_loans_action():
    loans = borrow_service.list_active_loans()
    print_table(loans, ["RecordId", "StudentId", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                ["Rec", "Student ID", "Book ID", "Title", "Borrowed", "Due", "Overdue"])
    print(f"  Active loans: {len(loans)}")


def list_reservations_action():
    rows = borrow_service.list_reservations()
    print_table(rows, ["QueueNumber", "BookId", "BookName", "StudentId"],
                ["Queue", "Book ID", "Title", "Student ID"])


def borrow_for_student_action():
    sid = prompt_student_id("Student ID: ")
    bid = prompt_valid("Book ID: ", validator.validate_book_id)
    show_result(borrow_service.borrow_book(sid, bid))


def return_for_student_action():
    sid = prompt_student_id("Student ID: ")
    bid = prompt_valid("Book ID: ", validator.validate_book_id)
    show_result(borrow_service.return_book(sid, bid))


def cancel_reservation_for_student_action():
    sid = prompt_student_id("Student ID: ")
    bid = prompt_valid("Book ID: ", validator.validate_book_id)
    show_result(borrow_service.cancel_reservation(sid, bid))


def circulation_menu():
    run_menu("CIRCULATION MANAGEMENT", [
        MenuItem("List active loans", "l", list_loans_action),
        MenuItem("List reservation queues", "q", list_reservations_action),
        MenuItem("Borrow on behalf of a student", "b", borrow_for_student_action),
        MenuItem("Return on behalf of a student", "r", return_for_student_action),
        MenuItem("Cancel a student's reservation", "c", cancel_reservation_for_student_action),
    ], back_label="Back")


# ----- statistics ----------------------------------------------------------
def statistics_action():
    summary = stats_service.get_summary()
    if summary is None:
        print("  ! Could not load statistics (database unavailable).")
        return
    print_header("SYSTEM STATISTICS")
    print(f"  Total books          : {summary['total_books']}")
    print(f"  Total users          : {summary['total_users']}")
    print(f"  Current loans        : {summary['active_loans']}")
    print(f"  Current reservations : {summary['active_reservations']}")
    print("\n  Books with insufficient stock (fewer than 5 copies):")
    print_table(summary["low_stock"], ["BookId", "BookName", "NumStorage"],
                ["Book ID", "Title", "Stock"])
    print("\n  Circulation frequency (most borrowed first):")
    print_table(summary["circulation"], ["BookId", "BookName", "times"],
                ["Book ID", "Title", "Times borrowed"])
    if confirm("\nGenerate statistical charts (PNG) now?"):
        paths = stats_service.generate_charts(summary)
        if paths:
            for path in paths:
                print(f"  Chart saved: {path}")
        else:
            print("  ! No charts were generated (no data or matplotlib unavailable).")


# ----- data management -----------------------------------------------------
def export_users_action():
    show_result(data_service.export_users_csv())


def export_books_action():
    show_result(data_service.export_books_json())


def import_data_action():
    path = prompt("File path (.json or .csv): ")
    if not path:
        print("  ! A file path is required.")
        return
    kind = prompt("Import what? 1 = books, 2 = users: ")
    if kind == "1":
        show_result(data_service.import_books(path))
    elif kind == "2":
        show_result(data_service.import_users(path))
    else:
        print("  ! Please enter 1 or 2.")


def backup_now_action():
    path = backup_service.create_backup()
    if path:
        print(f"[SUCCESS] Backup created: {path}")
    else:
        print("[FAILED] Backup could not be created. See logs/system.log.")


def restore_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        return
    for number, path in enumerate(backups, 1):
        print(f"  {number}. {path}")
    index = prompt_valid("Backup number to restore: ",
                         lambda v: (v.isdigit() and 1 <= int(v) <= len(backups), "Choose a listed number."))
    path = backups[int(index) - 1]
    if not confirm("This will overwrite the current database. Continue?"):
        print("  Restore cancelled.")
        return
    if backup_service.restore_backup(path):
        print(f"[SUCCESS] Database restored from {path}")
    else:
        print("[FAILED] Restore failed. The current database was not changed.")


def data_menu():
    run_menu("DATA IMPORT / EXPORT / BACKUP", [
        MenuItem("Export users to CSV", "u", export_users_action),
        MenuItem("Export books to JSON", "k", export_books_action),
        MenuItem("Import books or users (JSON/CSV)", "i", import_data_action),
        MenuItem("Create a backup now", "b", backup_now_action),
        MenuItem("Restore from a backup", "r", restore_action),
    ], back_label="Back")


def run_admin_menu():
    user = auth_service.current_user
    run_menu(
        f"ADMINISTRATOR MENU - {user['Name']} ({user['StudentId']})",
        [
            MenuItem("User management", "u", user_management_menu),
            MenuItem("Book management", "k", book_management_menu),
            MenuItem("Circulation management", "c", circulation_menu),
            MenuItem("System statistics and charts", "s", statistics_action),
            MenuItem("Data import/export and backup", "d", data_menu),
            MenuItem("Regular user functions", "f", run_user_menu),
        ],
        back_label="Back to main menu",
    )
