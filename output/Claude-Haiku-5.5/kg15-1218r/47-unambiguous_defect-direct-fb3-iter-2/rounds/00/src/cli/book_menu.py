"""Book query menu (shared by all users) and book management menu (administrators)."""
from cli.menu_helpers import (Menu, print_banner, print_table, prompt_valid, read_input,
                              confirm, require_permission)
from services.auth_service import auth_service
from services.book_service import book_service
from services.data_io_service import data_io_service
from services.query_service import query_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Published"),
    ("NumStorage", "Total"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def _search(criterion, label):
    raw = read_input(f"Enter {label}: ")
    if raw is None:
        return
    keyword = raw.strip()
    ok, err = validator.validate_search_keyword(keyword)
    if not ok:
        print(f"Invalid input: {err}")
        return
    results = book_service.search_books(criterion, keyword)
    print(f"Found {len(results)} book(s).")
    print_table(results, BOOK_COLUMNS)


def _book_status():
    book_id = prompt_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = query_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    print_banner(f"Book Status: {status['BookName']} ({status['BookId']})")
    print(f"Author          : {status['Auth']}")
    print(f"Category        : {status.get('Category') or '-'}")
    print(f"Publisher       : {status.get('Publisher') or '-'}")
    print(f"Publication date: {status.get('PublishTime') or '-'}")
    print(f"Total copies    : {status['NumStorage']}")
    print(f"Available       : {status['NumCanBorrow']}")
    print(f"Reservations    : {status['NumBookinged']}")
    print(f"Times circulated: {status['TotalBorrowCount']}")
    print(f"Currently on loan: {len(status['Borrowers'])}")
    if auth_service.is_admin():
        for item in status["Borrowers"]:
            print(f"  - borrowed by {item['StudentId']} on {item['BorrowTime']}")
        for item in status["Queue"]:
            print(f"  - reservation queue #{item['BookingState']}: {item['StudentId']}")


def book_query_menu():
    Menu("Book Search and Query", [
        ("Fuzzy search by title", "t", lambda: _search("title", "title keyword")),
        ("Exact search by author", "a", lambda: _search("author", "author name")),
        ("Filter by category", "g", lambda: _search("category", "category")),
        ("Exact search by book ID", "i", lambda: _search("book_id", "book ID")),
        ("Search by publisher", "p", lambda: _search("publisher", "publisher name")),
        ("Book status and circulation details", "s", _book_status),
    ]).run()


def _add_book():
    if not require_permission("book_management"):
        return
    book_id = prompt_valid("Book ID (letters, digits, hyphens)", validator.validate_book_id)
    if book_id is None:
        return
    if book_service.get_book_by_id(book_id) is not None:
        print(f"Book ID {book_id} already exists. Use 'Update book information' instead.")
        return
    title = prompt_valid("Book title", validator.validate_book_title)
    if title is None:
        return
    author = prompt_valid("Author", validator.validate_author)
    if author is None:
        return
    category = prompt_valid("Category (optional)", validator.validate_category, allow_empty=True)
    if category is None:
        return
    publisher = prompt_valid("Publisher (optional)", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return
    publish_time = prompt_valid("Publication date YYYY-MM-DD (optional)",
                                validator.validate_optional_date, allow_empty=True)
    if publish_time is None:
        return
    stock = prompt_valid("Stock quantity", validator.validate_stock)
    if stock is None:
        return
    _ok, msg = book_service.add_book(title, book_id, author, category or None,
                                     publisher or None, publish_time or None, int(stock))
    print(msg)


def _update_book():
    if not require_permission("book_management"):
        return
    book_id = prompt_valid("Book ID to update", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print(f"Current: {book['BookName']} | {book['Auth']} | stock {book['NumStorage']} "
          f"(available {book['NumCanBorrow']})")
    print("Press Enter to keep the current value.")
    title = prompt_valid("New title", validator.validate_book_title, allow_empty=True)
    if title is None:
        return
    author = prompt_valid("New author", validator.validate_author, allow_empty=True)
    if author is None:
        return
    category = prompt_valid("New category", validator.validate_category, allow_empty=True)
    if category is None:
        return
    publisher = prompt_valid("New publisher", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return
    publish_time = prompt_valid("New publication date YYYY-MM-DD", validator.validate_optional_date,
                                allow_empty=True)
    if publish_time is None:
        return
    stock = prompt_valid("New total stock quantity", validator.validate_stock, allow_empty=True)
    if stock is None:
        return
    kwargs = {}
    if title:
        kwargs["book_name"] = title
    if author:
        kwargs["auth"] = author
    if category:
        kwargs["category"] = category
    if publisher:
        kwargs["publisher"] = publisher
    if publish_time:
        kwargs["publish_time"] = publish_time
    if stock:
        kwargs["num_storage"] = int(stock)
    if not kwargs:
        print("No changes were entered.")
        return
    _ok, msg = book_service.update_book(book_id, **kwargs)
    print(msg)
    if _ok:
        updated = book_service.get_book_by_id(book_id)
        if updated:
            print_table([updated], BOOK_COLUMNS)


def _delete_book():
    if not require_permission("book_management"):
        return
    book_id = prompt_valid("Book ID to delete", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return
    print(f"You are about to delete '{book['BookName']}' (ID {book['BookId']}).")
    if not confirm("This cannot be undone. Are you sure?"):
        print("Deletion cancelled.")
        return
    _ok, msg = book_service.delete_book(book_id)
    print(msg)


def _list_books():
    print_table(book_service.get_all_books(), BOOK_COLUMNS)


def _import_books():
    if not require_permission("book_management"):
        return
    raw = read_input("Path to a JSON or CSV file: ")
    if raw is None or not raw.strip():
        print("No file given.")
        return
    _ok, msg = data_io_service.import_books(raw.strip())
    print(msg)


def _export_books():
    if not require_permission("book_management"):
        return
    raw = read_input("Export format - enter 'json' or 'csv': ")
    if raw is None:
        return
    fmt = raw.strip().lower()
    if fmt == "json":
        path = data_io_service.export_books_json()
    elif fmt == "csv":
        path = data_io_service.export_books_csv()
    else:
        print("Unknown format. Choose json or csv.")
        return
    print(f"Books exported to: {path}" if path else "Export failed. See logs/system.log for details.")


def book_management_menu():
    if not require_permission("book_management"):
        return
    Menu("Book Management", [
        ("Add a book", "a", _add_book),
        ("Update book information", "u", _update_book),
        ("Delete a book", "d", _delete_book),
        ("List all books", "l", _list_books),
        ("Search books", "s", book_query_menu),
        ("Import books (JSON/CSV)", "i", _import_books),
        ("Export books (JSON/CSV)", "e", _export_books),
    ]).run()
