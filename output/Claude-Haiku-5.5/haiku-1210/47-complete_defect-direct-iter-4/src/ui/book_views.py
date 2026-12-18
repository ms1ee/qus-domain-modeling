"""Shared book search and detail screens used by regular and administrator menus."""
from services.book_service import book_service
from services.stats_service import stats_service
from ui.console import (ask, ask_validated, print_message, print_section, print_table,
                        wait_for_enter)
from utils.validators import validator

BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]
BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher", "Publish Date",
                "Stock", "Available", "Reserved"]


def print_books(books):
    print_table(books, BOOK_COLUMNS, BOOK_HEADERS)


def search_books_interactive():
    """Prompt for a search type and keyword, then print matching books."""
    print_section("Book search")
    print("  [1] Title (fuzzy / partial match)")
    print("  [2] Author (exact match)")
    print("  [3] Category (exact match)")
    print("  [4] Book ID (exact match)")
    print("  [5] Publisher (exact match)")
    print("  [0] Cancel")
    choice = ask("Select search type: ")
    if choice is None or choice in ("", "0"):
        return
    if choice not in ("1", "2", "3", "4", "5"):
        print_message(False, "Invalid search type.")
        return
    keyword = ask_validated("Keyword", validator.validate_search_keyword)
    if keyword is None:
        return
    if choice == "1":
        books = book_service.search_by_title(keyword)
    elif choice == "2":
        books = book_service.search_by_author(keyword)
    elif choice == "3":
        books = book_service.search_by_category(keyword)
    elif choice == "4":
        books = book_service.search_by_id(keyword)
    else:
        books = book_service.search_by_publisher(keyword)
    print(f"\nFound {len(books)} matching book(s).")
    print_books(books)
    wait_for_enter()


def show_book_detail():
    """Show full book information and its circulation status."""
    bid = ask_validated("Book ID", validator.validate_book_id)
    if bid is None:
        return
    status = stats_service.get_book_status(bid)
    if status is None:
        print_message(False, "Book not found.")
        wait_for_enter()
        return
    book = status["book"]
    print_section("Book information")
    labels = [("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
              ("Category", "Category"), ("Publisher", "Publisher"),
              ("Publish date", "PublishTime"), ("Stock", "NumStorage"),
              ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")]
    for label, key in labels:
        value = book.get(key)
        print(f"  {label:<14}: {'-' if value in (None, '') else value}")
    print_section("Circulation status")
    print(f"  Times borrowed   : {status['times_borrowed']}")
    print(f"  Currently on loan: {len(status['active_loans'])}")
    print(f"  Reservations     : {len(status['reservation_queue'])}")
    print_table(status["active_loans"], ["StudentId", "BorrowTime", "DueDate", "Status"],
                ["Student ID", "Borrowed On", "Due Date", "Status"])
    print()
    print_table(status["reservation_queue"], ["QueuePosition", "StudentId"],
                ["Queue #", "Student ID"])
    wait_for_enter()
