"""Administrator circulation management and system statistics menus."""
from cli.display import (LOW_STOCK_COLUMNS, FREQUENCY_COLUMNS, OVERDUE_COLUMNS, LOAN_COLUMNS,
                         RETURNED_COLUMNS, RESERVATION_COLUMNS, print_table, print_user_detail)
from cli.menu_utils import Menu, MenuItem, ask_valid, pause, print_result, print_title
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.validators import validator


def _admin_guard():
    if not auth_service.is_admin():
        print_result(False, "Access denied: administrator privileges required.")
        return False
    return True


def _ask_pair():
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    bid = ask_valid("Book ID", validator.validate_book_id)
    if bid is None:
        return None
    return sid, bid


class CirculationMenu:
    def __init__(self):
        self.menu = Menu("CIRCULATION MANAGEMENT", [
            MenuItem("1", "b", "Borrow a book for a student", self.borrow),
            MenuItem("2", "r", "Return a book for a student", self.return_book),
            MenuItem("3", "v", "Reserve a book for a student", self.reserve),
            MenuItem("4", "c", "Cancel a student's reservation", self.cancel),
            MenuItem("5", "h", "View a student's circulation history", self.history),
            MenuItem("6", "o", "View overdue loans", self.overdue),
            MenuItem("0", "q", "Back", None, back=True),
        ])

    def run(self):
        if _admin_guard():
            self.menu.run()

    def _run_pair_action(self, title, action):
        print_title(title)
        pair = _ask_pair()
        if pair is None:
            print("Cancelled.")
        else:
            ok, msg = action(*pair)
            print_result(ok, msg)
        pause()

    def borrow(self):
        self._run_pair_action("BORROW FOR STUDENT", borrow_service.borrow_book)

    def return_book(self):
        self._run_pair_action("RETURN FOR STUDENT", borrow_service.return_book)

    def reserve(self):
        self._run_pair_action("RESERVE FOR STUDENT", borrow_service.reserve_book)

    def cancel(self):
        self._run_pair_action("CANCEL RESERVATION", borrow_service.cancel_reservation)

    def history(self):
        print_title("STUDENT CIRCULATION HISTORY")
        sid = ask_valid("Student ID", validator.validate_student_id)
        if sid is None:
            print("Cancelled.")
        else:
            user = user_service.get_user_by_id(sid)
            if user is None:
                print_result(False, "User not found.")
            else:
                print_user_detail(user)
                history = borrow_service.get_user_history(sid)
                if history is None:
                    print_result(False, "Could not load the history.")
                else:
                    print("\nCurrently borrowed:")
                    print_table(LOAN_COLUMNS, history["current"])
                    print("\nReservations:")
                    print_table(RESERVATION_COLUMNS, history["reservations"])
                    print("\nPast records:")
                    print_table(RETURNED_COLUMNS, history["returned"])
        pause()

    def overdue(self):
        print_title("OVERDUE LOANS")
        print_table(OVERDUE_COLUMNS, borrow_service.get_overdue_loans())
        pause()


class StatsMenu:
    def __init__(self):
        self.menu = Menu("SYSTEM STATISTICS", [
            MenuItem("1", "o", "Overview (totals, loans, reservations)", self.overview),
            MenuItem("2", "l", "Books with insufficient stock", self.low_stock),
            MenuItem("3", "f", "Circulation frequency ranking", self.frequency),
            MenuItem("4", "g", "Generate statistical charts (PNG)", self.charts),
            MenuItem("0", "q", "Back", None, back=True),
        ])

    def run(self):
        if _admin_guard():
            self.menu.run()

    def overview(self):
        print_title("SYSTEM OVERVIEW")
        data = stats_service.get_overview()
        labels = [
            ("Total books (titles)", "total_books"),
            ("Total copies in stock", "total_copies"),
            ("Copies available", "available_copies"),
            ("Total users", "total_users"),
            ("Current loans", "active_loans"),
            ("Current reservations", "active_reservations"),
            ("Overdue loans", "overdue_loans"),
        ]
        for label, key in labels:
            print(f"  {label:<24}: {data[key]}")
        pause()

    def low_stock(self):
        print_title("BOOKS WITH INSUFFICIENT STOCK")
        print_table(LOW_STOCK_COLUMNS, stats_service.get_low_stock_books())
        pause()

    def frequency(self):
        print_title("CIRCULATION FREQUENCY")
        print_table(FREQUENCY_COLUMNS, stats_service.get_circulation_frequency())
        pause()

    def charts(self):
        print_title("STATISTICAL CHARTS")
        paths = stats_service.generate_charts()
        for key, label in (("bar", "Bar chart (circulation frequency)"), ("pie", "Pie chart (loan status)")):
            if paths[key]:
                print_result(True, f"{label} saved to {paths[key]}")
            else:
                print_result(False, f"{label} could not be generated (no data or an error occurred).")
        pause()
