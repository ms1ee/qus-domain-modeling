"""Administrator menus: user, book, circulation, statistics and data management."""
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.console import (
    BOOK_COLUMNS,
    LOAN_COLUMNS,
    RESERVATION_COLUMNS,
    USER_COLUMNS,
    ask,
    ask_password,
    ask_yes_no,
    confirm_critical,
    print_header,
    print_table,
    run_menu,
    show_result,
)
from ui.user_menu import run_user_menu, search_books_interactive, show_book_status
from utils.chart_generator import chart_generator
from utils.validators import validator


def _require_admin():
    if not auth_service.is_admin():
        print("Access denied: administrator privileges are required.")
        return False
    return True


def _clean_path(text):
    return text.strip().strip('"').strip("'")


# ----- user management ------------------------------------------------------
def _list_users():
    if not _require_admin():
        return
    users = user_service.get_all_users()
    print(f"Total users: {len(users)}")
    print_table(users, USER_COLUMNS)


def _create_user():
    if not _require_admin():
        return
    sid = ask("Student ID", validator_func=validator.validate_student_id)
    name = ask("Name", validator_func=validator.validate_name)
    password = ask_password("Password (6-20 characters)", validator_func=validator.validate_password)
    tel = ask("Contact (optional)", required=False, validator_func=validator.validate_tel)
    is_admin = ask_yes_no("Grant administrator privileges?")
    ok, msg = user_service.create_user(sid, name, password, tel or None, is_admin)
    show_result(ok, msg)


def _update_user():
    if not _require_admin():
        return
    sid = ask("Student ID of the user to update", validator_func=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    print(f"Current name: {user['Name']} | contact: {user['tel'] or '-'}")
    name = ask("New name (leave empty to keep)", required=False, validator_func=validator.validate_name)
    tel = ask("New contact (leave empty to keep)", required=False, validator_func=validator.validate_tel)
    password = ask_password("New password (leave empty to keep)", validator_func=validator.validate_password,
                            required=False)
    ok, msg = user_service.update_user(sid, name=name or None, password=password or None,
                                       tel=tel or None)
    show_result(ok, msg)


def _delete_user():
    if not _require_admin():
        return
    sid = ask("Student ID of the user to delete", validator_func=validator.validate_student_id)
    if sid == auth_service.current_student_id():
        print("You cannot delete the account you are currently logged in with.")
        return
    if user_service.get_user_by_id(sid) is None:
        print("User not found.")
        return
    if not confirm_critical(f"Deleting user '{sid}' removes their account and history."):
        print("Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    show_result(ok, msg)


def _change_role():
    if not _require_admin():
        return
    sid = ask("Student ID of the user", validator_func=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return
    current = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
    print(f"Current role of '{sid}': {current}")
    make_admin = ask_yes_no("Set this user as an administrator?")
    if not make_admin and not confirm_critical(f"Revoking administrator rights from '{sid}'."):
        print("Change cancelled.")
        return
    ok, msg = user_service.set_admin_role(sid, make_admin)
    show_result(ok, msg)


def run_user_management():
    if not _require_admin():
        return
    options = [
        ("1", "lu", "List all users", _list_users),
        ("2", "cu", "Create a user", _create_user),
        ("3", "uu", "Update user information", _update_user),
        ("4", "du", "Delete a user", _delete_user),
        ("5", "ur", "Change user role (admin rights)", _change_role),
    ]
    run_menu("ADMIN - USER MANAGEMENT", options, back_label="Back to admin menu")


# ----- book management ------------------------------------------------------
def _list_books():
    if not _require_admin():
        return
    books = book_service.get_all_books()
    print(f"Total books: {len(books)}")
    print_table(books, BOOK_COLUMNS)


def _add_book():
    if not _require_admin():
        return
    name = ask("Book title (1-30 characters)", validator_func=validator.validate_book_title)
    bid = ask("Book ID (ISBN recommended, unique)", validator_func=validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print(f"Book ID '{bid}' already exists. Use 'Update book' to modify it.")
        return
    auth = ask("Author (1-20 characters)", validator_func=validator.validate_author)
    category = ask("Category (optional)", required=False, validator_func=validator.validate_category)
    publisher = ask("Publisher (optional)", required=False, validator_func=validator.validate_publisher)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", required=False,
                       validator_func=validator.validate_date)
    stock = ask("Stock quantity", required=False, default="0", validator_func=validator.validate_stock)
    ok, msg = book_service.add_book(name, bid, auth, category or None, publisher or None,
                                    publish_time or None, int(stock))
    show_result(ok, msg)


def _update_book():
    if not _require_admin():
        return
    bid = ask("Book ID to update", validator_func=validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("Book not found.")
        return
    print(f"Current: title={book['BookName']}, author={book['Auth']}, category={book['Category'] or '-'}, "
          f"publisher={book['Publisher'] or '-'}, published={book['PublishTime'] or '-'}, "
          f"stock={book['NumStorage']}")
    print("Leave a field empty to keep its current value.")
    name = ask("New title", required=False, validator_func=validator.validate_book_title)
    author = ask("New author", required=False, validator_func=validator.validate_author)
    category = ask("New category", required=False, validator_func=validator.validate_category)
    publisher = ask("New publisher", required=False, validator_func=validator.validate_publisher)
    publish_time = ask("New publication date YYYY-MM-DD", required=False,
                       validator_func=validator.validate_date)
    stock = ask("New total stock", required=False, validator_func=validator.validate_stock)
    ok, msg = book_service.update_book(
        bid,
        book_name=name or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock) if stock else None,
    )
    show_result(ok, msg)


def _delete_book():
    if not _require_admin():
        return
    bid = ask("Book ID to delete", validator_func=validator.validate_book_id)
    if book_service.get_book_by_id(bid) is None:
        print("Book not found.")
        return
    if not confirm_critical(f"Deleting book '{bid}' removes its record permanently."):
        print("Deletion cancelled.")
        return
    ok, msg = book_service.delete_book(bid)
    show_result(ok, msg)


def _admin_book_status():
    if not _require_admin():
        return
    show_book_status(show_borrowers=True)


def _admin_search():
    if not _require_admin():
        return
    search_books_interactive()


def run_book_management():
    if not _require_admin():
        return
    options = [
        ("1", "lb", "List all books", _list_books),
        ("2", "sb", "Search books", _admin_search),
        ("3", "ab", "Add a book", _add_book),
        ("4", "ub", "Update a book", _update_book),
        ("5", "db", "Delete a book", _delete_book),
        ("6", "bs", "Book status and borrowers", _admin_book_status),
    ]
    run_menu("ADMIN - BOOK MANAGEMENT", options, back_label="Back to admin menu")


# ----- circulation management -------------------------------------------------
def _view_loans():
    if not _require_admin():
        return
    loans = borrow_service.get_active_loans()
    print(f"Active loans: {len(loans)} (overdue: {sum(1 for l in loans if l['Overdue'])})")
    print_table(loans, LOAN_COLUMNS)


def _view_reservations():
    if not _require_admin():
        return
    print_table(borrow_service.get_reservations(), RESERVATION_COLUMNS)


def _borrow_for_user():
    if not _require_admin():
        return
    sid = ask("Student ID", validator_func=validator.validate_student_id)
    bid = ask("Book ID", validator_func=validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(sid, bid)
    show_result(ok, msg)


def _return_for_user():
    if not _require_admin():
        return
    sid = ask("Student ID", validator_func=validator.validate_student_id)
    bid = ask("Book ID", validator_func=validator.validate_book_id)
    ok, msg = borrow_service.return_book(sid, bid)
    show_result(ok, msg)


def run_circulation_management():
    if not _require_admin():
        return
    options = [
        ("1", "al", "View active loans", _view_loans),
        ("2", "rq", "View reservation queues", _view_reservations),
        ("3", "bo", "Borrow a book for a user", _borrow_for_user),
        ("4", "ro", "Return a book for a user", _return_for_user),
    ]
    run_menu("ADMIN - CIRCULATION MANAGEMENT", options, back_label="Back to admin menu")


# ----- statistics -------------------------------------------------------------
def _show_summary():
    if not _require_admin():
        return
    s = stats_service.get_summary()
    print_header("SYSTEM SUMMARY")
    print(f"Total books          : {s['total_books']}")
    print(f"Total users          : {s['total_users']}")
    print(f"Current loans        : {s['active_loans']} (overdue: {s['overdue_loans']})")
    print(f"Current reservations : {s['reservations']}")
    print(f"Total copies         : {s['total_copies']}")
    print(f"Available copies     : {s['available_copies']}")
    print(f"Copies on loan       : {s['on_loan_copies']}")


def _low_stock():
    if not _require_admin():
        return
    rows = stats_service.get_low_stock_books()
    print_header("BOOKS WITH INSUFFICIENT STOCK (fewer than 3 available)")
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"),
                       ("NumCanBorrow", "Current stock")])


def _circulation_frequency():
    if not _require_admin():
        return
    rows = stats_service.get_circulation_frequency()
    print_header("CIRCULATION FREQUENCY (most borrowed first)")
    print_table(rows, [("BookId", "Book ID"), ("BookName", "Title"), ("times", "Times borrowed")])


def _generate_charts():
    if not _require_admin():
        return
    freq = stats_service.get_circulation_frequency()
    summary = stats_service.get_summary()
    bar_path = chart_generator.generate_circulation_chart(freq)
    pie_path = chart_generator.generate_inventory_pie_chart(summary["available_copies"],
                                                            summary["on_loan_copies"])
    for label, path in (("Circulation bar chart", bar_path), ("Inventory pie chart", pie_path)):
        if path:
            print(f"{label} saved to: {path}")
        else:
            print(f"{label} could not be generated (no data or a file error).")


def run_statistics():
    if not _require_admin():
        return
    options = [
        ("1", "ss", "System summary", _show_summary),
        ("2", "ls", "Books with insufficient stock", _low_stock),
        ("3", "cf", "Circulation frequency ranking", _circulation_frequency),
        ("4", "gc", "Generate statistical charts (PNG)", _generate_charts),
    ]
    run_menu("ADMIN - SYSTEM STATISTICS", options, back_label="Back to admin menu")


# ----- data import/export and backup ----------------------------------------
def _export_users():
    if not _require_admin():
        return
    path = ask("Output file path (optional, default in data/export)", required=False)
    ok, msg = data_io_service.export_users_csv(_clean_path(path) or None)
    show_result(ok, msg)


def _export_books():
    if not _require_admin():
        return
    path = ask("Output file path (optional, default in data/export)", required=False)
    ok, msg = data_io_service.export_books_json(_clean_path(path) or None)
    show_result(ok, msg)


def _import_users():
    if not _require_admin():
        return
    path = _clean_path(ask("Path to users file (.json or .csv)"))
    ok, msg = data_io_service.import_users(path)
    show_result(ok, msg)


def _import_books():
    if not _require_admin():
        return
    path = _clean_path(ask("Path to books file (.json or .csv)"))
    ok, msg = data_io_service.import_books(path)
    show_result(ok, msg)


def _backup_now():
    if not _require_admin():
        return
    path = backup_service.backup_database()
    if path:
        print(f"Backup created: {path}")
    else:
        print("Backup failed. See logs/system.log for details.")


def _list_backups():
    if not _require_admin():
        return
    backups = backup_service.list_backups()
    if not backups:
        print(f"No backups found in {FILE_PATHS['backup_dir']}.")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")


def _restore_backup():
    if not _require_admin():
        return
    backups = backup_service.list_backups()
    if backups:
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
    choice = _clean_path(ask("Backup number from the list, or a full file path"))
    if choice.isdigit() and backups and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice
    if not confirm_critical("Restoring replaces the current database. A safety backup is made first."):
        print("Restore cancelled.")
        return
    ok = backup_service.restore_database(path)
    show_result(ok, "Database restored from backup." if ok else
                "Restore failed. The file may be missing or invalid.")


def run_data_management():
    if not _require_admin():
        return
    options = [
        ("1", "eu", "Export users to CSV", _export_users),
        ("2", "eb", "Export books to JSON", _export_books),
        ("3", "iu", "Import users (JSON or CSV)", _import_users),
        ("4", "ib", "Import books (JSON or CSV)", _import_books),
        ("5", "bk", "Create database backup now", _backup_now),
        ("6", "lk", "List database backups", _list_backups),
        ("7", "rr", "Restore database from backup", _restore_backup),
    ]
    run_menu("ADMIN - DATA IMPORT / EXPORT AND BACKUP", options, back_label="Back to admin menu")


# ----- admin root ------------------------------------------------------------
def run_admin_menu():
    if not _require_admin():
        return
    user = auth_service.current_user or {}
    options = [
        ("1", "um", "User management", run_user_management),
        ("2", "bm", "Book management", run_book_management),
        ("3", "cm", "Circulation management", run_circulation_management),
        ("4", "st", "System statistics", run_statistics),
        ("5", "de", "Data import / export and backup", run_data_management),
        ("6", "uf", "Regular user functions", run_user_menu),
    ]
    run_menu(f"ADMINISTRATOR MENU - {user.get('Name', '')} ({user.get('StudentId', '')})",
             options, back_label="Logout")
