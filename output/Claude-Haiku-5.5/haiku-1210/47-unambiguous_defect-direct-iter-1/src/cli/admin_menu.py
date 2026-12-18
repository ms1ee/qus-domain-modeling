"""Administrator main menu: user, book, circulation, statistics, data and regular functions."""
from cli.book_menu import BookManagementMenu
from cli.console import Menu, confirm, pause, print_header, print_table, require_admin
from cli.data_menu import DataMenu
from cli.user_menu import UserMenu
from cli.user_mgmt_menu import UserManagementMenu
from config.settings import LOW_STOCK_THRESHOLD
from services.circulation_service import circulation_service
from utils.chart_generator import chart_generator

ADMIN_HELP = """
  Administrator functions:
  - User management : list, view, register, update, change permission level, delete.
  - Book management : add, update, delete, search, list, book status.
  - Circulation     : active loans, overdue loans, reservation queues, frequency ranking.
  - Statistics      : totals, low-stock list, frequency ranking, optional PNG charts.
  - Data            : export users (CSV) / books (JSON), import JSON/CSV, backup and restore.
  - Regular functions: borrow, return, reserve, records and search (administrator limit: 10 books).
"""

LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                ("Overdue", "Overdue")]
RESERVATION_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue"),
                       ("StudentId", "Student ID"), ("Name", "Name")]
FREQUENCY_COLUMNS = [("BookName", "Title"), ("BookId", "Book ID"), ("Times", "Times borrowed")]


def _show_active_loans():
    print_header("Active Loans")
    print_table(circulation_service.get_active_loans(), LOAN_COLUMNS)
    pause()


def _show_overdue_loans():
    print_header("Overdue Loans")
    print_table(circulation_service.get_overdue_loans(), LOAN_COLUMNS)
    pause()


def _show_reservations():
    print_header("Reservation Queues")
    print_table(circulation_service.get_reservations(), RESERVATION_COLUMNS)
    pause()


def _show_frequency():
    print_header("Circulation Frequency Ranking")
    print_table(circulation_service.get_circulation_frequency(), FREQUENCY_COLUMNS)
    pause()


def circulation_menu():
    if not require_admin():
        return
    Menu("Circulation Management", [
        ("View active loans", _show_active_loans, "A"),
        ("View overdue loans", _show_overdue_loans, "O"),
        ("View reservation queues", _show_reservations, "R"),
        ("Circulation frequency ranking", _show_frequency, "F"),
    ]).run()


def statistics():
    if not require_admin():
        return
    print_header("System Statistics")
    stats = circulation_service.get_statistics()
    if stats is None:
        print("  Unable to load statistics due to a database error.")
        pause()
        return
    print(f"  Total books       : {stats['total_books']}")
    print(f"  Total users       : {stats['total_users']}")
    print(f"  Current loans     : {stats['active_loans']}")
    print(f"  Reservations      : {stats['active_reservations']}")
    print(f"\n  Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies):")
    print_table(stats["low_stock"], [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock")])
    print("\n  Circulation frequency (most borrowed first):")
    print_table(stats["frequency"], FREQUENCY_COLUMNS)
    if confirm("Generate statistical charts (PNG files in data/charts)?"):
        paths = chart_generator.generate_all_charts()
        if paths:
            for path in paths:
                print(f"  Chart saved: {path}")
        else:
            print("  No charts were generated (no data available or a file error occurred).")
    pause()


class AdminMenu:
    def __init__(self):
        self.menu = Menu("Administrator Menu", [
            ("User management", UserManagementMenu().run, "U"),
            ("Book management", BookManagementMenu().run, "B"),
            ("Circulation management", circulation_menu, "C"),
            ("System statistics", statistics, "S"),
            ("Data export / import / backup", DataMenu().run, "D"),
            ("Regular user functions", UserMenu().run, "R"),
        ], help_text=ADMIN_HELP)

    def run(self):
        if not require_admin():
            return
        self.menu.run()
