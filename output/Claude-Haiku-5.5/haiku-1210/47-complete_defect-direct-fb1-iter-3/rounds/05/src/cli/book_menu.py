"""Book management (administrator) and book search/status (all users)."""
from cli.helpers import (
    confirm,
    print_error,
    print_header,
    print_info,
    print_table,
    read_input,
    read_valid,
    report,
    require_admin,
    run_menu,
)
from config.settings import LOW_STOCK_THRESHOLD  # noqa: F401
from services.book_service import book_service
from services.query_service import query_service
from utils.validators import validator

BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
                ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved")]


def print_books(rows):
    print_table(rows, BOOK_COLUMNS)


def _optional_change(text):
    """Map input for an update prompt: blank keeps the value (None), '-' clears it ('')."""
    if text == "":
        return None
    if text == "-":
        return ""
    return text


def add_book():
    require_admin()
    print_header("Add a Book")
    title = read_valid("Book title (1-30 chars): ", validator.validate_book_title)
    book_id = read_valid("Book ID (ISBN recommended): ", validator.validate_book_id)
    author = read_valid("Author (1-20 chars): ", validator.validate_author)
    category = read_valid("Category (optional): ", validator.validate_category, allow_empty=True)
    publisher = read_valid("Publisher (optional): ", validator.validate_publisher, allow_empty=True)
    publish_time = read_valid("Publication date YYYY-MM-DD (optional): ",
                              validator.validate_publish_time, allow_empty=True)
    stock = read_valid("Stock quantity: ", validator.validate_stock)
    success, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, int(stock)
    )
    report(success, message)


def update_book():
    require_admin()
    book_id = read_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_table([book], BOOK_COLUMNS)
    print_info("Press Enter to keep the current value. Enter '-' to clear an optional field.")
    title = read_input(f"New title [{book['BookName']}]: ")
    author = read_input(f"New author [{book['Auth']}]: ")
    category = read_input(f"New category [{book['Category'] or '-'}]: ")
    publisher = read_input(f"New publisher [{book['Publisher'] or '-'}]: ")
    publish_time = read_input(f"New publication date [{book['PublishTime'] or '-'}]: ")
    stock = read_input(f"New stock quantity [{book['NumStorage']}]: ")

    if title and not validator.validate_book_title(title)[0]:
        print_error(validator.validate_book_title(title)[1])
        return
    if stock and not validator.validate_stock(stock)[0]:
        print_error(validator.validate_stock(stock)[1])
        return
    if publish_time and publish_time != "-" and not validator.validate_publish_time(publish_time)[0]:
        print_error(validator.validate_publish_time(publish_time)[1])
        return

    success, message = book_service.update_book(
        book_id,
        book_name=title or None,
        auth=author or None,
        category=_optional_change(category),
        publisher=_optional_change(publisher),
        publish_time=_optional_change(publish_time),
        num_storage=stock or None,
    )
    report(success, message)


def delete_book():
    require_admin()
    book_id = read_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return
    print_info(f"You are about to delete '{book['BookName']}' ({book_id}). Its circulation history will be removed.")
    if not confirm("Are you sure you want to delete this book?"):
        print_info("Deletion cancelled.")
        return
    success, message = book_service.delete_book(book_id)
    report(success, message)


def book_status_interactive():
    book_id = read_valid("Book ID: ", validator.validate_book_id)
    status = query_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    book = status["book"]
    print_header(f"Book status: {book['BookName']}")
    print(f"  Book ID        : {book['BookId']}")
    print(f"  Author         : {book['Auth']}")
    print(f"  Category       : {book['Category'] or '-'}")
    print(f"  Publisher      : {book['Publisher'] or '-'}")
    print(f"  Published      : {book['PublishTime'] or '-'}")
    print(f"  Total copies   : {book['NumStorage']}")
    print(f"  Available      : {book['NumCanBorrow']}")
    print(f"  Reservations   : {book['NumBookinged']}")
    print(f"  Times circulated: {status['times_circulated']}")
    print_header("Current borrowers")
    print_table(status["borrowers"], [("StudentId", "Student ID"), ("UserName", "Name"),
                                      ("BorrowTime", "Borrowed")])
    print_header("Reservation queue")
    print_table(status["queue"], [("StudentId", "Student ID"), ("UserName", "Name"),
                                  ("Status", "Status"), ("BorrowTime", "Reserved on")])


def _search(kind, prompt, search_fn):
    keyword = read_valid(prompt, lambda v: (bool(str(v).strip()), "Search text cannot be empty."))
    results = search_fn(keyword)
    print(f"[INFO] {len(results)} book(s) found for {kind} '{keyword}'.")
    print_books(results)


def search_books_interactive():
    run_menu(
        "Search Books",
        [
            ("t", "By title (fuzzy match)", lambda: _search("title", "Title keyword: ", book_service.search_by_title)),
            ("a", "By author (exact)", lambda: _search("author", "Author name: ", book_service.search_by_author)),
            ("c", "By category", lambda: _search("category", "Category: ", book_service.search_by_category)),
            ("i", "By book ID (exact)", lambda: _search("book ID", "Book ID: ", book_service.search_by_id)),
            ("p", "By publisher", lambda: _search("publisher", "Publisher: ", book_service.search_by_publisher)),
        ],
    )


def run():
    run_menu(
        "Book Management",
        [
            ("a", "Add a book", add_book),
            ("e", "Update book information", update_book),
            ("d", "Delete a book", delete_book),
            ("s", "Search books", search_books_interactive),
            ("v", "View book status", book_status_interactive),
        ],
    )
