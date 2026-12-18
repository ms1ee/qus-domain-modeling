"""Regular user menu: borrow, return, reserve and query."""
from cli.console import (
    ask, confirm, print_book_detail, print_book_table, print_error, print_info,
    print_success, print_table, run_menu, show_help, USER_HELP,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

SEARCH_HELP = """\
Search options
  Title  : fuzzy match, returns every book whose title contains the keyword.
  Author : exact author name match.
  Category : exact category match.
  Book ID : exact unique book ID.
  Publisher : exact publisher match.
  All : list the whole catalogue."""


def _require_login():
    if auth_service.current_user is None:
        print_error("Authentication required. Please log in first.")
        return False
    return True


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def borrow_action():
    if not _require_login():
        return None
    book_id = ask("Book ID (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.borrow_book(auth_service.current_user.studentId, book_id))
    return None


def return_action():
    if not _require_login():
        return None
    book_id = ask("Book ID to return (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.return_book(auth_service.current_user.studentId, book_id))
    return None


def reserve_action():
    if not _require_login():
        return None
    book_id = ask("Book ID to reserve (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.reserve_book(auth_service.current_user.studentId, book_id))
    return None


def cancel_action():
    if not _require_login():
        return None
    book_id = ask("Book ID of reservation to cancel (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.cancel_reservation(auth_service.current_user.studentId, book_id))
    return None


def _print_results(books):
    print_info(f"{len(books)} book(s) found.")
    print_book_table(books)


def _search_title():
    keyword = ask("Title keyword (/back to cancel)", validator.validate_book_name)
    if keyword is not None:
        _print_results(book_service.search_by_title(keyword))


def _search_author():
    author = ask("Author name (/back to cancel)", validator.validate_author)
    if author is not None:
        _print_results(book_service.search_by_author(author))


def _search_category():
    category = ask("Category (/back to cancel)", validator.validate_category)
    if category is not None:
        _print_results(book_service.search_by_category(category))


def _search_book_id():
    book_id = ask("Book ID (/back to cancel)", validator.validate_book_id)
    if book_id is not None:
        _print_results(book_service.search_by_book_id(book_id))


def _search_publisher():
    publisher = ask("Publisher (/back to cancel)", validator.validate_publisher)
    if publisher is not None:
        _print_results(book_service.search_by_publisher(publisher))


def _search_all():
    _print_results(book_service.get_all_books())


def search_books_menu():
    options = [
        (("1", "title"), "Fuzzy search by title", _search_title),
        (("2", "author"), "Exact search by author", _search_author),
        (("3", "category"), "Filter by category", _search_category),
        (("4", "id"), "Exact search by book ID", _search_book_id),
        (("5", "publisher"), "Search by publisher", _search_publisher),
        (("6", "all"), "List all books", _search_all),
    ]
    return run_menu("BOOK SEARCH", options, help_text=SEARCH_HELP)


def history_action():
    if not _require_login():
        return None
    student_id = auth_service.current_user.studentId
    history = borrow_service.get_circulation_history(student_id)
    print_info("Currently borrowed:")
    print_table(["Book ID", "Title", "Borrowed", "Due", "Status"],
                [[r["book_id"], r["title"], r["borrow_time"], r["due_date"], r["status"]]
                 for r in history["borrowed"]])
    print_info("Reservations (waiting queue):")
    print_table(["Book ID", "Title", "Queue #", "Requested"],
                [[r["book_id"], r["title"], r["queue"], r["requested"]]
                 for r in history["reserved"]])
    print_info("Returned history:")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["book_id"], r["title"], r["borrow_time"], r["return_time"]]
                 for r in history["returned"]])
    return None


def status_action():
    if not _require_login():
        return None
    book_id = ask("Book ID (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    status = book_service.get_circulation_status(book_id)
    if status is None:
        print_error("Book not found.")
        return None
    print_book_detail(status["book"])
    print_info("Borrowers:")
    print_table(["Student ID", "Name", "Borrowed", "Returned"],
                [[r["student_id"], r["name"], str(r["borrow_time"])[:10],
                  str(r["return_time"])[:10] if r["return_time"] else "-"]
                 for r in status["borrowers"]])
    print_info("Reservation queue:")
    print_table(["Queue #", "Student ID", "Name"],
                [[r["booking_state"], r["student_id"], r["name"]]
                 for r in status["reservations"]])
    return None


def run():
    """Show the reader menu. Returns None when going back, or 'exit'."""
    if not _require_login():
        return None
    options = [
        (("1", "borrow"), "Borrow a book", borrow_action),
        (("2", "return"), "Return a book", return_action),
        (("3", "reserve"), "Reserve an out-of-stock book", reserve_action),
        (("4", "cancel"), "Cancel a reservation", cancel_action),
        (("5", "search"), "Search books", search_books_menu),
        (("6", "history"), "My circulation history", history_action),
        (("7", "status"), "Book status", status_action),
    ]
    name = auth_service.current_user.name
    return run_menu(f"READER MENU - {name}", options,
                    back_label="Back / log out", help_text=USER_HELP)
