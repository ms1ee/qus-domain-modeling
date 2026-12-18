"""Book management screens and book search (shared by administrators and users)."""
from cli.console import (
    BackToMenu,
    Menu,
    confirm,
    pause,
    print_header,
    print_table,
    read_choice,
    read_input,
    read_valid,
    show_result,
)
from services.book_service import book_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Publish Date"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def show_book_details(book):
    print(f"  Book ID      : {book['BookId']}")
    print(f"  Title        : {book['BookName']}")
    print(f"  Author       : {book['Auth']}")
    print(f"  Category     : {book['Category'] or '-'}")
    print(f"  Publisher    : {book['Publisher'] or '-'}")
    print(f"  Publish date : {book['PublishTime'] or '-'}")
    print(f"  Stock        : {book['NumStorage']}")
    print(f"  Available    : {book['NumCanBorrow']}")
    print(f"  Reservations : {book['NumBookinged']}")


def add_book_flow():
    print_header("Add a New Book")
    book_id = read_valid("Book ID (1-30 chars, letters/digits/-/_): ", validator.validate_book_id)
    if book_service.get_book_by_id(book_id):
        show_result(False, f"Book ID '{book_id}' already exists.")
        return
    title = read_valid("Title (1-30 characters): ", validator.validate_book_name)
    author = read_valid("Author (1-20 characters): ", validator.validate_author)
    category = read_valid("Category (optional, max 10 characters): ", validator.validate_category, optional=True)
    publisher = read_valid("Publisher (optional, max 30 characters): ", validator.validate_publisher, optional=True)
    publish_time = read_valid("Publication date (optional, YYYY-MM-DD): ", validator.validate_date, optional=True)
    stock = read_valid("Stock quantity (non-negative integer): ", validator.validate_stock)
    ok, message = book_service.add_book(title, book_id, author, category, publisher, publish_time, int(stock))
    show_result(ok, message)


def update_book_flow():
    print_header("Update Book Information")
    book_id = read_valid("Book ID to update: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    show_book_details(book)
    print("\n  [1] Title   [2] Author   [3] Category   [4] Publisher   [5] Publish date   [6] Stock quantity")
    choice = read_choice("Field to modify: ")
    fields = {
        "1": ("book_name", "New title", validator.validate_book_name, False),
        "2": ("auth", "New author", validator.validate_author, False),
        "3": ("category", "New category (blank to clear)", validator.validate_category, True),
        "4": ("publisher", "New publisher (blank to clear)", validator.validate_publisher, True),
        "5": ("publish_time", "New publication date (blank to clear)", validator.validate_date, True),
        "6": ("num_storage", "New stock quantity", validator.validate_stock, False),
    }
    if choice not in fields:
        show_result(False, "Invalid field selection.")
        return
    field, label, check, optional = fields[choice]
    value = read_valid(f"{label}: ", check, optional=optional)
    if field == "num_storage":
        value = int(value)
    ok, message = book_service.update_book(book_id, **{field: value})
    show_result(ok, message)


def delete_book_flow():
    print_header("Delete a Book")
    book_id = read_valid("Book ID to delete: ", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        show_result(False, "Book not found.")
        return
    show_book_details(book)
    if not confirm(f"Are you sure you want to delete '{book['BookName']}' ({book['BookId']})? This cannot be undone"):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = book_service.delete_book(book_id)
    show_result(ok, message)


def search_books_flow():
    print_header("Search Books")
    print("  [1] Title (fuzzy match)   [2] Author (exact)   [3] Category (filter)")
    print("  [4] Book ID (exact)       [5] Publisher (exact)")
    choice = read_choice("Select search type: ")
    criteria = {"1": "title", "2": "author", "3": "category", "4": "book_id", "5": "publisher"}
    if choice not in criteria:
        show_result(False, "Invalid search type.")
        return
    keyword = read_input("Keyword: ")
    if keyword.lower() == "b":
        raise BackToMenu()
    if not keyword:
        show_result(False, "The search keyword cannot be empty.")
        return
    results = book_service.search_books(criteria[choice], keyword)
    print_table(results, BOOK_COLUMNS)
    pause()


def book_status_flow():
    print_header("Book Status and Circulation Details")
    book_id = read_valid("Book ID: ", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    show_book_details(status["book"])
    print("\n  Current borrowers:")
    print_table(status["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed On")])
    print("\n  Reservation queue:")
    print_table(status["reservations"], [("StudentId", "Student ID"), ("Name", "Name"),
                                         ("QueuePosition", "Queue No.")])
    pause()


def list_books_flow():
    print_header("All Books")
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    pause()


def build_book_menu():
    return Menu("Book Management", [
        ("a", "Add a new book", add_book_flow),
        ("e", "Update book information", update_book_flow),
        ("x", "Delete a book", delete_book_flow),
        ("s", "Search books", search_books_flow),
        ("d", "Book status and details", book_status_flow),
        ("l", "List all books", list_books_flow),
    ])
</antml_placeholder>
