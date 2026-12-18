"""Administrator menu: user/book/circulation management, statistics, data and backups."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from ui import circulation_ui
from ui.book_ui import open_book_management
from ui.console import (
    admin_only, ask, pause, print_error, print_header, print_info, print_ok, print_table,
)
from ui.data_ui import open_backup_management, open_data_management
from ui.menu import Menu, MenuOption
from ui.user_menu import UserMenu
from ui.user_ui import open_user_management


@admin_only
def statistics_flow():
    summary = stats_service.get_summary()
    print_header("SYSTEM STATISTICS")
    print(f"Total books         : {summary['total_books']}")
    print(f"Total users         : {summary['total_users']}")
    print(f"Current loans       : {summary['active_loans']}")
    print(f"Current reservations: {summary['active_reservations']}")
    print(f"\nLow-stock books (stock less than {LOW_STOCK_THRESHOLD}):")
    print_table(summary["low_stock"], [("BookId", "Book ID"), ("BookName", "Title"),
                                       ("NumStorage", "Stock")])
    print("\nCirculation frequency (most circulated first):")
    print_table(summary["circulation"], [("BookId", "Book ID"), ("BookName", "Title"),
                                         ("Times", "Times circulated")])
    if ask("Generate statistical charts now (saved to data/charts)? (y/N): ").lower() in ("y", "yes"):
        paths = stats_service.generate_charts()
        if paths:
            for path in paths:
                print_ok(f"Chart saved: {path}")
        else:
            print_error("No charts were generated (no data or a plotting error occurred).")
    pause()


@admin_only
def list_active_loans_flow():
    print_header("ALL ACTIVE LOANS")
    loans = borrow_service.get_all_active_loans()
    print_table(loans, [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                        ("BookName", "Title"), ("BorrowTime", "Borrow date"),
                        ("DueDate", "Due date"), ("Status", "Status")])
    pause()


def open_circulation_management():
    @admin_only
    def _open():
        Menu(
            "CIRCULATION MANAGEMENT",
            [
                MenuOption("1", "o", "Borrow a book for a student", circulation_ui.borrow_flow),
                MenuOption("2", "i", "Return a book for a student", circulation_ui.return_flow),
                MenuOption("3", "r", "Reserve a book for a student", circulation_ui.reserve_flow),
                MenuOption("4", "c", "Cancel a student's reservation", circulation_ui.cancel_reservation_flow),
                MenuOption("5", "m", "View a student's circulation records", circulation_ui.records_flow),
                MenuOption("6", "l", "List all active loans", list_active_loans_flow),
            ],
        ).run()
    _open()


class AdminMenu:
    """Main administrator screen."""

    def __init__(self):
        self.menu = Menu(
            "ADMINISTRATOR MENU",
            [
                MenuOption("1", "u", "User management", open_user_management),
                MenuOption("2", "k", "Book management", open_book_management),
                MenuOption("3", "c", "Circulation management", open_circulation_management),
                MenuOption("4", "s", "System statistics and charts", statistics_flow),
                MenuOption("5", "d", "Data import / export", open_data_management),
                MenuOption("6", "g", "Backup and recovery", open_backup_management),
                MenuOption("7", "a", "My account (regular user functions)", self.my_account),
            ],
        )

    def run(self):
        if not circulation_ui.ensure_admin_or_message():
            return
        self.menu.run()

    @staticmethod
    def my_account():
        UserMenu().run()
