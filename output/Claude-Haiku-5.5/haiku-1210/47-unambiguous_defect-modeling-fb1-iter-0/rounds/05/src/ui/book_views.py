"""Book search, listing and status views shared by user and administrator menus."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import ask, pause, print_book_detail, print_books, print_header, print_table, run_menu
from utils.validators import validator
from ui.forms import not_empty


def _show_books(books):
    if books is None:
        print("  The search could not be completed. See the system log for details.")
    else:
        print_books(books)
        print(f"  {len(books)} book(s) found.")
    pause()


def search_by_title():
    keyword = ask("Keyword in title (partial match)", not_empty)
    if keyword is None:
        return
    _show_books(book_service.search_by_title(keyword))


def search_by_author():
    author = ask("Author name (exact match)", validator.validate_author)
    if author is None:
        return
    _show_books(book_service.search_by_author(author))


def search_by_category():
    category = ask("Category (exact)", not_empty)
    if category is None:
        return
    _show_books(book_service.search_by_category(category))


def search_by_book_id():
    book_id = ask("Book ID (exact)", validator.validate_book_id)
    if book_id is None:
        return
    _show_books(book_service.search_by_book_id(book_id))


def search_by_publisher():
    publisher = ask("Publisher (exact)", not_empty)
    if publisher is None:
        return
    _show_books(book_service.search_by_publisher(publisher))


def list_all_books():
    _show_books(book_service.get_all_books())


def search_books_menu():
    run_menu("BOOK SEARCH", [
        ("t", "Search by title (fuzzy)", search_by_title),
        ("a", "Search by author (exact)", search_by_author),
        ("c", "Filter by category", search_by_category),
        ("i", "Search by book ID (exact)", search_by_book_id),
        ("p", "Search by publisher", search_by_publisher),
        ("l", "List all books", list_all_books),
    ], back_label="Back")


def book_status_flow():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        pause()
        return
    print_header("BOOK STATUS")
    print_book_detail(status["book"])
    rows = []
    for record in status["records"]:
        if record["BorrowState"]:
            state = "Borrowed"
        elif record["BookingState"]:
            state = f"Reserved (queue {record['BookingState']})"
        else:
            state = f"Returned {record['ReturnTime'] or ''}".strip()
        rows.append([record["StudentId"], record["Name"], record["BorrowTime"], state])
    print()
    print_table(["Student ID", "Name", "Date", "Status"], rows)
    pause()
