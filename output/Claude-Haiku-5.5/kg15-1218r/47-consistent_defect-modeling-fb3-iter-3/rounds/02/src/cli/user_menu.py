"""Regular user menu: borrow, return, reserve, history and queries."""

from cli import console
from cli.book_menu import search_books_interactive, show_book_status_interactive
from cli.help_text import show_function_help
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


class UserMenu:
    def __init__(self, user):
        self.user = user

    def run(self):
        if not auth_service.is_logged_in():
            console.print_message(False, "Please log in first.")
            return
        console.run_menu(
            f"Regular User Menu - {self.user.name} ({self.user.student_id})",
            [
                ("1", "Borrow a book"),
                ("2", "Return a book"),
                ("3", "Reserve a book (join queue)"),
                ("4", "Cancel a reservation"),
                ("5", "My circulation history"),
                ("6", "Search books"),
                ("7", "Book status query"),
            ],
            {
                "1": self.borrow,
                "2": self.give_back,
                "3": self.reserve,
                "4": self.cancel_reservation,
                "5": self.history,
                "6": search_books_interactive,
                "7": show_book_status_interactive,
            },
            help_callback=show_function_help,
        )

    def _target_student(self):
        """Regular users may only act on their own student ID; administrators may act on any."""
        sid = console.ask_validated(
            "Student ID (Enter for yourself)", validator.validate_student_id, default=self.user.student_id)
        if self.user.is_admin != 1 and sid != self.user.student_id:
            console.print_message(False, "Permission denied: regular users can only manage their own records.")
            return None
        return sid

    def borrow(self):
        sid = self._target_student()
        if sid is None:
            return
        bid = console.ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(sid, bid)
        console.print_message(ok, message)

    def give_back(self):
        sid = self._target_student()
        if sid is None:
            return
        bid = console.ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.return_book(sid, bid)
        console.print_message(ok, message)

    def reserve(self):
        sid = self._target_student()
        if sid is None:
            return
        bid = console.ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.reserve_book(sid, bid)
        console.print_message(ok, message)

    def cancel_reservation(self):
        sid = self._target_student()
        if sid is None:
            return
        bid = console.ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.cancel_reservation(sid, bid)
        console.print_message(ok, message)

    def history(self):
        sid = self._target_student()
        if sid is None:
            return
        history = borrow_service.get_user_history(sid)
        console.print_subtitle("Currently borrowed")
        console.print_table(
            ["Book ID", "Title", "Borrowed", "Due date", "Status"],
            [[h["book_id"], h["title"], h["borrow_time"], h["due_date"],
              "OVERDUE" if h["overdue"] else "On loan"] for h in history["current"]],
        )
        console.print_subtitle("Past records (returned)")
        console.print_table(
            ["Book ID", "Title", "Borrowed", "Returned"],
            [[h["book_id"], h["title"], h["borrow_time"], h["return_time"]] for h in history["past"]],
        )
        console.print_subtitle("Reservations")
        console.print_table(
            ["Book ID", "Title", "Queue number", "Requested"],
            [[h["book_id"], h["title"], h["queue_number"], h["borrow_time"]] for h in history["reservations"]],
        )
        console.pause()
