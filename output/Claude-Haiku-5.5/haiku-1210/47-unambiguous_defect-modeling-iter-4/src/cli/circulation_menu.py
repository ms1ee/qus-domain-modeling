"""Circulation management and system statistics (administrator)."""
from cli.menu import Menu, MenuOption
from cli.prompts import ask_validated, print_header, print_result, print_table
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from utils.validators import validator

LOAN_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("StudentId", "Student ID"),
    ("UserName", "Name"),
    ("BorrowTime", "Borrowed"),
    ("DueDate", "Due date"),
    ("Status", "Status"),
]


def _ask_ids():
    sid = ask_validated("Student ID: ", validator.validate_student_id)
    bid = ask_validated("Book ID: ", validator.validate_book_id)
    return sid, bid


def borrow_on_behalf_action():
    sid, bid = _ask_ids()
    print_result(*borrow_service.borrow_book(sid, bid))
    return None


def return_on_behalf_action():
    sid, bid = _ask_ids()
    print_result(*borrow_service.return_book(sid, bid))
    return None


def cancel_reservation_on_behalf_action():
    sid, bid = _ask_ids()
    print_result(*borrow_service.cancel_reservation(sid, bid))
    return None


def active_loans_action():
    print_table(borrow_service.get_all_active_loans(), LOAN_COLUMNS)
    return None


def overdue_loans_action():
    print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)
    return None


def reservation_queue_action():
    from services.book_service import book_service
    bid = ask_validated("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        return None
    print_table(status["queue"], [("BookingState", "Queue"), ("StudentId", "Student ID"), ("UserName", "Name")])
    return None


def make_circulation_menu() -> Menu:
    return Menu(
        "Circulation Management",
        [
            MenuOption("1", "b", "Borrow a book for a user", borrow_on_behalf_action),
            MenuOption("2", "r", "Return a book for a user", return_on_behalf_action),
            MenuOption("3", "c", "Cancel a user's reservation", cancel_reservation_on_behalf_action),
            MenuOption("4", "l", "Active loans", active_loans_action),
            MenuOption("5", "o", "Overdue loans", overdue_loans_action),
            MenuOption("6", "q", "Reservation queue for a book", reservation_queue_action),
        ],
        required_role="admin",
    )


def overview_action():
    overview = stats_service.get_overview()
    print_header("System overview")
    print(f"Total books          : {overview['total_books']}")
    print(f"Total users          : {overview['total_users']}")
    print(f"Current loans        : {overview['active_loans']}")
    print(f"Current reservations : {overview['reservations']}")
    print(f"Total copies         : {overview['total_copies']}")
    print(f"Available copies     : {overview['available_copies']}")
    return None


def low_stock_action():
    print_header("Books with insufficient stock (fewer than 3 copies)")
    print_table(
        stats_service.get_low_stock_books(),
        [("BookId", "Book ID"), ("BookName", "Title"), ("NumStorage", "Current stock")],
    )
    return None


def frequency_action():
    print_header("Circulation frequency (highest first)")
    print_table(
        stats_service.get_circulation_frequency(),
        [("BookId", "Book ID"), ("BookName", "Title"), ("times", "Circulation count")],
    )
    return None


def category_action():
    print_header("Books per category")
    print_table(stats_service.get_category_distribution(), [("category", "Category"), ("count", "Books")])
    return None


def charts_action():
    from utils.chart_generator import chart_generator
    paths = stats_service.generate_charts()
    if not paths:
        print_result(False, "No charts were generated (no data or a file error occurred; see the log).")
        return None
    for path in paths:
        print_result(True, f"Chart saved: {path}")
    removed = chart_generator.cleanup_old_charts(max_age_days=30)
    if removed:
        print(f"Removed {removed} outdated chart file(s) older than 30 days.")
    return None


def make_stats_menu() -> Menu:
    return Menu(
        "System Statistics",
        [
            MenuOption("1", "o", "System overview", overview_action),
            MenuOption("2", "l", "Low-stock books (fewer than 3 copies)", low_stock_action),
            MenuOption("3", "f", "Circulation frequency", frequency_action),
            MenuOption("4", "c", "Category distribution", category_action),
            MenuOption("5", "g", "Generate statistical charts (PNG)", charts_action),
        ],
        required_role="admin",
    )
