"""Regular user functions: borrow, return, reserve, query history, search and book status."""
from cli.console import Menu, ask, ask_password, ask_validated, print_table
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def target_student_id():
    """Return the account to operate on. Administrators may choose another student ID."""
    current = auth_service.current_user
    if auth_service.is_admin():
        text = ask(f"Student ID (press Enter for your own {current['StudentId']}): ", allow_empty=True)
        return text or current["StudentId"]
    return current["StudentId"]


def ask_book_id():
    return ask_validated("Book ID: ", validator.validate_book_id)


def borrow_action():
    sid = target_student_id()
    bid = ask_book_id()
    _ok, message = borrow_service.borrow_book(sid, bid)
    print(f"  {message}")


def return_action():
    sid = target_student_id()
    bid = ask_book_id()
    _ok, message = borrow_service.return_book(sid, bid)
    print(f"  {message}")


def reserve_action():
    sid = target_student_id()
    bid = ask_book_id()
    _ok, message = borrow_service.reserve_book(sid, bid)
    print(f"  {message}")


def history_action():
    sid = target_student_id()
    history = borrow_service.get_user_history(sid)
    print("\n-- Currently borrowed --")
    print_table(history["borrowed"], ["BookId", "BookName", "BorrowTime", "DueDate", "Overdue"])
    print("\n-- Reservations (queue position) --")
    print_table(history["reserved"], ["BookId", "BookName", "BorrowTime", "BookingState"])
    print("\n-- Returned history --")
    print_table(history["returned"], ["BookId", "BookName", "BorrowTime", "ReturnTime"])
    return None


def search_action():
    print("  Multi-condition search: fill in any fields you need (blank = skip).")
    title = ask("  Title keyword (fuzzy): ", allow_empty=True)
    author = ask("  Author (exact): ", allow_empty=True)
    category = ask("  Category (exact): ", allow_empty=True)
    publisher = ask("  Publisher (exact): ", allow_empty=True)
    book_id = ask("  Book ID (exact): ", allow_empty=True)
    books = book_service.search_books(title, author, category, publisher, book_id)
    print_table(books, ["BookId", "BookName", "Auth", "Category", "Publisher",
                        "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"])
    return None


def book_status_action():
    bid = ask_book_id()
    status = book_service.get_book_status(bid)
    if status is None:
        print("  Book not found.")
        return None
    book = status["book"]
    print(f"\n  Title      : {book['BookName']}")
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book['Category'] or '-'}")
    print(f"  Publisher  : {book['Publisher'] or '-'}")
    print(f"  Published  : {book['PublishTime'] or '-'}")
    print(f"  Stock      : {book['NumStorage']}")
    print(f"  Available  : {book['NumCanBorrow']}")
    print(f"  Reserved   : {book['NumBookinged']}")
    print("\n  Current loans:")
    print_table(status["loans"], ["StudentId", "Name", "BorrowTime", "DueDate", "Overdue"])
    print("\n  Reservation queue:")
    print_table(status["reservations"], ["QueuePosition", "StudentId", "Name"])
    return None


def build_user_menu(title="Regular User Menu", exit_label="Logout"):
    """Build the regular user menu (borrow, return, reserve and query functions)."""
    return Menu(
        title,
        [
            ("b", "Borrow a book", borrow_action),
            ("r", "Return a book", return_action),
            ("v", "Reserve an out-of-stock book", reserve_action),
            ("i", "Query my borrowing history", history_action),
            ("s", "Search books", search_action),
            ("d", "Book status details", book_status_action),
        ],
        exit_label=exit_label,
    )
