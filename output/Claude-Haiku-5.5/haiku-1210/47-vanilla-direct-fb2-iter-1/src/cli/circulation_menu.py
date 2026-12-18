"""Administrator circulation management: act on behalf of users and monitor loans and queues."""
from cli.console import Menu, MenuItem, ask, print_error, print_info, print_table, show_result
from cli.permissions import require_admin
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _loan_rows(loans):
    return [[l["StudentId"], l["Name"], l["BookId"], l["BookName"], l["BorrowTime"], l["DueDate"],
             "YES" if l["Overdue"] else "no"] for l in loans]


class CirculationMenu:
    def __init__(self):
        self.menu = Menu("Circulation Management", [
            MenuItem("1", "b", "Borrow a book for a user", lambda: self._user_action("borrow")),
            MenuItem("2", "r", "Return a book for a user", lambda: self._user_action("return")),
            MenuItem("3", "v", "Reserve a book for a user", lambda: self._user_action("reserve")),
            MenuItem("4", "l", "View active loans", self.active_loans),
            MenuItem("5", "n", "View reservation queues", self.queues),
            MenuItem("6", "o", "View overdue loans", self.overdue),
            MenuItem("0", "q", "Back to administrator menu", None),
        ])

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    def _user_action(self, action):
        sid = ask("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        if user_service.get_user_by_id(sid) is None:
            print_error("User not found.")
            return None
        bid = ask("Book ID", validator.validate_book_id)
        if bid is None:
            return None
        handlers = {
            "borrow": borrow_service.borrow_book,
            "return": borrow_service.return_book,
            "reserve": borrow_service.reserve_book,
        }
        show_result(handlers[action](sid, bid))
        return None

    def active_loans(self):
        loans = borrow_service.get_active_loans()
        print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Overdue"], _loan_rows(loans))
        print_info(f"{len(loans)} active loan(s).")
        return None

    def queues(self):
        queue = borrow_service.get_reservation_queue()
        print_table(["Queue No.", "Student ID", "Name", "Book ID", "Title"],
                    [[q["QueueNumber"], q["StudentId"], q["Name"], q["BookId"], q["BookName"]] for q in queue])
        return None

    def overdue(self):
        loans = borrow_service.get_overdue_loans()
        print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Overdue"], _loan_rows(loans))
        print_info(f"{len(loans)} overdue loan(s).")
        return None
