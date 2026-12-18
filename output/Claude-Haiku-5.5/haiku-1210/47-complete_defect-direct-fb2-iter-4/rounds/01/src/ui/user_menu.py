"""Regular user menu: borrow, return, reserve, circulation query and book search."""
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import annotate_loans, borrow_service
from ui.console import (
    BOOK_COLUMNS,
    ask_validated,
    pause,
    print_book_detail,
    print_header,
    print_table,
    run_menu,
)
from utils.validators import validator


def _student_id():
    return auth_service.current_student_id()


def _show_notices(student_id):
    for item in borrow_service.get_ready_reservations(student_id):
        print(f"  NOTICE: '{item['BookName']}' (ID {item['BookId']}) is now available for you. Please borrow it.")


def _borrow():
    print_header("BORROW A BOOK")
    book_id = ask_validated("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_student_id(), book_id)
    print(f"  {message}")
    pause()


def _return():
    print_header("RETURN A BOOK")
    book_id = ask_validated("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(_student_id(), book_id)
    print(f"  {message}")
    pause()


def _reserve():
    print_header("RESERVE A BOOK")
    book_id = ask_validated("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_student_id(), book_id)
    print(f"  {message}")
    pause()


def _my_circulation():
    print_header("MY CIRCULATION RECORDS")
    records = borrow_service.get_user_circulation(_student_id())
    print("\n  [Currently borrowed]")
    print_table(
        annotate_loans(records["borrowed"]),
        [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
         ("DueDate", "Due"), ("Status", "Status")],
    )
    print("\n  [Reservation queue]")
    print_table(records["reservations"],
                [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue No.")])
    print("\n  [Past records]")
    print_table(records["history"],
                [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                 ("ReturnTime", "Returned")])
    pause()


def search_books_interactive():
    """Multi-condition book search shared by the user and administrator menus."""
    print_header("SEARCH BOOKS")
    print("  Leave a field empty to skip it. Title search is fuzzy; other fields match exactly.")
    title = ask_validated("Title keyword: ", validator.validate_search_keyword, optional=True)
    author = ask_validated("Author (exact): ", validator.validate_search_keyword, optional=True)
    category = ask_validated("Category (exact): ", validator.validate_search_keyword, optional=True)
    book_id = ask_validated("Book ID (exact): ", validator.validate_book_id, optional=True)
    publisher = ask_validated("Publisher (exact): ", validator.validate_search_keyword, optional=True)
    results = book_service.search_books(
        title=title, author=author, category=category, book_id=book_id, publisher=publisher
    )
    print(f"\n  {len(results)} book(s) found.")
    print_table(results, BOOK_COLUMNS)
    pause()


def _book_status():
    print_header("BOOK STATUS")
    book_id = ask_validated("Book ID: ", validator.validate_book_id)
    info = borrow_service.get_book_circulation(book_id)
    if info is None:
        print("  Book not found.")
        pause()
        return
    print_book_detail(info["book"])
    print(f"  Copies on loan    : {len(info['loans'])}")
    print(f"  Reservation queue : {len(info['reservations'])}")
    pause()


def run_user_menu(back_label="Back to previous menu"):
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return
    _show_notices(_student_id())
    items = [
        ("b", "Borrow a book", _borrow),
        ("r", "Return a book", _return),
        ("v", "Reserve a book (join queue)", _reserve),
        ("c", "My circulation records", _my_circulation),
        ("s", "Search books", search_books_interactive),
        ("d", "Book status", _book_status),
    ]
    run_menu(f"USER MENU - {auth_service.current_user['Name']}", items, back_label=back_label)
