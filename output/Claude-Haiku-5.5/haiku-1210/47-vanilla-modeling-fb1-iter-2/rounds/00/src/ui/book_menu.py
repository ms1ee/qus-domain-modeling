"""Book management menu (administrator) and book search/status (all users)."""

from services.book_service import book_service
from services.query_service import query_service
from services.import_export_service import import_export_service
from ui.console import (
    Menu,
    MenuItem,
    ask,
    confirm,
    print_table,
    print_title,
    read_input,
    report_result,
    require_admin,
)
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Author", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
    ("Stock", "Stock"), ("Available", "Available"), ("Reserved", "Reserved"),
]


def print_books(books):
    print_table([book.to_display() for book in books], BOOK_COLUMNS)
    print(f"  Total: {len(books)} book(s)")


def search_books_flow():
    """Multi-condition search: title (fuzzy), author, category, publisher, book ID."""
    print_title("Search books")
    print("  1. Title (partial match)")
    print("  2. Author (exact match)")
    print("  3. Category")
    print("  4. Publisher")
    print("  5. Book ID (exact match)")
    choice = read_input("Search by (1-5): ").strip()
    if choice == "1":
        keyword = ask("Title keyword", validator.validate_book_name)
        results = book_service.search_by_title(keyword)
    elif choice == "2":
        author = ask("Author name", validator.validate_author)
        results = book_service.search_by_author(author)
    elif choice == "3":
        category = ask("Category", validator.validate_category)
        results = book_service.search_by_category(category)
    elif choice == "4":
        publisher = ask("Publisher", validator.validate_publisher)
        results = book_service.search_by_publisher(publisher)
    elif choice == "5":
        book_id = ask("Book ID", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        results = [book] if book else []
    else:
        print("Error: please choose a number from 1 to 5.")
        return None
    print_books(results)
    return None


def show_book_status_flow():
    print_title("Book status")
    book_id = ask("Book ID", validator.validate_book_id)
    status = query_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return None
    book = status["book"]
    print(f"  Book ID        : {book.book_id}")
    print(f"  Title          : {book.book_name}")
    print(f"  Author         : {book.author}")
    print(f"  Category       : {book.category or '-'}")
    print(f"  Publisher      : {book.publisher or '-'}")
    print(f"  Publish date   : {book.publish_time or '-'}")
    print(f"  Stock          : {book.num_storage}")
    print(f"  Available      : {book.num_can_borrow}")
    print(f"  Reserved       : {book.num_booked}")
    print_title("Current borrowers")
    print_table(status["loans"], [
        ("StudentId", "Student ID"), ("Name", "Name"),
        ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Overdue", "Overdue"),
    ])
    print_title("Reservation queue")
    print_table(status["queue"], [
        ("QueueNo", "Queue no."), ("StudentId", "Student ID"), ("Name", "Name"),
    ])
    return None


def add_book_flow():
    if not require_admin():
        return None
    print_title("Add a new book")
    book_id = ask("Book ID (letters, digits, hyphens)", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is not None:
        print(f"Error: book ID '{book_id}' already exists.")
        return None
    title = ask("Book title", validator.validate_book_name)
    author = ask("Author", validator.validate_author)
    category = ask("Category (optional)", validator.validate_category, required=False)
    publisher = ask("Publisher (optional)", validator.validate_publisher, required=False)
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, required=False)
    stock = ask("Stock quantity", validator.validate_stock)
    ok, message = book_service.add_book(
        book_name=title,
        book_id=book_id,
        auth=author,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=int(stock),
    )
    report_result(ok, message)
    return None


def update_book_flow():
    if not require_admin():
        return None
    print_title("Update book information")
    book_id = ask("Book ID to update", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return None
    print_books([book])
    print("  1. Title   2. Author   3. Category   4. Publisher   5. Publication date   6. Stock")
    choice = read_input("Field to change (1-6): ").strip()
    fields = {
        "1": ("book_name", "title", validator.validate_book_name, True),
        "2": ("author", "author", validator.validate_author, True),
        "3": ("category", "category", validator.validate_category, False),
        "4": ("publisher", "publisher", validator.validate_publisher, False),
        "5": ("publish_time", "publication date (YYYY-MM-DD)", validator.validate_date, False),
        "6": ("num_storage", "stock quantity", validator.validate_stock, True),
    }
    if choice not in fields:
        print("Error: please choose a number from 1 to 6.")
        return None
    field, label, validate, required = fields[choice]
    value = ask(f"New {label}" + ("" if required else " (blank to clear)"), validate, required=required)
    ok, message = book_service.update_book(book_id, **{field: value})
    report_result(ok, message)
    return None


def delete_book_flow():
    if not require_admin():
        return None
    print_title("Delete a book")
    book_id = ask("Book ID to delete", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print("Book not found.")
        return None
    if not confirm(f"Delete book '{book.book_name}' ({book.book_id})? This cannot be undone."):
        print("Deletion cancelled.")
        return None
    ok, message = book_service.delete_book(book.book_id)
    report_result(ok, message)
    return None


def list_books_flow():
    print_title("All books")
    print_books(book_service.get_all_books())
    return None


def import_books_flow():
    if not require_admin():
        return None
    print_title("Import books (JSON or CSV)")
    path = ask("Path to the file")
    ok, message = import_export_service.import_books(path)
    report_result(ok, message)
    return None


def export_books_flow():
    if not require_admin():
        return None
    print_title("Export books")
    fmt = ask("Format (json or csv)", lambda v: (v.lower() in ("json", "csv"), "Enter json or csv."))
    path = ask("Output file path (blank for default)", required=False)
    if fmt.lower() == "json":
        ok, message = import_export_service.export_books_json(path or None)
    else:
        ok, message = import_export_service.export_books_csv(path or None)
    report_result(ok, message)
    return None


def build_book_menu() -> Menu:
    return Menu(
        "BOOK MANAGEMENT",
        [
            MenuItem("Add a book", add_book_flow, shortcut="ad"),
            MenuItem("Update book information", update_book_flow, shortcut="up"),
            MenuItem("Delete a book", delete_book_flow, shortcut="dl"),
            MenuItem("Search books", search_books_flow, shortcut="se"),
            MenuItem("List all books", list_books_flow, shortcut="ls"),
            MenuItem("Book status and circulation", show_book_status_flow, shortcut="bs"),
            MenuItem("Import books (JSON/CSV)", import_books_flow, shortcut="im"),
            MenuItem("Export books (JSON/CSV)", export_books_flow, shortcut="ex"),
        ],
    )
