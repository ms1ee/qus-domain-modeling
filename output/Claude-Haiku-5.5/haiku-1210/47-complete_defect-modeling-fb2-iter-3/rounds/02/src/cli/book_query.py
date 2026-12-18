"""Book search and book status screens shared by the user and administrator menus."""
from cli.console import ask_valid, print_table, read_line
from services.book_service import book_service
from utils.validators import validator


def print_books(books) -> None:
    rows = [[b.bookId, b.bookName, b.author, b.category or "", b.publisher or "",
             b.publishTime or "", b.numStorage, b.numCanBorrow, b.numBookinged] for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                 "Stock", "Available", "Reserved"], rows)


def search_books_interactive() -> None:
    print("  Enter an exact Book ID to search by ID, or leave it blank to use other conditions.")
    book_id = read_line("Exact Book ID (Enter to skip): ")
    if book_id:
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            print(f"  [!] {error}")
            return None
        book = book_service.search_by_book_id(book_id)
        print_books([book] if book else [])
        return None

    title = read_line("Title keyword (fuzzy, Enter to skip): ")
    author = read_line("Author (exact, Enter to skip): ")
    category = read_line("Category (exact, Enter to skip): ")
    publisher = read_line("Publisher (exact, Enter to skip): ")
    if not any([title, author, category, publisher]):
        print("  [!] Enter at least one search condition.")
        return None
    for label, value, limit in (("Title", title, 30), ("Author", author, 20),
                                ("Category", category, 10), ("Publisher", publisher, 30)):
        ok, error = validator.validate_text(value, limit, False)
        if not ok:
            print(f"  [!] {label}: {error}")
            return None
    books = book_service.search(title=title, author=author, category=category, publisher=publisher)
    print(f"  Found {len(books)} book(s).")
    print_books(books)
    return None


def show_book_status_interactive() -> None:
    book_id = ask_valid("Book ID (Enter to cancel): ", validator.validate_book_id, allow_cancel=True)
    if book_id is None:
        return None
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  [!] Book not found.")
        return None
    book = status["book"]
    print(f"  Title      : {book.bookName}")
    print(f"  Book ID    : {book.bookId}")
    print(f"  Author     : {book.author}")
    print(f"  Category   : {book.category or '-'}")
    print(f"  Publisher  : {book.publisher or '-'}")
    print(f"  Published  : {book.publishTime or '-'}")
    print(f"  Stock      : {book.numStorage}")
    print(f"  Available  : {book.numCanBorrow}")
    print(f"  Reserved   : {book.numBookinged}")
    print("  Current loans:")
    print_table(["Student ID", "Name", "Borrow date"],
                [[b["StudentId"], b["Name"], b["BorrowTime"]] for b in status["borrowers"]])
    print("  Reservation queue:")
    print_table(["Queue", "Student ID", "Name"],
                [[r["BookingState"], r["StudentId"], r["Name"]] for r in status["reservations"]])
    return None
