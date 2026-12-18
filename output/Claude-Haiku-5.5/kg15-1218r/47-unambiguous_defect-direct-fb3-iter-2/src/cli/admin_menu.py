"""Administrator main menu with circulation management and system statistics."""
from cli.book_menu import book_management_menu
from cli.data_menu import data_menu
from cli.menu_helpers import Menu, confirm, print_banner, print_table, prompt_valid, require_permission
from cli.user_management_menu import user_management_menu
from cli.user_menu import UserMenu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from services.stats_service import stats_service
from utils.validators import validator


def _ask_student():
    return prompt_valid("Student ID of the user", validator.validate_student_id)


def _ask_book():
    return prompt_valid("Book ID", validator.validate_book_id)


def _borrow_for_user():
    sid = _ask_student()
    if sid is None:
        return
    book_id = _ask_book()
    if book_id is None:
        return
    _ok, msg = borrow_service.borrow_book(sid, book_id)
    print(msg)


def _return_for_user():
    sid = _ask_student()
    if sid is None:
        return
    book_id = _ask_book()
    if book_id is None:
        return
    _ok, msg = borrow_service.return_book(sid, book_id)
    print(msg)


def _reserve_for_user():
    sid = _ask_student()
    if sid is None:
        return
    book_id = _ask_book()
    if book_id is None:
        return
    _ok, msg = borrow_service.reserve_book(sid, book_id)
    print(msg)


def _list_active_loans():
    rows = query_service.get_all_active_loans()
    print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                       ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                       ("DueDate", "Due date"), ("Status", "Status")])


def circulation_menu():
    if not require_permission("circulation_management"):
        return
    Menu("Circulation Management", [
        ("Borrow a book for a user", "b", _borrow_for_user),
        ("Return a book for a user", "r", _return_for_user),
        ("Reserve a book for a user", "v", _reserve_for_user),
        ("List all active loans", "l", _list_active_loans),
    ]).run()


def _show_summary():
    summary = stats_service.get_summary()
    print_banner("System Statistics")
    print(f"Total books          : {summary['total_books']}")
    print(f"Total users          : {summary['total_users']}")
    print(f"Active loans         : {summary['active_loans']}")
    print(f"Overdue loans        : {summary['overdue_loans']}")
    print(f"Books in reservation : {summary['reservations']}")
    print(f"Low-stock titles     : {summary['low_stock_count']}")


def _show_low_stock():
    print_banner("Books with insufficient stock (current stock below 3)")
    print_table(stats_service.get_low_stock_books(),
                [("BookId", "Book ID"), ("BookName", "Title"),
                 ("NumCanBorrow", "Current stock"), ("NumStorage", "Total copies")])


def _show_frequency():
    print_banner("Circulation frequency (most circulated first)")
    print_table(stats_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Frequency", "Times circulated")])


def _generate_charts():
    paths = stats_service.generate_charts()
    if not paths:
        print("No chart was generated (there may be no circulation or category data yet).")
        return
    for path in paths:
        print(f"Chart saved: {path}")


def _cleanup_charts():
    removed = stats_service.cleanup_charts()
    print(f"Removed {removed} outdated chart file(s).")


def statistics_menu():
    if not require_permission("system_statistics"):
        return
    Menu("System Statistics and Charts", [
        ("Overall summary", "s", _show_summary),
        ("Low-stock books", "l", _show_low_stock),
        ("Circulation frequency ranking", "f", _show_frequency),
        ("Generate charts (PNG in data/charts)", "c", _generate_charts),
        ("Remove outdated charts", "x", _cleanup_charts),
    ]).run()


class AdminMenu:
    """Administrator main menu."""

    def run(self):
        user = auth_service.current_user or {}
        Menu(f"Administrator Menu - {user.get('Name', '')}", [
            ("User management", "u", user_management_menu),
            ("Book management", "k", book_management_menu),
            ("Circulation management", "c", circulation_menu),
            ("System statistics and charts", "t", statistics_menu),
            ("Data export, import and backup", "d", data_menu),
            ("Regular user functions", "f", UserMenu().run),
        ]).run()
