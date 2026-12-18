"""Administrator menus: user, book, circulation, statistics and data management."""
import functools

from cli.book_views import (book_status_interactive, print_book_detail,
                            print_book_list, search_books_interactive)
from cli.common import (ask, ask_new_password, ask_secret, ask_yes_no, BackToPrevious,
                        confirm, print_table, print_title, run_menu)
from cli.user_menu import run_user_menu, show_records_for
from services.auth_service import auth_service, current_actor
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.query_service import query_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _is_admin():
    return auth_service.is_admin()


def _admin_only(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not _is_admin():
            print("Permission denied: administrator rights are required.")
            return None
        return func(*args, **kwargs)
    return wrapper


def _open_submenu(title, options):
    try:
        run_menu(title, options)
    except BackToPrevious:
        return


def _logout():
    raise BackToPrevious()


# ---------------- User management ----------------

@_admin_only
def add_user_action():
    sid = ask("New student ID: ", validator=validator.validate_student_id)
    name = ask("Name: ", validator=validator.validate_name)
    pwd = ask_new_password()
    tel = ask("Contact phone or email (optional): ", validator=validator.validate_tel, allow_empty=True)
    ok, msg = user_service.register_user(sid, name, pwd, tel or None)
    print(msg)
    if ok and ask_yes_no("Grant administrator rights to this account?"):
        _, msg2 = user_service.set_admin_role(sid, True, current_actor())
        print(msg2)


@_admin_only
def list_users_action():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, "Admin" if u.is_admin_user else "Regular",
                  u.tel, u.create_time] for u in users])


@_admin_only
def view_user_action():
    sid = ask("Student ID: ", validator=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_admin_user else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time}")
    print(f"  Updated    : {user.update_time}")
    show_records_for(sid)


@_admin_only
def update_user_action():
    sid = ask("Student ID to update: ", validator=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print("Press Enter to keep the current value.")
    name = ask(f"New name [{user.name}]: ", validator=validator.validate_name, allow_empty=True)
    pwd = ask_secret("New password (Enter to keep): ", validator=validator.validate_password,
                     allow_empty=True)
    tel = ask(f"New contact [{user.tel or '-'}]: ", validator=validator.validate_tel, allow_empty=True)
    ok, msg = user_service.update_user(sid, name=name or None, password=pwd or None, tel=tel or None)
    print(msg)


@_admin_only
def delete_user_action():
    sid = ask("Student ID to delete: ", validator=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    if not confirm(f"Delete user '{user.name}' ({sid}) and all of their circulation records?"):
        print("Deletion cancelled.")
        return
    _, msg = user_service.delete_user(sid, current_actor())
    print(msg)


@_admin_only
def change_role_action():
    sid = ask("Student ID: ", validator=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"Current role: {'Administrator' if user.is_admin_user else 'Regular user'}")
    grant = ask_yes_no("Set as administrator? (n = regular user)")
    if confirm(f"Change privileges of '{sid}' to {'administrator' if grant else 'regular user'}."):
        _, msg = user_service.set_admin_role(sid, grant, current_actor())
        print(msg)
    else:
        print("Change cancelled.")


def user_management_menu():
    _open_submenu("USER MANAGEMENT", [
        ("1", "a", "Register a new user", add_user_action),
        ("2", "l", "List all users", list_users_action),
        ("3", "v", "View user details and records", view_user_action),
        ("4", "u", "Update user information", update_user_action),
        ("5", "d", "Delete user (confirmation required)", delete_user_action),
        ("6", "p", "Change user privilege level", change_role_action),
    ])


# ---------------- Book management ----------------

@_admin_only
def list_books_action():
    print_book_list(book_service.get_all_books())


@_admin_only
def add_book_action():
    title = ask("Title (1-30 characters): ", validator=validator.validate_book_title)
    bid = ask("Book ID (ISBN recommended): ", validator=validator.validate_book_id)
    if book_service.get_book_by_id(bid):
        print(f"Book ID '{bid}' already exists. Use Update to modify it instead.")
        return
    author = ask("Author: ", validator=validator.validate_author)
    category = ask("Category (optional): ", validator=validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (optional): ", validator=validator.validate_publisher, allow_empty=True)
    pub_date = ask("Publication date YYYY-MM-DD (optional): ",
                   validator=validator.validate_date, allow_empty=True)
    stock = ask("Stock quantity: ", validator=validator.validate_stock, allow_empty=True)
    ok, msg = book_service.add_book(title, bid, author, category or None, publisher or None,
                                    pub_date or None, int(stock or 0))
    print(msg)


@_admin_only
def update_book_action():
    bid = ask("Book ID to update: ", validator=validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print_book_detail(book)
    print("\nPress Enter to keep the current value.")
    title = ask(f"Title [{book.book_name}]: ", validator=validator.validate_book_title, allow_empty=True)
    author = ask(f"Author [{book.auth}]: ", validator=validator.validate_author, allow_empty=True)
    category = ask(f"Category [{book.category or '-'}]: ", validator=validator.validate_category, allow_empty=True)
    publisher = ask(f"Publisher [{book.publisher or '-'}]: ", validator=validator.validate_publisher, allow_empty=True)
    pub_date = ask(f"Publication date [{book.publish_time or '-'}]: ",
                   validator=validator.validate_date, allow_empty=True)
    stock = ask(f"Stock quantity [{book.num_storage}]: ", validator=validator.validate_stock, allow_empty=True)
    changes = {}
    if title:
        changes["book_name"] = title
    if author:
        changes["auth"] = author
    if category:
        changes["category"] = category
    if publisher:
        changes["publisher"] = publisher
    if pub_date:
        changes["publish_time"] = pub_date
    if stock:
        changes["num_storage"] = int(stock)
    if not changes:
        print("No changes were entered.")
        return
    _, msg = book_service.update_book(bid, **changes)
    print(msg)


@_admin_only
def delete_book_action():
    bid = ask("Book ID to delete: ", validator=validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print_book_detail(book)
    if not confirm(f"Delete book '{book.book_name}' ({bid})?"):
        print("Deletion cancelled.")
        return
    _, msg = book_service.delete_book(bid)
    print(msg)


def book_management_menu():
    _open_submenu("BOOK MANAGEMENT", [
        ("1", "l", "List all books", list_books_action),
        ("2", "a", "Add a book", add_book_action),
        ("3", "u", "Update book information", update_book_action),
        ("4", "d", "Delete a book (confirmation required)", delete_book_action),
        ("5", "s", "Search books", search_books_interactive),
        ("6", "t", "Book status and circulation", book_status_interactive),
    ])


# ---------------- Circulation management ----------------

@_admin_only
def active_loans_action():
    loans = query_service.get_active_loans()
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due date", "Status"],
                [[l["StudentId"], l["Name"], l["BookId"], l["BookName"], l["BorrowTime"],
                  l["due_date"], "OVERDUE" if l["overdue"] else "On loan"] for l in loans])


@_admin_only
def reservation_queue_action():
    queue = query_service.get_reservation_queue()
    print_table(["Book ID", "Title", "Queue no.", "Student ID", "Name", "Requested"],
                [[q["BookId"], q["BookName"], q["queue_position"], q["StudentId"], q["Name"],
                  q["requested"]] for q in queue])


@_admin_only
def borrow_on_behalf_action():
    sid = ask("Student ID: ", validator=validator.validate_student_id)
    bid = ask("Book ID: ", validator=validator.validate_book_id)
    _, msg = borrow_service.borrow_book(sid, bid)
    print(msg)


@_admin_only
def return_on_behalf_action():
    sid = ask("Student ID: ", validator=validator.validate_student_id)
    bid = ask("Book ID: ", validator=validator.validate_book_id)
    _, msg = borrow_service.return_book(sid, bid)
    print(msg)


@_admin_only
def cancel_reservation_on_behalf_action():
    sid = ask("Student ID: ", validator=validator.validate_student_id)
    bid = ask("Book ID: ", validator=validator.validate_book_id)
    _, msg = borrow_service.cancel_reservation(sid, bid)
    print(msg)


@_admin_only
def user_records_action():
    sid = ask("Student ID: ", validator=validator.validate_student_id)
    show_records_for(sid)


def circulation_menu():
    _open_submenu("CIRCULATION MANAGEMENT", [
        ("1", "a", "View active loans", active_loans_action),
        ("2", "q", "View reservation queues", reservation_queue_action),
        ("3", "b", "Borrow a book for a user", borrow_on_behalf_action),
        ("4", "r", "Return a book for a user", return_on_behalf_action),
        ("5", "n", "Cancel a user's reservation", cancel_reservation_on_behalf_action),
        ("6", "u", "View a user's circulation records", user_records_action),
    ])


# ---------------- Statistics ----------------

@_admin_only
def show_statistics_action():
    stats = query_service.get_system_statistics()
    print_title("SYSTEM STATISTICS")
    print(f"  Total books          : {stats['total_books']}")
    print(f"  Total users          : {stats['total_users']}")
    print(f"  Current loans        : {stats['active_loans']}")
    print(f"  Current reservations : {stats['reservations']}")
    print("\nLow-stock books (fewer than 3 copies):")
    print_table(["Book ID", "Title", "Stock"],
                [[b["book_id"], b["title"], b["stock"]] for b in stats["low_stock"]])
    print("\nCirculation frequency (most circulated first):")
    print_table(["Book ID", "Title", "Loans"],
                [[c["book_id"], c["title"], c["times"]] for c in stats["circulation"]])


@_admin_only
def chart_circulation_action():
    path = chart_generator.generate_circulation_bar_chart()
    print(f"Chart saved: {path}" if path else "Chart was not generated.")


@_admin_only
def chart_pie_action():
    path = chart_generator.generate_category_pie_chart()
    print(f"Chart saved: {path}" if path else "Chart was not generated.")


@_admin_only
def chart_stock_action():
    path = chart_generator.generate_stock_bar_chart()
    print(f"Chart saved: {path}" if path else "Chart was not generated.")


@_admin_only
def cleanup_charts_action():
    removed = chart_generator.cleanup_old_charts(days=7)
    print(f"Removed {removed} chart file(s) older than 7 days.")


def statistics_menu():
    _open_submenu("SYSTEM STATISTICS AND CHARTS", [
        ("1", "s", "Show system statistics", show_statistics_action),
        ("2", "c", "Generate circulation bar chart", chart_circulation_action),
        ("3", "p", "Generate category pie chart", chart_pie_action),
        ("4", "k", "Generate stock bar chart", chart_stock_action),
        ("5", "x", "Remove charts older than 7 days", cleanup_charts_action),
    ])


# ---------------- Data management ----------------

@_admin_only
def backup_now_action():
    path = backup_service.backup_database()
    print(f"Backup created: {path}" if path else "Backup failed; see logs/system.log.")


@_admin_only
def list_backups_action():
    backups = backup_service.list_backups()
    if not backups:
        print("No backups found.")
    for path in backups:
        print(f"  {path}")


@_admin_only
def restore_action():
    path = ask("Path to backup file (.db): ")
    if not confirm("Restoring replaces the current database (a safety backup is made first)."):
        print("Restore cancelled.")
        return
    if backup_service.restore_database(path):
        print("Database restored successfully.")


@_admin_only
def export_users_action():
    path = import_export_service.export_users_csv()
    print(f"Users exported to: {path}" if path else "Export failed.")


@_admin_only
def export_books_action():
    path = import_export_service.export_books_json()
    print(f"Books exported to: {path}" if path else "Export failed.")


@_admin_only
def import_action():
    path = ask("Path to .json or .csv file: ")
    _, msg = import_export_service.import_file(path)
    print(msg)


def data_menu():
    _open_submenu("DATA BACKUP, IMPORT AND EXPORT", [
        ("1", "b", "Back up database now", backup_now_action),
        ("2", "l", "List backups", list_backups_action),
        ("3", "r", "Restore database from backup", restore_action),
        ("4", "e", "Export users (CSV)", export_users_action),
        ("5", "x", "Export books (JSON)", export_books_action),
        ("6", "i", "Import users/books (JSON or CSV)", import_action),
    ])


# ---------------- Top-level admin menu ----------------

def _regular_functions():
    try:
        run_user_menu()
    except BackToPrevious:
        return


def run_admin_menu():
    if not _is_admin():
        raise BackToPrevious()
    user = auth_service.current_user
    options = [
        ("1", "u", "User management", user_management_menu),
        ("2", "k", "Book management", book_management_menu),
        ("3", "c", "Circulation management", circulation_menu),
        ("4", "s", "System statistics and charts", statistics_menu),
        ("5", "d", "Data backup, import and export", data_menu),
        ("6", "p", "Regular user functions", _regular_functions),
        ("0", "x", "Log out / return to previous menu", _logout),
    ]
    run_menu(f"ADMINISTRATOR MENU - {user.name}", options)


def book_management_menu_entry():
    book_management_menu()
