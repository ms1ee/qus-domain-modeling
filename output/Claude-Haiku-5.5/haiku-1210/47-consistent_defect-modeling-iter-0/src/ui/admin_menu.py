"""Administrator menus: users, books, circulation, statistics and data management."""
from __future__ import annotations

import getpass

from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.data_service import data_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.forms import (
    ask_new_book,
    ask_search_criteria,
    ask_student_id,
    ask_registration,
    show_book_status,
    show_books,
    show_records,
)
from ui.menu import MenuItem, ask, confirm, pause, print_table, run_menu, show_result
from ui.user_menu import user_menu
from utils.validators import validator


def _operator() -> str:
    return auth_service.operator_id()


# ---------------------------------------------------------------- user management
def _add_user() -> None:
    form = ask_registration()
    if form is None:
        return None
    ok, message = user_service.register_user(*form)
    show_result(ok, message)
    return None


def _list_users() -> None:
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.studentId, u.name, u.role_name, u.tel or "-", u.createTime] for u in users])
    pause()
    return None


def _update_user() -> None:
    student_id = ask_student_id()
    if student_id is None:
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return None
    print(f"Current: {user.name} | {user.role_name} | contact: {user.tel or '-'}")
    name = ask("New name (leave empty to keep)", validator.validate_name, allow_empty=True)
    if name is None:
        return None
    password = getpass.getpass("New password (leave empty to keep): ")
    if password:
        ok, message = validator.validate_password(password)
        if not ok:
            show_result(False, message)
            return None
    tel = ask("New contact (leave empty to keep)",
              lambda value: validator.validate_tel(value, required=True), allow_empty=True)
    if tel is None:
        return None
    ok, message = user_service.update_user(student_id, name=name or None,
                                           password=password or None, tel=tel or None)
    show_result(ok, message)
    return None


def _delete_user() -> None:
    student_id = ask_student_id()
    if student_id is None:
        return None
    if not confirm(f"Delete user {student_id}? This cannot be undone."):
        show_result(False, "Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(student_id, operator_id=_operator())
    show_result(ok, message)
    return None


def _change_role() -> None:
    student_id = ask_student_id()
    if student_id is None:
        return None
    choice = ask("New role: 1 = Administrator, 0 = Regular user",
                 lambda value: (value in ("0", "1"), "Enter 1 or 0."))
    if choice is None:
        return None
    ok, message = user_service.set_user_role(student_id, choice == "1", operator_id=_operator())
    show_result(ok, message)
    return None


def user_management_menu() -> None:
    run_menu("USER MANAGEMENT", [
        MenuItem("a", "Add (register) a user", _add_user),
        MenuItem("l", "List all users", _list_users),
        MenuItem("u", "Update user information", _update_user),
        MenuItem("d", "Delete a user", _delete_user),
        MenuItem("r", "Change user privilege level", _change_role),
    ])
    return None


# ---------------------------------------------------------------- book management
def _add_book() -> None:
    fields = ask_new_book()
    if fields is None:
        return None
    ok, message = book_service.add_book(**fields)
    show_result(ok, message)
    return None


def _update_book() -> None:
    book_id = ask("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return None
    print(f"Current: '{book.title}' by {book.author} | stock {book.numStorage}, "
          f"available {book.numCanBorrow}")
    print("Leave a field empty to keep its current value.")
    title = ask("New title", validator.validate_book_name, allow_empty=True)
    if title is None:
        return None
    author = ask("New author", validator.validate_author, allow_empty=True)
    if author is None:
        return None
    category = ask("New category", validator.validate_category, allow_empty=True)
    if category is None:
        return None
    publisher = ask("New publisher", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return None
    publish_time = ask("New publication date (YYYY-MM-DD)", validator.validate_optional_date, allow_empty=True)
    if publish_time is None:
        return None
    stock = ask("New stock quantity", validator.validate_stock, allow_empty=True)
    if stock is None:
        return None
    ok, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    show_result(ok, message)
    return None


def _delete_book() -> None:
    book_id = ask("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return None
    if not confirm(f"Delete book {book_id}? This cannot be undone."):
        show_result(False, "Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)
    return None


def _search_books() -> None:
    criteria = ask_search_criteria()
    if criteria is None:
        return None
    books = book_service.search_books(**criteria)
    print(f"\n{len(books)} book(s) found.")
    show_books(books)
    pause()
    return None


def _book_status() -> None:
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    status = borrow_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return None
    show_book_status(status)
    pause()
    return None


def _list_books() -> None:
    show_books(book_service.get_all_books())
    pause()
    return None


def book_menu() -> None:
    run_menu("BOOK MANAGEMENT", [
        MenuItem("a", "Add a book", _add_book),
        MenuItem("u", "Update book information", _update_book),
        MenuItem("d", "Delete a book", _delete_book),
        MenuItem("s", "Search books", _search_books),
        MenuItem("v", "View book status & circulation", _book_status),
        MenuItem("l", "List all books", _list_books),
    ])
    return None


# ---------------------------------------------------------------- circulation management
def _active_loans() -> None:
    records = borrow_service.list_active_loans()
    print(f"\n{len(records)} active loan(s), {sum(1 for r in records if r.is_overdue())} overdue.")
    show_records(records)
    pause()
    return None


def _reservations() -> None:
    show_records(borrow_service.list_reservations())
    pause()
    return None


def _borrow_for_user() -> None:
    student_id = ask_student_id()
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, message)
    return None


def _return_for_user() -> None:
    student_id = ask_student_id()
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(student_id, book_id)
    show_result(ok, message)
    return None


def _user_history() -> None:
    student_id = ask_student_id()
    if student_id is None:
        return None
    data = borrow_service.get_user_loans(student_id)
    if data is None:
        show_result(False, "Unable to load the circulation history.")
        return None
    print("\n-- Currently borrowed --")
    show_records(data["borrowed"])
    print("\n-- Reservations --")
    show_records(data["reserved"])
    print("\n-- Past records --")
    show_records(data["history"])
    pause()
    return None


def circulation_menu() -> None:
    run_menu("CIRCULATION MANAGEMENT", [
        MenuItem("l", "List active loans (with overdue flag)", _active_loans),
        MenuItem("v", "List reservation queue", _reservations),
        MenuItem("b", "Borrow a book on behalf of a user", _borrow_for_user),
        MenuItem("r", "Return a book on behalf of a user", _return_for_user),
        MenuItem("h", "Query a user's circulation history", _user_history),
    ])
    return None


# ---------------------------------------------------------------- statistics
def _overview() -> None:
    overview = stats_service.get_overview()
    if overview is None:
        show_result(False, "Unable to compute statistics. Please try again later.")
        return None
    print(f"\nTotal books         : {overview['total_books']}")
    print(f"Total users         : {overview['total_users']}")
    print(f"Total copies        : {overview['total_copies']} (available {overview['available_copies']})")
    print(f"Current loans       : {overview['active_loans']} (overdue {overview['overdue']})")
    print(f"Current reservations: {overview['reservations']}")
    print("\nBooks with insufficient stock (stock below 5):")
    print_table(["Title", "Book ID", "Stock"],
                [[r["title"], r["bookId"], r["stock"]] for r in overview["low_stock"]])
    print("\nCirculation frequency (most circulated first):")
    print_table(["#", "Book ID", "Title", "Times borrowed"],
                [[i, r["bookId"], r["title"], r["count"]]
                 for i, r in enumerate(overview["circulation"], start=1)])
    pause()
    return None


def _charts() -> None:
    paths = stats_service.generate_charts()
    if not paths:
        show_result(False, "No chart could be generated (no circulation data or chart library unavailable).")
        return None
    print("\nCharts saved:")
    for path in paths:
        print(f"  {path}")
    pause()
    return None


def stats_menu() -> None:
    run_menu("SYSTEM STATISTICS", [
        MenuItem("o", "Overview report", _overview),
        MenuItem("c", "Generate statistical charts (PNG)", _charts),
    ])
    return None


# ---------------------------------------------------------------- data management
def _export_users() -> None:
    path = data_service.export_users_csv()
    show_result(bool(path), f"Users exported to {path}" if path else "User export failed.")
    return None


def _export_books() -> None:
    path = data_service.export_books_json()
    show_result(bool(path), f"Books exported to {path}" if path else "Book export failed.")
    return None


def _import_users() -> None:
    path = ask("Path to a JSON or CSV user file")
    if path is None:
        return None
    ok, message = data_service.import_users(path)
    show_result(ok, message)
    return None


def _import_books() -> None:
    path = ask("Path to a JSON or CSV book file")
    if path is None:
        return None
    ok, message = data_service.import_books(path)
    show_result(ok, message)
    return None


def _backup() -> None:
    path = backup_service.create_backup()
    show_result(bool(path), f"Backup created: {path}" if path else "Backup failed. See logs/system.log.")
    return None


def _list_backups() -> None:
    backups = backup_service.list_backups()
    print_table(["#", "Backup file"], [[i, b] for i, b in enumerate(backups, start=1)])
    pause()
    return None


def _restore() -> None:
    backups = backup_service.list_backups()
    if not backups:
        show_result(False, "No backup files found in data/backup.")
        return None
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {path}")
    choice = ask("Backup number to restore",
                 lambda value: (value.isdigit() and 1 <= int(value) <= len(backups),
                                f"Enter a number between 1 and {len(backups)}."))
    if choice is None:
        return None
    if not confirm("Restoring overwrites the current database. Continue?"):
        show_result(False, "Restore cancelled.")
        return None
    ok, message = backup_service.restore_backup(backups[int(choice) - 1])
    show_result(ok, message)
    return None


def data_menu() -> None:
    run_menu("DATA IMPORT / EXPORT / BACKUP", [
        MenuItem("e", "Export user data (CSV)", _export_users),
        MenuItem("j", "Export book data (JSON)", _export_books),
        MenuItem("i", "Import users (JSON or CSV)", _import_users),
        MenuItem("m", "Import books (JSON or CSV)", _import_books),
        MenuItem("b", "Back up database now", _backup),
        MenuItem("l", "List backup files", _list_backups),
        MenuItem("r", "Restore database from backup", _restore),
    ])
    return None


# ---------------------------------------------------------------- administrator main menu
def admin_menu() -> str | None:
    user = auth_service.current_user
    title = f"ADMINISTRATOR MENU - {user.name} ({user.studentId})" if user else "ADMINISTRATOR MENU"
    return run_menu(title, [
        MenuItem("u", "User management", user_management_menu),
        MenuItem("g", "Book management", book_menu),
        MenuItem("c", "Circulation management", circulation_menu),
        MenuItem("t", "System statistics & charts", stats_menu),
        MenuItem("d", "Data import / export / backup", data_menu),
        MenuItem("r", "Regular user functions", user_menu),
        MenuItem("o", "Logout", lambda: "logout"),
    ], back_label="Logout")
