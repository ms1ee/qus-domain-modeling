"""Regular user menu: borrow, return, reserve and query."""

from cli.actions import (
    book_status_flow,
    borrow_flow,
    history_flow,
    reserve_flow,
    return_flow,
    search_flow,
)
from cli.menu import MenuItem, MenuScreen
from services.auth_service import auth_service


def _current_student():
    user = auth_service.current_user
    if not user:
        print("Please log in first.")
        return None
    return user["StudentId"]


class QueryMenu(MenuScreen):
    """Query sub-menu: personal circulation history, book search and book status."""

    title = "Query Menu"
    back_label = "Back"

    def __init__(self, student_id):
        self.student_id = student_id

    def build_items(self):
        return [
            MenuItem("1", "m", "My circulation record", lambda: history_flow(self.student_id)),
            MenuItem("2", "s", "Search books", search_flow),
            MenuItem("3", "d", "Book status details", book_status_flow),
        ]


class UserMenu(MenuScreen):
    """Menu for regular users (also reachable by administrators)."""

    title = "Regular User Menu"

    def __init__(self, back_label="Logout"):
        self.back_label = back_label

    def build_items(self):
        return [
            MenuItem("1", "b", "Borrow a book", self._borrow),
            MenuItem("2", "r", "Return a book", self._return),
            MenuItem("3", "v", "Reserve a book", self._reserve),
            MenuItem("4", "q", "Query (record, search, status)", self._query),
        ]

    def _borrow(self):
        sid = _current_student()
        if sid:
            borrow_flow(sid)

    def _return(self):
        sid = _current_student()
        if sid:
            return_flow(sid)

    def _reserve(self):
        sid = _current_student()
        if sid:
            reserve_flow(sid)

    def _query(self):
        sid = _current_student()
        if sid:
            QueryMenu(sid).run()
