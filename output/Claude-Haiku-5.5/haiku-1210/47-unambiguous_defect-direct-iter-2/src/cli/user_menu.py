"""Regular user menu: borrowing, returning, reserving, history, search and book status."""
from cli.console import (
    BOOK_COLUMNS,
    Menu,
    pause,
    print_header,
    print_key_value,
    print_table,
    prompt,
    prompt_valid,
    show_result,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_id():
    return auth_service.current_user["StudentId"]


def handle_borrow():
    print_header("Borrow a Book")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(_current_id(), book_id)
    show_result(ok, message)
    return None


def handle_return():
    print_header("Return a Book")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(_current_id(), book_id)
    show_result(ok, message)
    return None


def handle_reserve():
    print_header("Reserve a Book")
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.reserve_book(_current_id(), book_id)
    show_result(ok, message)
    return None


def handle_history():
    data = borrow_service.get_user_history(_current_id())
    print_header("Current loans")
    print_table(data["current"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("DueDate", "Due date"), ("Overdue", "Overdue"),
    ])
    print_header("Reservation queue")
    print_table(data["reservations"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueuePosition", "Queue no."),
    ])
    print_header("Past records (returned)")
    print_table(data["past"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned"),
    ])
    pause()
    return None


def search_books_interactive():
    """Multi-condition book search. Leave fields empty to skip them."""
    print_header("Search Books (leave a field empty to skip it)")
    title = prompt("Title keyword (partial match): ")
    author = prompt("Author (exact): ")
    category = prompt("Category (exact): ")
    publisher = prompt("Publisher (exact): ")
    book_id = prompt("Book ID (exact): ")
    if not any([title, author, category, publisher, book_id]):
        show_result(False, "Enter at least one search condition.")
        return None
    rows = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        publisher=publisher or None,
        book_id=book_id or None,
    )
    print_table(rows, BOOK_COLUMNS)
    pause()
    return None


def show_book_status_interactive():
    """Show detailed book information, current borrowers and the reservation queue."""
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    info = book_service.get_book_status(book_id)
    if info is None:
        show_result(False, "Book not found.")
        return None
    book = info["book"]
    stock = int(book["NumStorage"] or 0)
    available = int(book["NumCanBorrow"] or 0)
    if available <= 0:
        status = "Out of stock"
    else:
        status = "Available"
    if stock < 3:
        status += " (LOW STOCK)"
    print_header(f"Book status: {book['BookName']}")
    print_key_value([
        ("Book ID", book["BookId"]),
        ("Title", book["BookName"]),
        ("Author", book["Auth"]),
        ("Category", book["Category"] or "-"),
        ("Publisher", book["Publisher"] or "-"),
        ("Publication date", book["PublishTime"] or "-"),
        ("Total copies", info["total_copies"]),
        ("Stock on shelf", stock),
        ("Available for loan", available),
        ("Reservations", book["NumBookinged"]),
        ("Status", status),
    ])
    print_header("Current borrowers")
    print_table(info["loans"], [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")])
    print_header("Reservation queue")
    print_table(info["queue"], [("QueuePosition", "Queue no."), ("StudentId", "Student ID"), ("Name", "Name")])
    pause()
    return None


def build_user_menu():
    return Menu(
        "REGULAR USER MENU",
        [
            ("1", "b", "Borrow a book", handle_borrow),
            ("2", "r", "Return a book", handle_return),
            ("3", "v", "Reserve an out-of-stock book", handle_reserve),
            ("4", "h", "My loans and history", handle_history),
            ("5", "s", "Search books", lambda: search_books_interactive()),
            ("6", "t", "Book status and queue", lambda: show_book_status_interactive()),
        ],
        back_text="Logout",
        role="user",
    )
