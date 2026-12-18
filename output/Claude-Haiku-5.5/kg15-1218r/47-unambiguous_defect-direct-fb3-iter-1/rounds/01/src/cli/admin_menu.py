"""Administrator menus: circulation management and system statistics."""

from cli.actions import (
    book_status_flow,
    borrow_flow,
    history_flow,
    reserve_flow,
    return_flow,
)
from cli.console import ask, confirm, pause, print_banner, print_table
from cli.menu import MenuItem, MenuScreen
from cli.book_menu import BookMenu
from cli.data_menu import DataMenu
from cli.user_menu import UserMenu
from cli.user_mgmt_menu import UserManagementMenu
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _ask_student():
    return ask("Student ID", validator.validate_student_id)


class CirculationMenu(MenuScreen):
    """Circulation management for any student."""

    title = "Circulation Management"

    def build_items(self):
        return [
            MenuItem("1", "b", "Borrow for a student", self._with_student(borrow_flow)),
            MenuItem("2", "r", "Return for a student", self._with_student(return_flow)),
            MenuItem("3", "v", "Reserve for a student", self._with_student(reserve_flow)),
            MenuItem("4", "h", "Student circulation record", self._with_student(history_flow)),
            MenuItem("5", "o", "Overdue loans", self._overdue),
        ]

    @staticmethod
    def _with_student(flow):
        def action():
            sid = _ask_student()
            if sid:
                flow(sid)

        return action

    @staticmethod
    def _overdue():
        print_banner("Overdue Loans")
        rows = borrow_service.get_overdue_loans()
        print_table(
            ["Student ID", "Book ID", "Title", "Borrowed", "Due date"],
            [[r["StudentId"], r["BookId"], r["BookName"], r["BorrowTime"], r["DueDate"]] for r in rows],
        )
        pause()


def statistics_flow():
    stats = stats_service.get_system_statistics()
    print_banner("System Statistics")
    print(f"  Total books        : {stats['books']}")
    print(f"  Total users        : {stats['users']}")
    print(f"  Current loans      : {stats['active_loans']}")
    print(f"  Reservations       : {stats['reservations']}")
    print(f"  Overdue loans      : {stats['overdue']}")
    print("\nBooks with insufficient stock (fewer than 3 copies):")
    print_table(
        ["Book ID", "Title", "Stock"],
        [[r["BookId"], r["BookName"], r["NumStorage"]] for r in stats["low_stock"]],
    )
    print("\nCirculation frequency (highest first):")
    print_table(
        ["Book ID", "Title", "Frequency"],
        [[r["BookId"], r["BookName"], r["Frequency"]] for r in stats["circulation"]],
    )
    if confirm("Generate statistical charts (PNG) now?"):
        paths = chart_generator.generate_all_charts()
        if paths:
            print("Charts saved:")
            for path in paths:
                print(f"  {path}")
        else:
            print("No chart data available yet.")
    pause()


class AdminMenu(MenuScreen):
    """Administrator main menu. Returning from it logs the administrator out."""

    title = "Administrator Menu"
    back_label = "Logout"

    def build_items(self):
        return [
            MenuItem("1", "u", "User management", lambda: UserManagementMenu().run()),
            MenuItem("2", "k", "Book management", lambda: BookMenu().run()),
            MenuItem("3", "c", "Circulation management", lambda: CirculationMenu().run()),
            MenuItem("4", "s", "System statistics and charts", statistics_flow),
            MenuItem("5", "d", "Data import/export and backup", lambda: DataMenu().run()),
            MenuItem("6", "p", "Regular user functions", lambda: UserMenu(back_label="Back").run()),
        ]
