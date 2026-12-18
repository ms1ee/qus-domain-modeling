"""Book management (administrators) and book search / status screens shared with users."""

from cli import console
from cli.help_text import show_function_help
from config.settings import LOAN_PERIOD_DAYS
from datetime import date, timedelta
from services.auth_service import auth_service
from services.book_service import book_service
from utils.validators import validator


def print_books(books):
    console.print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        [[b.book_id, b.title, b.author, b.category or "-", b.publisher or "-", b.publish_time or "-",
          b.num_storage, b.num_can_borrow, b.num_booked] for b in books],
    )


def search_books_interactive():
    """Multi-condition book search."""
    options = [
        ("1", "Title (fuzzy, partial match)"),
        ("2", "Author (exact match)"),
        ("3", "Category (filter)"),
        ("4", "Book ID (exact match)"),
        ("5", "Publisher"),
    ]
    console.print_menu(options)
    try:
        choice = console.choose(["1", "2", "3", "4", "5"])
    except console.MenuBack:
        return
    if choice == "1":
        keyword = console.ask_text("Title keyword")
        if not keyword:
            console.print_message(False, "Keyword cannot be empty.")
            return
        books = book_service.search_by_title(keyword)
    elif choice == "2":
        author = console.ask_text("Author name (exact)")
        books = book_service.search_by_author(author) if author else []
    elif choice == "3":
        category = console.ask_text("Category (exact)")
        books = book_service.search_by_category(category) if category else []
    elif choice == "4":
        bid = console.ask_text("Book ID (exact)")
        book = book_service.get_book_by_id(bid) if bid else None
        books = [book] if book else []
    else:
        publisher = console.ask_text("Publisher (exact)")
        books = book_service.search_by_publisher(publisher) if publisher else []
    console.print_subtitle(f"{len(books)} book(s) found")
    print_books(books)
    console.pause()


def show_book_status_interactive():
    bid = console.ask_validated("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(bid)
    if status is None:
        console.print_message(False, "Book not found.")
        return
    book = status["book"]
    console.print_subtitle(f"{book.title} (ID: {book.book_id})")
    print(f"  Author: {book.author} | Category: {book.category or '-'} | Publisher: {book.publisher or '-'}")
    print(f"  Published: {book.publish_time or '-'} | Stock: {book.num_storage} | "
          f"Available: {book.num_can_borrow} | Reserved: {book.num_booked}")
    print(f"  Returned records: {status['returned_count']}")
    console.print_subtitle("Currently borrowed")
    console.print_table(
        ["Student ID", "Name", "Borrowed", "Due date", "Status"],
        [[r["StudentId"], r["student_name"], r["BorrowTime"], r["due_date"],
          "OVERDUE" if r["overdue"] else "On loan"] for r in status["borrowing"]],
    )
    console.print_subtitle("Reservation queue")
    console.print_table(
        ["Queue", "Student ID", "Name", "Requested"],
        [[r["BookingState"], r["StudentId"], r["student_name"], r["BorrowTime"]] for r in status["reservations"]],
    )
    console.pause()


class BookMenu:
    def run(self):
        if not auth_service.is_admin():
            console.print_message(False, "Permission denied: administrator rights are required.")
            return
        console.run_menu(
            "Book Management",
            [
                ("1", "Add a book"),
                ("2", "Update book information"),
                ("3", "Delete a book"),
                ("4", "Search books"),
                ("5", "List all books"),
                ("6", "Book status and circulation"),
            ],
            {
                "1": self.add_book,
                "2": self.update_book,
                "3": self.delete_book,
                "4": search_books_interactive,
                "5": self.list_books,
                "6": show_book_status_interactive,
            },
            help_callback=show_function_help,
        )

    def add_book(self):
        title = console.ask_validated("Book title (1-30 characters)", validator.validate_book_title)
        bid = console.ask_validated("Book ID (ISBN recommended)", validator.validate_book_id)
        author = console.ask_validated("Author (1-20 characters)", validator.validate_author)
        category = console.ask_validated("Category (optional)", validator.validate_category, required=False)
        publisher = console.ask_validated("Publisher (optional)", validator.validate_publisher, required=False)
        publish_time = console.ask_validated("Publication date YYYY-MM-DD (optional)",
                                             validator.validate_date, required=False)
        stock = console.ask_validated("Stock quantity",
                                      lambda v: validator.validate_non_negative_int(v, "Stock quantity"))
        ok, message = book_service.add_book(title, bid, author, category, publisher, publish_time, int(stock))
        console.print_message(ok, message)

    def update_book(self):
        bid = console.ask_validated("Book ID to update", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            console.print_message(False, "Book not found.")
            return
        print_books([book])
        print("  Leave a field empty to keep its current value.")
        title = console.ask_validated("New title", validator.validate_book_title, required=False)
        author = console.ask_validated("New author", validator.validate_author, required=False)
        category = console.ask_validated("New category", validator.validate_category, required=False)
        publisher = console.ask_validated("New publisher", validator.validate_publisher, required=False)
        publish_time = console.ask_validated("New publication date YYYY-MM-DD", validator.validate_date,
                                             required=False)
        stock = console.ask_validated("New stock quantity",
                                      lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
                                      required=False)
        ok, message = book_service.update_book(
            bid, book_name=title, auth=author, category=category, publisher=publisher,
            publish_time=publish_time, num_storage=int(stock) if stock is not None else None)
        console.print_message(ok, message)

    def delete_book(self):
        bid = console.ask_validated("Book ID to delete", validator.validate_book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            console.print_message(False, "Book not found.")
            return
        print_books([book])
        if not console.confirm(f"Delete book '{book.title}' ({bid})?"):
            console.print_message(False, "Deletion cancelled.")
            return
        ok, message = book_service.delete_book(bid)
        console.print_message(ok, message)

    def list_books(self):
        books = book_service.get_all_books()
        console.print_subtitle(f"{len(books)} book(s)")
        print_books(books)
        console.pause()
