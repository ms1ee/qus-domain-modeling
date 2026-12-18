"""Search, book status and loan-history screens shared by all roles."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import ask, pause, print_table, prompt
from utils.validators import clean_text, validator


def print_book_detail(book):
    rows = [
        ("Book ID", book.book_id),
        ("Title", book.book_name),
        ("Author", book.author),
        ("Category", book.category or "-"),
        ("Publisher", book.publisher or "-"),
        ("Publication date", book.publish_time or "-"),
        ("Stock (on shelf)", book.num_storage),
        ("Available to borrow", book.num_can_borrow),
        ("Reservations", book.num_booked),
    ]
    for label, value in rows:
        print(f"  {label:<20}: {value}")


def _keyword_check(value):
    text = clean_text(value)
    if not text:
        return False, "Keyword cannot be empty."
    if len(text) > 30:
        return False, "Keyword must be at most 30 characters."
    return True, ""


SEARCH_TYPES = {
    "1": ("title", "Title (fuzzy match)"),
    "2": ("author", "Author (exact)"),
    "3": ("category", "Category (exact)"),
    "4": ("id", "Book ID (exact)"),
    "5": ("publisher", "Publisher (exact)"),
}


def search_books_flow():
    print("\n----- Search books -----")
    for key, (_, label) in SEARCH_TYPES.items():
        print(f"  {key}. {label}")
    choice = prompt("Choose search type (1-5, Enter to cancel): ")
    if choice not in SEARCH_TYPES:
        if choice:
            print("  Unknown search type.")
        return None
    mode, label = SEARCH_TYPES[choice]
    keyword = ask(f"Enter {label.split(' (')[0].lower()} keyword", _keyword_check)
    if keyword is None:
        return None
    books = book_service.search_books(mode, keyword)
    print(f"  {len(books)} result(s) found.")
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        [
            [b.book_id, b.book_name, b.author, b.category, b.publisher, b.publish_time,
             b.num_storage, b.num_can_borrow, b.num_booked]
            for b in books
        ],
    )
    pause()
    return None


def list_all_books_flow():
    books = book_service.get_all_books()
    print_table(
        ["Book ID", "Title", "Author", "Stock", "Available", "Reserved"],
        [[b.book_id, b.book_name, b.author, b.num_storage, b.num_can_borrow, b.num_booked] for b in books],
    )
    pause()
    return None


def book_status_flow():
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        pause()
        return None
    print("\n----- Book status -----")
    print_book_detail(status["book"])
    print(f"  Times circulated    : {status['times_circulated']}")
    print("\n  Current borrowers:")
    print_table(
        ["Student ID", "Name", "Borrowed on", "Due date", "Overdue"],
        [[r["student_id"], r["student_name"], r["borrow_time"], r["due_date"],
          "YES" if r["overdue"] else "no"] for r in status["loans"]],
    )
    print("\n  Reservation queue:")
    print_table(
        ["Queue #", "Student ID", "Name", "Reserved on"],
        [[r["queue_position"], r["student_id"], r["student_name"], r["reserved_on"]]
         for r in status["reservations"]],
    )
    pause()
    return None


def history_flow(student_id):
    data = borrow_service.get_user_circulation(student_id)
    print("\n----- Currently borrowed -----")
    print_table(
        ["Book ID", "Title", "Borrow date", "Due date", "Overdue"],
        [[r["book_id"], r["book_name"], r["borrow_time"], r["due_date"], "YES" if r["overdue"] else "no"]
         for r in data["current"]],
    )
    print("\n----- Reservations -----")
    print_table(
        ["Queue #", "Book ID", "Title", "Reserved on"],
        [[r["queue_position"], r["book_id"], r["book_name"], r["reserved_on"]] for r in data["reservations"]],
    )
    print("\n----- Past records -----")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[r["book_id"], r["book_name"], r["borrow_time"], r["return_time"]] for r in data["history"]],
    )
    pause()
    return None
