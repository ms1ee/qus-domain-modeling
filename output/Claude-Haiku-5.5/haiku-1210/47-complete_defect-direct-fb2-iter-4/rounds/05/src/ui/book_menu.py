"""Administrator book management menu."""
from services.book_service import book_service
from ui.console import (
    BOOK_COLUMNS,
    admin_only,
    ask,
    ask_validated,
    confirm,
    pause,
    print_book_detail,
    print_header,
    print_table,
    run_menu,
)
from ui.user_menu import search_books_interactive
from services.borrow_service import annotate_loans, borrow_service
from utils.validators import validator


@admin_only
def _add_book():
    print_header("ADD A NEW BOOK")
    title = ask_validated("Book title (1-30 characters): ", validator.validate_book_title)
    book_id = ask_validated("Book ID (ISBN recommended): ", validator.validate_book_id)
    author = ask_validated("Author (1-20 characters): ", validator.validate_author)
    category = ask_validated("Category (optional): ", validator.validate_category, optional=True)
    publisher = ask_validated("Publisher (optional): ", validator.validate_publisher, optional=True)
    publish_time = ask_validated("Publication date YYYY-MM-DD (optional): ",
                                 validator.validate_optional_date, optional=True)
    stock = ask_validated("Stock quantity (non-negative integer, default 0): ",
                          validator.validate_non_negative_int, optional=True)
    ok, message = book_service.add_book(
        title, book_id, author, category or None, publisher or None, publish_time or None, stock or 0
    )
    print(f"  {message}")
    pause()


@admin_only
def _update_book():
    print_header("UPDATE BOOK INFORMATION")
    book_id = ask_validated("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print_book_detail(book)
    print("\n  Fields: 1 title  2 author  3 category  4 publisher  5 publish date  6 stock")
    choice = ask("  Select field number: ")
    spec = {
        "1": ("title", "New title", validator.validate_book_title, False),
        "2": ("author", "New author", validator.validate_author, False),
        "3": ("category", "New category (blank to clear)", validator.validate_category, True),
        "4": ("publisher", "New publisher (blank to clear)", validator.validate_publisher, True),
        "5": ("publish_time", "New publication date YYYY-MM-DD (blank to clear)",
              validator.validate_optional_date, True),
        "6": ("num_storage", "New stock quantity", validator.validate_non_negative_int, False),
    }
    if choice not in spec:
        print("  Invalid field.")
        pause()
        return
    key, prompt, validate_fn, optional = spec[choice]
    value = ask_validated(f"  {prompt}: ", validate_fn, optional=optional)
    ok, message = book_service.update_book(book_id, **{key: value})
    print(f"  {message}")
    pause()


@admin_only
def _delete_book():
    print_header("DELETE A BOOK")
    book_id = ask_validated("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("  Book not found.")
        pause()
        return
    print(f"  About to delete: '{book['BookName']}' (ID {book_id}).")
    print("  Its reservation and loan history records will also be removed.")
    if not confirm("Are you sure you want to delete this book?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, message = book_service.delete_book(book_id)
    print(f"  {message}")
    pause()


@admin_only
def _list_books():
    print_header("ALL BOOKS")
    books = book_service.get_all_books()
    print_table(books, BOOK_COLUMNS)
    print(f"\n  Total titles: {len(books)}")
    pause()


@admin_only
def _book_status():
    print_header("BOOK STATUS AND CIRCULATION")
    book_id = ask_validated("Book ID: ", validator.validate_book_id)
    info = borrow_service.get_book_circulation(book_id)
    if info is None:
        print("  Book not found.")
        pause()
        return
    print_book_detail(info["book"])
    print("\n  Active loans:")
    print_table(annotate_loans(info["loans"]),
                [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
                 ("DueDate", "Due"), ("Status", "Status")])
    print("\n  Reservation queue:")
    print_table(info["reservations"], [("QueueNumber", "Queue No."), ("StudentId", "Student ID")])
    pause()


def run_book_menu():
    items = [
        ("a", "Add a new book", _add_book),
        ("u", "Update book information", _update_book),
        ("d", "Delete a book", _delete_book),
        ("f", "Search books", search_books_interactive),
        ("l", "List all books", _list_books),
        ("s", "Book status and circulation", _book_status),
    ]
    run_menu("BOOK MANAGEMENT", items)
