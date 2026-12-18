"""Administrator menus: users, circulation, statistics, data management and account tools."""

import os

from config.settings import FILE_PATHS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.borrow_service import borrow_service
from services.book_service import book_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.book_menu import book_management_menu
from ui.console import (ask, ask_password, choose, confirm, non_empty, pause,
                        print_table, print_title)
from ui.user_menu import run_user_menu
from utils.validators import validator

ADMIN_OPTIONS = [
    ("1", "User management", "u"),
    ("2", "Book management", "k"),
    ("3", "Circulation management", "c"),
    ("4", "System statistics", "t"),
    ("5", "Regular user functions", "f"),
    ("6", "Data management (import/export/backup)", "d"),
    ("0", "Logout to main menu", None),
]

USER_MGMT_OPTIONS = [
    ("1", "List all users", "l"),
    ("2", "Register a new user", "a"),
    ("3", "View user details", "v"),
    ("4", "Update user information", "u"),
    ("5", "Change user role (admin / regular)", "r"),
    ("6", "Delete user", "d"),
    ("7", "Change my password", "p"),
    ("0", "Back to previous menu", None),
]

CIRCULATION_OPTIONS = [
    ("1", "List all active loans", "l"),
    ("2", "List overdue loans", "o"),
    ("3", "List reservation queues", "r"),
    ("4", "Process return for a user", "t"),
    ("5", "Cancel a user's reservation", "c"),
    ("0", "Back to previous menu", None),
]

STAT_OPTIONS = [
    ("1", "System overview", "o"),
    ("2", "Low-stock books (fewer than 3 copies)", "l"),
    ("3", "Circulation frequency ranking", "f"),
    ("4", "Generate statistical charts (PNG)", "g"),
    ("5", "Clean up old chart files", "x"),
    ("0", "Back to previous menu", None),
]

DATA_OPTIONS = [
    ("1", "Export users (CSV or JSON)", "u"),
    ("2", "Export books (JSON or CSV)", "k"),
    ("3", "Import users (JSON or CSV)", "i"),
    ("4", "Import books (JSON or CSV)", "m"),
    ("5", "Backup database now", "p"),
    ("6", "Restore database from backup", "r"),
    ("7", "Start periodic automatic backup", "s"),
    ("8", "Stop periodic automatic backup", "z"),
    ("9", "View recent system log entries", "g"),
    ("0", "Back to previous menu", None),
]

USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("tel", "Contact"), ("CreateTime", "Created"),
]


def _is_admin_session():
    if not auth_service.is_admin():
        print("Access denied: administrator privileges are required.")
        pause()
        return False
    return True


def run_admin_menu():
    """Administrator main menu."""
    if not _is_admin_session():
        return
    while True:
        user = auth_service.current_user
        if user is None:
            return
        choice = choose(f"ADMINISTRATOR MENU - {user['Name']}", ADMIN_OPTIONS)
        if choice in ("0", "b"):
            return
        if not _is_admin_session():
            return
        if choice == "1":
            user_management_menu()
        elif choice == "2":
            book_management_menu()
        elif choice == "3":
            circulation_menu()
        elif choice == "4":
            statistics_menu()
        elif choice == "5":
            run_user_menu()
        elif choice == "6":
            data_menu()


# ------------------------------------------------------------------ users
def registration_form():
    """Collect registration data and create an account. Used by the main menu and admins."""
    print_title("USER REGISTRATION")
    print("Please provide the following information. Type /b at any prompt to cancel.")
    sid = ask("Student ID (letters and digits)", validator.validate_student_id)
    if sid is None:
        return False
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return False
    while True:
        password = ask_password("Password")
        if password is None:
            return False
        ok, message = validator.validate_password(password)
        if ok:
            break
        print(f"Input error: {message}")
    confirm_password = ask_password("Confirm password")
    if confirm_password is None:
        return False
    if confirm_password != password:
        print("Passwords do not match. Registration cancelled.")
        pause()
        return False
    contact = ask("Contact (phone or email, optional)", validator.validate_contact, allow_empty=True)
    if contact is None:
        return False
    ok, message = user_service.register_user(sid, name, password, contact or None)
    print(message)
    pause()
    return ok


def _display_users():
    users = []
    for user in user_service.get_all_users():
        item = dict(user)
        item["Role"] = "Admin" if int(user.get("IsAdmin") or 0) == 1 else "User"
        users.append(item)
    return users


def user_management_menu():
    while True:
        choice = choose("USER MANAGEMENT", USER_MGMT_OPTIONS)
        if choice in ("0", "b"):
            return
        if not _is_admin_session():
            return
        if choice == "1":
            print_title("ALL USERS")
            print_table(_display_users(), USER_COLUMNS)
            pause()
        elif choice == "2":
            registration_form()
        elif choice == "3":
            view_user_flow()
        elif choice == "4":
            update_user_flow()
        elif choice == "5":
            change_role_flow()
        elif choice == "6":
            delete_user_flow()
        elif choice == "7":
            change_own_password_flow()


def _ask_student(title):
    print_title(title)
    return ask("Student ID", validator.validate_student_id)


def view_user_flow():
    sid = _ask_student("USER DETAILS")
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    print_table([dict(user, Role="Admin" if int(user["IsAdmin"] or 0) == 1 else "User")],
                USER_COLUMNS)
    loans = borrow_service.get_user_circulation(sid)
    print(f"\nCurrent loans: {len(loans['borrowed'])} / {MAX_BORROW_LIMIT}")
    print(f"Reservations : {len(loans['reservations'])}")
    print(f"Returned books in history: {len(loans['history'])}")
    pause()


def update_user_flow():
    sid = _ask_student("UPDATE USER")
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    print(f"Current name: {user['Name']}   contact: {user['tel'] or '-'}")
    print("Leave a field blank to keep its current value.")
    name = ask("New name", validator.validate_name, allow_empty=True)
    if name is None:
        return
    password = ask_password("New password (blank keeps current)")
    if password is None:
        return
    contact = ask("New contact", validator.validate_contact, allow_empty=True)
    if contact is None:
        return
    ok, message = user_service.update_user(
        sid,
        name=name or None,
        password=password if password != "" else None,
        tel=contact or None,
    )
    print(message)
    pause()


def change_role_flow():
    sid = _ask_student("CHANGE USER ROLE")
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    is_admin_now = int(user["IsAdmin"] or 0) == 1
    current = "administrator" if is_admin_now else "regular user"
    target = "regular user" if is_admin_now else "administrator"
    if not confirm(f"Change role of {sid} from {current} to {target}?"):
        print("Role change cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(sid, not is_admin_now)
    print(message)
    pause()


def delete_user_flow():
    sid = _ask_student("DELETE USER")
    if sid is None:
        return
    current = auth_service.current_user
    if current and current["StudentId"] == sid:
        print("You cannot delete the account you are logged into.")
        pause()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    print(f"User: {user['Name']} ({sid})")
    if not confirm(f"Permanently delete user {sid}? This cannot be undone."):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(sid)
    print(message)
    pause()


def change_own_password_flow():
    current = auth_service.current_user
    if current is None:
        return
    old = ask_password("Current password")
    if old is None:
        return
    new = ask_password("New password")
    if new is None:
        return
    ok, message = user_service.change_password(current["StudentId"], old, new)
    print(message)
    pause()


# ------------------------------------------------------------ circulation
def circulation_menu():
    while True:
        choice = choose("CIRCULATION MANAGEMENT", CIRCULATION_OPTIONS)
        if choice in ("0", "b"):
            return
        if not _is_admin_session():
            return
        if choice == "1":
            print_title("ACTIVE LOANS")
            print_table(borrow_service.list_active_loans(), LOAN_COLUMNS_ADMIN)
            pause()
        elif choice == "2":
            print_title("OVERDUE LOANS")
            print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS_ADMIN)
            pause()
        elif choice == "3":
            print_title("RESERVATION QUEUES")
            print_table(borrow_service.list_reservations(), RESERVATION_COLUMNS_ADMIN)
            pause()
        elif choice == "4":
            print_title("PROCESS RETURN")
            sid = ask("Student ID", validator.validate_student_id)
            if sid is None:
                continue
            bid = ask("Book ID", validator.validate_book_id)
            if bid is None:
                continue
            if not confirm(f"Record return of book {bid} for student {sid}?"):
                continue
            ok, message = borrow_service.return_book(sid, bid)
            print(message)
            pause()
        elif choice == "5":
            print_title("CANCEL RESERVATION")
            sid = ask("Student ID", validator.validate_student_id)
            if sid is None:
                continue
            bid = ask("Book ID", validator.validate_book_id)
            if bid is None:
                continue
            ok, message = borrow_service.cancel_reservation(sid, bid)
            print(message)
            pause()


LOAN_COLUMNS_ADMIN = [
    ("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
    ("BorrowTime", "Borrowed on"), ("DueDate", "Due date"), ("Status", "Status"),
]
RESERVATION_COLUMNS_ADMIN = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("QueueNo", "Queue No."),
    ("StudentId", "Student ID"), ("RequestDate", "Requested on"),
]


# ------------------------------------------------------------- statistics
def statistics_menu():
    while True:
        choice = choose("SYSTEM STATISTICS", STAT_OPTIONS)
        if choice in ("0", "b"):
            return
        if not _is_admin_session():
            return
        if choice == "1":
            overview = stats_service.get_overview()
            print_title("SYSTEM OVERVIEW")
            print(f"  Total books        : {overview['total_books']}")
            print(f"  Total users        : {overview['total_users']}")
            print(f"  Total stock        : {overview['total_stock']}")
            print(f"  Current loans      : {overview['active_loans']}")
            print(f"  Reservations       : {overview['reservations']}")
            pause()
        elif choice == "2":
            print_title("LOW-STOCK BOOKS (stock < 3)")
            print_table(stats_service.get_low_stock_books(),
                        [("BookId", "Book ID"), ("BookName", "Title"),
                         ("NumStorage", "Current stock")])
            pause()
        elif choice == "3":
            print_title("CIRCULATION FREQUENCY")
            print_table(stats_service.get_circulation_frequency(),
                        [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times borrowed")])
            pause()
        elif choice == "4":
            print_title("CHART GENERATION")
            paths = stats_service.generate_charts()
            if not paths:
                print("No data available to chart, or chart generation failed.")
            for path in paths:
                print(f"  Saved: {path}")
            pause()
        elif choice == "5":
            removed = stats_service.cleanup_charts(keep=20)
            print(f"Removed {removed} outdated chart file(s); the 20 newest were kept.")
            pause()


# ------------------------------------------------------------------- data
def _ask_path(prompt, default):
    value = ask(f"{prompt} [default: {default}]", allow_empty=True)
    if value is None:
        return None
    return value or default


def view_system_log():
    path = FILE_PATHS["log_file"]
    print_title("RECENT SYSTEM LOG")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
    except FileNotFoundError:
        print("No log file has been created yet.")
    except PermissionError:
        print("Permission denied while reading the log file.")
    except OSError:
        print("The log file could not be read.")
    else:
        for line in lines:
            print(line.rstrip())
        if not lines:
            print("The log file is empty.")
    pause()


def restore_flow():
    backups = backup_service.list_backups()[:20]
    print_title("RESTORE DATABASE")
    if not backups:
        print("No backup files were found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Enter the backup number to restore")
    if choice is None:
        return
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print("Invalid selection.")
        pause()
        return
    if not confirm("Restoring will overwrite the current database. Continue?"):
        print("Restore cancelled.")
        pause()
        return
    ok, message = backup_service.restore_database(backups[int(choice) - 1])
    print(message)
    pause()


def data_menu():
    while True:
        choice = choose("DATA MANAGEMENT", DATA_OPTIONS)
        if choice in ("0", "b"):
            return
        if not _is_admin_session():
            return
        if choice == "1":
            path = _ask_path("Output file path",
                             os.path.join(FILE_PATHS["export_dir"], "users.csv"))
            if path is not None:
                print(data_service.export_users(path)[1])
            pause()
        elif choice == "2":
            path = _ask_path("Output file path",
                             os.path.join(FILE_PATHS["export_dir"], "books.json"))
            if path is not None:
                print(data_service.export_books(path)[1])
            pause()
        elif choice == "3":
            path = ask("Path to user file (.json or .csv)", non_empty)
            if path is not None:
                print(data_service.import_users(path)[1])
            pause()
        elif choice == "4":
            path = ask("Path to book file (.json or .csv)", non_empty)
            if path is not None:
                print(data_service.import_books(path)[1])
            pause()
        elif choice == "5":
            path = backup_service.backup_database()
            print(f"Backup created: {path}" if path else "Backup failed. See the system log.")
            pause()
        elif choice == "6":
            restore_flow()
        elif choice == "7":
            started = backup_service.start_periodic_backup()
            print("Periodic backup started (every 24 hours)." if started
                  else "Periodic backup is already running.")
            pause()
        elif choice == "8":
            stopped = backup_service.stop_periodic_backup()
            print("Periodic backup stopped." if stopped else "Periodic backup is not running.")
            pause()
        elif choice == "9":
            view_system_log()
