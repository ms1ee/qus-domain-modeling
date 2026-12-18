"""Book management menus and book query helpers shared with the user menu."""
from cli.console import Menu, pause, print_header, print_table, prompt_update, prompt_valid, read, require_admin
from services.book_service import book_service
from services.circulation_service import circulation_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"), ("Category", "Category"),
    ("Publisher", "Publisher"), ("PublishTime", "Publish date"), ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]
LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed"),
                ("DueDate", "Due date"), ("Overdue", "Overdue")]
RESERVATION_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookingState", "Queue position")]

BOOK_HELP = """
  Book management:
  - Add: all fields except category, publisher and publication date are required.
  - Update: press Enter to keep a value, '-' to clear an optional field.
  - Delete: only books with no active loans or reservations can be deleted (confirmation required).
  - Search: title (fuzzy), author/category/publisher (exact), book ID (exact).
"""


def show_book_details(status):
    book = status["book"]
    print_header(f"Book Details: {book['BookName']}")
    fields = [("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
              ("Category", "Category"), ("Publisher", "Publisher"), ("Publish date", "PublishTime"),
              ("Stock", "NumStorage"), ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<13}: {'-' if value in (None, '') else value}")
    print(f"  {'Total borrows':<13}: {status['total_borrows']}")
    print("\n  Current loans:")
    print_table(status["loans"], LOAN_COLUMNS)
    print("\n  Reservation queue:")
    print_table(status["reservations"], RESERVATION_COLUMNS)


def query_book_status():
    """Prompt for a book ID and show its details and circulation status."""
    print_header("Book Status Query")
    book_id = prompt_valid("Book ID: ", validator.validate_book_id)
    status = circulation_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
    else:
        show_book_details(status)
    pause()


def run_book_search():
    """Interactive multi-condition book search."""
    print_header("Book Search")
    print("  1. Title (fuzzy match: contains keyword)")
    print("  2. Author (exact match)")
    print("  3. Category (filter)")
    print("  4. Book ID (exact match)")
    print("  5. Publisher (exact match)")
    print("  0. Back")
    choice = read("Select search type: ")
    if choice in ("0", ""):
        return
    searches = {
        "1": ("Title keyword", book_service.search_by_title),
        "2": ("Author name", book_service.search_by_author),
        "3": ("Category", book_service.search_by_category),
        "4": ("Book ID", book_service.search_by_book_id),
        "5": ("Publisher", book_service.search_by_publisher),
    }
    if choice not in searches:
        print("  Invalid search type.")
        pause()
        return
    label, search_fn = searches[choice]
    keyword = read(f"{label}: ")
    if not keyword:
        print("  Search keyword cannot be empty.")
        pause()
        return
    if len(keyword) > 50:
        print("  Search keyword is too long (maximum 50 characters).")
        pause()
        return
    print_table(search_fn(keyword), BOOK_COLUMNS)
    pause()


class BookManagementMenu:
    def __init__(self):
        self.menu = Menu("Book Management", [
            ("Add book", self.add_book, "A"),
            ("Update book", self.update_book, "U"),
            ("Delete book", self.delete_book, "D"),
            ("Search books", run_book_search, "S"),
            ("List all books", self.list_books, "L"),
            ("Book status details", query_book_status, "T"),
        ], help_text=BOOK_HELP)

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    def add_book(self):
        print_header("Add Book")
        name = prompt_valid("Title (1-30 characters): ", validator.validate_book_title)
        book_id = prompt_valid("Book ID (letters, digits, hyphens): ", validator.validate_book_id)
        if book_service.get_book_by_id(book_id) is not None:
            print("  Book ID already exists. Use 'Update book' to modify the existing record.")
            pause()
            return
        author = prompt_valid("Author (1-20 characters): ", validator.validate_author)
        category = prompt_valid("Category (optional, max 10 characters): ", validator.validate_category,
                                optional=True)
        publisher = prompt_valid("Publisher (optional, max 30 characters): ", validator.validate_publisher,
                                 optional=True)
        publish_time = prompt_valid("Publication date (optional, YYYY-MM-DD): ", validator.validate_date,
                                    optional=True)
        stock = prompt_valid("Stock quantity (non-negative integer): ",
                             lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
        ok, message = book_service.add_book(name, book_id, author, category, publisher, publish_time, int(stock))
        print(f"  {message}")
        pause()

    def update_book(self):
        print_header("Update Book")
        book_id = prompt_valid("Book ID to update: ", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("  Book not found.")
            pause()
            return
        print_table([book], BOOK_COLUMNS)
        print("  Press Enter to keep a value. Type '-' to clear an optional field.")
        name = prompt_update("Title", book["BookName"], validator.validate_book_title, allow_clear=False)
        author = prompt_update("Author", book["Auth"], validator.validate_author, allow_clear=False)
        category = prompt_update("Category", book["Category"], validator.validate_category)
        publisher = prompt_update("Publisher", book["Publisher"], validator.validate_publisher)
        publish_time = prompt_update("Publication date (YYYY-MM-DD)", book["PublishTime"], validator.validate_date)
        stock = prompt_update("Stock quantity", book["NumStorage"],
                              lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                              allow_clear=False)
        ok, message = book_service.update_book(
            book_id, book_name=name, auth=author, category=category, publisher=publisher,
            publish_time=publish_time, num_storage=int(stock) if stock is not None else None)
        print(f"  {message}")
        pause()

    def delete_book(self):
        print_header("Delete Book")
        book_id = prompt_valid("Book ID to delete: ", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("  Book not found.")
            pause()
            return
        print_table([book], BOOK_COLUMNS)
        from cli.console import confirm
        if not confirm(f"Are you sure you want to delete '{book['BookName']}' ({book_id})? This cannot be undone"):
            print("  Deletion cancelled.")
            pause()
            return
        ok, message = book_service.delete_book(book_id)
        print(f"  {message}")
        pause()

    def list_books(self):
        print_header("All Books")
        print_table(book_service.get_all_books(), BOOK_COLUMNS)
        pause()
