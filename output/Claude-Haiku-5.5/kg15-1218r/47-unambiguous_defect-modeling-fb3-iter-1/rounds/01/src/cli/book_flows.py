"""Interactive book flows shared by regular users and administrators."""
from cli.console import Menu, Option, ask_valid, confirm, pause, print_table, show_result
from services.book_service import book_service
from utils.validators import validator


def _print_books(books):
    if not books:
        print("No books found.")
        return
    rows = [[b.book_id, b.book_name, b.auth, b.category or "-", b.publisher or "-",
             b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booked] for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                 "Stock", "Available", "Reserved"], rows)
    print(f"{len(books)} book(s) found.")


def _keyword_check(label):
    def check(value):
        return validator.validate_text(value, label, 60)
    return check


def _optional_check(_value):
    return True, ""


def _search_by(field, label):
    def handler():
        value = ask_valid(f"{label}: ", _keyword_check(label))
        _print_books(book_service.search_books(**{field: value}))
        pause()
    return handler


def _multi_search():
    title = ask_valid("Title keyword (optional): ", _optional_check, optional=True)
    author = ask_valid("Author (exact, optional): ", _optional_check, optional=True)
    category = ask_valid("Category (exact, optional): ", _optional_check, optional=True)
    publisher = ask_valid("Publisher (exact, optional): ", _optional_check, optional=True)
    book_id = ask_valid("Book ID (exact, optional): ", _optional_check, optional=True)
    if not any([title, author, category, publisher, book_id]):
        show_result(False, "Enter at least one search condition.")
        pause()
        return
    _print_books(book_service.search_books(title=title, author=author, category=category,
                                           publisher=publisher, book_id=book_id))
    pause()


def _list_all():
    _print_books(book_service.get_all_books())
    pause()


def search_books_flow():
    Menu("BOOK SEARCH", [
        Option("Fuzzy search by title", _search_by("title", "Title keyword"), "t"),
        Option("Exact search by author", _search_by("author", "Author name"), "a"),
        Option("Filter by category", _search_by("category", "Category"), "c"),
        Option("Exact search by book ID", _search_by("book_id", "Book ID"), "i"),
        Option("Search by publisher", _search_by("publisher", "Publisher"), "p"),
        Option("Multi-condition search", _multi_search, "u"),
        Option("List all books", _list_all, "l"),
    ]).run()


def book_status_flow():
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        show_result(False, "Book not found.")
        pause()
        return
    book = status["book"]
    print(f"\nTitle      : {book.book_name}")
    print(f"Book ID    : {book.book_id}")
    print(f"Author     : {book.auth}")
    print(f"Category   : {book.category or '-'}")
    print(f"Publisher  : {book.publisher or '-'}")
    print(f"Published  : {book.publish_time or '-'}")
    print(f"Stock      : {book.num_storage}")
    print(f"Available  : {book.num_can_borrow}")
    print(f"On loan    : {status['on_loan']}")
    print(f"Reserved   : {book.num_booked}")
    if status["borrowers"]:
        print_table(["Student ID", "Borrowed on"],
                    [[r["StudentId"], r["BorrowTime"]] for r in status["borrowers"]])
    if status["queue"]:
        print_table(["Queue #", "Student ID"],
                    [[r["BookingState"], r["StudentId"]] for r in status["queue"]])
    pause()


def add_book_flow():
    print("(Type 'b' at any prompt to cancel.)")
    book_id = ask_valid("Book ID (ISBN recommended, max 30 chars): ", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        show_result(False, f"Book ID '{book_id}' already exists. Use the update function instead.")
        pause()
        return
    name = ask_valid("Book title: ", validator.validate_book_name)
    author = ask_valid("Author: ", validator.validate_author)
    category = ask_valid("Category (optional): ", validator.validate_category, optional=True)
    publisher = ask_valid("Publisher (optional): ", validator.validate_publisher, optional=True)
    publish_time = ask_valid("Publication date YYYY-MM-DD (optional): ",
                             validator.validate_optional_date, optional=True)
    stock = ask_valid("Stock quantity (non-negative integer, Enter = 0): ", validator.validate_stock)
    ok, msg = book_service.add_book(name, book_id, author, category or None,
                                    publisher or None, publish_time or None, stock or "0")
    show_result(ok, msg)
    pause()


def update_book_flow():
    bid = ask_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, "Book not found.")
        pause()
        return
    print("Press Enter to keep the current value.")
    name = ask_valid(f"Title [{book.book_name}]: ", validator.validate_book_name, optional=True)
    author = ask_valid(f"Author [{book.auth}]: ", validator.validate_author, optional=True)
    category = ask_valid(f"Category [{book.category or '-'}]: ", validator.validate_category, optional=True)
    publisher = ask_valid(f"Publisher [{book.publisher or '-'}]: ", validator.validate_publisher, optional=True)
    publish_time = ask_valid(f"Publication date [{book.publish_time or '-'}]: ",
                             validator.validate_optional_date, optional=True)
    stock = ask_valid(f"Stock quantity [{book.num_storage}]: ", validator.validate_stock, optional=True)
    ok, msg = book_service.update_book(
        bid,
        book_name=name or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock if stock != "" else None,
    )
    show_result(ok, msg)
    pause()


def delete_book_flow():
    bid = ask_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, "Book not found.")
        pause()
        return
    print(f"You are about to delete '{book.book_name}' (ID: {book.book_id}).")
    if not confirm("Are you sure you want to delete this book?"):
        show_result(False, "Deletion cancelled.")
        pause()
        return
    ok, msg = book_service.delete_book(bid)
    show_result(ok, msg)
    pause()
