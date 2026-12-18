"""Administrator menus: users, books, circulation, statistics, data and logs."""
import os

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.query_service import query_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.console import (ask, ask_confirm, cancelled, pause, print_table,
                        print_title, run_menu)
from ui.forms import (collect_registration, prompt_author, prompt_book_id,
                      prompt_book_name, prompt_category, prompt_publish_time,
                      prompt_publisher, prompt_stock, prompt_student_id,
                      read_secret)
from ui.user_menu import user_menu
from ui.views import (LOAN_COLUMNS, QUEUE_COLUMNS, book_status_flow,
                      search_books_flow, show_books, to_dicts)
from utils.backup import backup_manager
from utils.validators import validator
from utils.backup import backup_manager as _bm  # noqa: F401  (ensures backup module is loaded)

USER_COLUMNS = [("studentId", "Student ID"), ("name", "Name"), ("role", "Role"),
                ("tel", "Contact"), ("createTime", "Created")]


def _current_id():
    user = auth_service.current_user
    return user.studentId if user else None


# ----- User management -----

def list_users_flow():
    users = user_service.get_all_users()
    rows = [{"studentId": u.studentId, "name": u.name,
             "role": "Administrator" if u.is_admin else "Regular",
             "tel": u.tel or "", "createTime": u.createTime} for u in users]
    print_title("All Users")
    print_table(rows, USER_COLUMNS)
    pause()


def add_user_flow():
    print_title("Add New User")
    fields = collect_registration()
    if fields is None:
        cancelled()
        return
    ok, message = user_service.register_user(*fields)
    print(message)
    if ok and ask_confirm("Grant administrator privilege to this user?"):
        _, admin_msg = user_service.set_admin(fields[0], True, _current_id())
        print(admin_msg)
    pause()


def view_user_flow():
    sid = prompt_student_id()
    if sid is None:
        cancelled()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
    else:
        print(f"Student ID : {user.studentId}")
        print(f"Name       : {user.name}")
        print(f"Role       : {'Administrator' if user.is_admin else 'Regular user'}")
        print(f"Contact    : {user.tel or '-'}")
        print(f"Created    : {user.createTime}")
        print(f"Updated    : {user.updateTime}")
    pause()


def update_user_flow():
    sid = prompt_student_id()
    if sid is None:
        cancelled()
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        pause()
        return
    print(f"Current name: {user.name}, contact: {user.tel or '-'}")
    name = ask("New name (blank to keep): ")
    tel_text = ask("New contact (blank to keep, '-' to clear): ")
    tel = None
    if tel_text == "-":
        tel = ""
    elif tel_text:
        tel = tel_text
    password = read_secret("New password (blank to keep): ")
    ok, message = user_service.update_user(sid, name=name or None, tel=tel,
                                           password=password or None)
    print(message)
    pause()


def delete_user_flow():
    sid = prompt_student_id()
    if sid is None:
        cancelled()
        return
    if ask_confirm(f"Delete user {sid}? This cannot be undone."):
        ok, message = user_service.delete_user(sid, acting_user_id=_current_id())
        print(message)
    else:
        print("Deletion cancelled.")
    pause()


def change_privilege_flow():
    sid = prompt_student_id()
    if sid is None:
        cancelled()
        return
    target = ask("Set role - 1: administrator, 0: regular user: ")
    if target not in ("0", "1"):
        print("Invalid role. Use 1 or 0.")
        pause()
        return
    ok, message = user_service.set_admin(sid, target == "1", _current_id())
    print(message)
    pause()


def user_management_menu():
    run_menu("User Management", [
        ("a", "List all users", list_users_flow),
        ("n", "Add new user", add_user_flow),
        ("v", "View user details", view_user_flow),
        ("e", "Update user information", update_user_flow),
        ("x", "Delete user", delete_user_flow),
        ("p", "Change administrator privilege", change_privilege_flow),
    ])


# ----- Book management -----

def add_book_flow():
    print_title("Add Book")
    while True:
        book_id = prompt_book_id()
        if book_id is None:
            cancelled()
            return
        if book_service.get_book_by_id(book_id) is None:
            break
        print("Error: a book with this ID already exists.")
    name = prompt_book_name()
    if name is None:
        cancelled()
        return
    author = prompt_author()
    if author is None:
        cancelled()
        return
    category = prompt_category()
    if category is None:
        cancelled()
        return
    publisher = prompt_publisher()
    if publisher is None:
        cancelled()
        return
    publish_time = prompt_publish_time()
    if publish_time is None:
        cancelled()
        return
    stock = prompt_stock()
    if stock is None:
        cancelled()
        return
    ok, message = book_service.add_book(name, book_id, author, category or None,
                                        publisher or None, publish_time or None, int(stock))
    print(message)
    pause()


def modify_book_flow():
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return
    print(f"Current: title={book.bookName}, author={book.author}, category={book.category or '-'}, "
          f"publisher={book.publisher or '-'}, published={book.publishTime or '-'}, stock={book.numStorage}")
    print("Leave a field blank to keep its current value.")
    title = ask("New title: ")
    author = ask("New author: ")
    category = ask("New category (use '-' to clear): ")
    publisher = ask("New publisher (use '-' to clear): ")
    publish_time = ask("New publication date YYYY-MM-DD: ")
    stock_text = ask("New stock quantity: ")
    stock = None
    if stock_text:
        ok, error = validator.validate_non_negative_int(stock_text)
        if not ok:
            print(f"Error: {error}")
            pause()
            return
        stock = int(stock_text)
    if publish_time:
        ok, error = validator.validate_publish_time(publish_time)
        if not ok:
            print(f"Error: {error}")
            pause()
            return
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=("" if category == "-" else category) if category else None,
        publisher=("" if publisher == "-" else publisher) if publisher else None,
        publish_time=publish_time or None,
        num_storage=stock,
    )
    print(message)
    pause()


def delete_book_flow():
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        pause()
        return
    print(f"About to delete: {book.bookId} - {book.bookName}")
    if ask_confirm("Confirm deletion of this book?"):
        ok, message = book_service.delete_book(book_id)
        print(message)
    else:
        print("Deletion cancelled.")
    pause()


def list_books_flow():
    print_title("All Books")
    show_books(book_service.get_all_books())
    pause()


def book_management_menu():
    run_menu("Book Management", [
        ("a", "Add book", add_book_flow),
        ("m", "Modify book", modify_book_flow),
        ("x", "Delete book", delete_book_flow),
        ("s", "Search books", search_books_flow),
        ("l", "List all books", list_books_flow),
        ("i", "Book status", book_status_flow),
    ])


# ----- Circulation management -----

def active_loans_flow():
    print_title("Active Loans")
    print_table(query_service.get_all_active_loans(), LOAN_COLUMNS)
    pause()


def overdue_loans_flow():
    print_title("Overdue Loans")
    print_table(query_service.get_overdue_loans(), LOAN_COLUMNS)
    pause()


def reservation_queue_flow():
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    print_title(f"Reservation Queue for {book_id}")
    print_table(query_service.get_reservation_queue(book_id), QUEUE_COLUMNS)
    pause()


def borrow_for_user_flow():
    sid = prompt_student_id()
    if sid is None:
        cancelled()
        return
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    ok, message = borrow_service.borrow_book(sid, book_id)
    print(message)
    pause()


def return_for_user_flow():
    sid = prompt_student_id()
    if sid is None:
        cancelled()
        return
    book_id = prompt_book_id()
    if book_id is None:
        cancelled()
        return
    ok, message = borrow_service.return_book(sid, book_id)
    print(message)
    pause()


def circulation_management_menu():
    run_menu("Circulation Management", [
        ("a", "View all active loans", active_loans_flow),
        ("o", "View overdue loans", overdue_loans_flow),
        ("v", "View reservation queue of a book", reservation_queue_flow),
        ("b", "Borrow a book for a user", borrow_for_user_flow),
        ("t", "Return a book for a user", return_for_user_flow),
    ])


# ----- Statistics -----

def statistics_summary_flow():
    summary = statistics_service.get_summary()
    if summary is None:
        print("Unable to load statistics: database unavailable.")
        pause()
        return
    print_title("System Statistics")
    print(f"Total books             : {summary['total_books']}")
    print(f"Total users             : {summary['total_users']}")
    print(f"Current loans           : {summary['current_loans']}")
    print(f"Current reservations    : {summary['current_reservations']}")
    print(f"\nLow stock books (stock < {LOW_STOCK_THRESHOLD}):")
    print_table(summary["low_stock"], [("bookId", "Book ID"), ("bookName", "Title"),
                                       ("numStorage", "Stock")])
    print("\nCirculation frequency (most circulated first):")
    print_table(summary["circulation_frequency"], [("bookId", "Book ID"), ("bookName", "Title"),
                                                   ("times", "Circulations")])
    pause()


def generate_charts_flow():
    paths = statistics_service.generate_charts()
    if not paths:
        print("No charts were generated (no data or matplotlib unavailable).")
    for path in paths:
        print(f"Chart saved: {path}")
    pause()


def statistics_menu():
    run_menu("System Statistics", [
        ("s", "Summary and statistics", statistics_summary_flow),
        ("c", "Generate charts (PNG)", generate_charts_flow),
    ])


# ----- Data management -----

def _ask_output_path(default_name):
    default = os.path.join(FILE_PATHS["export_dir"], default_name)
    text = ask(f"Output file path (blank for {default}): ")
    return text or default


def _report_import(result):
    if result is None:
        print("Import failed: the file could not be read or has an unsupported format.")
    else:
        added, skipped = result
        print(f"Import finished: {added} added, {skipped} skipped.")


def export_users_flow():
    path = _ask_output_path("users_export.csv")
    print("Export succeeded." if data_io_service.export_users_csv(path)
          else "Export failed. See logs/system.log for details.")
    pause()


def export_books_json_flow():
    path = _ask_output_path("books_export.json")
    print("Export succeeded." if data_io_service.export_books_json(path)
          else "Export failed. See logs/system.log for details.")
    pause()


def export_books_csv_flow():
    path = _ask_output_path("books_export.csv")
    print("Export succeeded." if data_io_service.export_books_csv(path)
          else "Export failed. See logs/system.log for details.")
    pause()


def import_users_flow():
    path = ask("Input file path (.json or .csv): ")
    if not path:
        cancelled()
        return
    _report_import(data_io_service.import_users(path))
    pause()


def import_books_flow():
    path = ask("Input file path (.json or .csv): ")
    if not path:
        cancelled()
        return
    _report_import(data_io_service.import_books(path))
    pause()


def create_backup_flow():
    path = backup_manager.create_backup()
    print(f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")
    pause()


def restore_backup_flow():
    backups = backup_manager.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Select backup number (blank to cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
        cancelled()
        return
    selected = backups[int(choice) - 1]
    if not ask_confirm("Restoring overwrites the current database. Continue?"):
        print("Restore cancelled.")
        pause()
        return
    print("Database restored successfully." if backup_manager.restore_backup(selected)
          else "Restore failed. See logs/system.log.")
    pause()


def list_backups_flow():
    print_title("Backup Files")
    backups = backup_manager.list_backups()
    if not backups:
        print("  (no backups)")
    for path in backups:
        print(f"  {path}")
    pause()


def data_menu():
    run_menu("Data Import / Export / Backup", [
        ("u", "Export users (CSV)", export_users_flow),
        ("j", "Export books (JSON)", export_books_json_flow),
        ("w", "Export books (CSV)", export_books_csv_flow),
        ("i", "Import users (JSON/CSV)", import_users_flow),
        ("m", "Import books (JSON/CSV)", import_books_flow),
        ("b", "Create backup now", create_backup_flow),
        ("r", "Restore from backup", restore_backup_flow),
        ("l", "List backup files", list_backups_flow),
    ])


# ----- Log viewer -----

def view_log_flow():
    print_title("Recent System Log (last 30 lines)")
    lines = []
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-30:]
    except FileNotFoundError:
        print("No log file exists yet.")
    except OSError as exc:
        print(f"Cannot read the log file: {exc}")
    for line in lines:
        print(line.rstrip())
    pause()


def admin_menu():
    user = auth_service.current_user
    title = f"Administrator Menu - {user.name} ({user.studentId})" if user else "Administrator Menu"
    run_menu(
        title,
        [
            ("u", "User management", user_management_menu),
            ("k", "Book management", book_management_menu),
            ("c", "Circulation management", circulation_management_menu),
            ("s", "System statistics", statistics_menu),
            ("d", "Data import/export and backup", data_menu),
            ("f", "Regular user functions", user_menu),
            ("l", "View system log", view_log_flow),
        ],
        back_label="Logout",
    )
