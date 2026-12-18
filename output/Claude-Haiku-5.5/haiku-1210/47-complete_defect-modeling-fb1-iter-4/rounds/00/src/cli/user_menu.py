"""Regular user menu and flows shared with administrators (borrow, return, reserve, query)."""
from cli.console import ask_password, ask_text, collect_fields, pause, print_error, report
from cli.display import print_book_detail, print_books_table, print_history
from cli.menu import Menu, MenuItem
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _current_student_id():
    user = auth_service.current_user
    return user.student_id if user else None


def borrow_flow():
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    report(ok, message)


def return_flow():
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    report(ok, message)


def reserve_flow():
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    report(ok, message)


def cancel_reservation_flow():
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
    report(ok, message)


def search_books_flow():
    print("Search by:")
    print("  [1] Title (fuzzy, partial match)")
    print("  [2] Author (exact)")
    print("  [3] Category (filter)")
    print("  [4] Book ID (exact)")
    print("  [5] Publisher (exact)")
    choice = input_choice("Select search type (1-5): ", {"1": "title", "2": "author",
                                                          "3": "category", "4": "id",
                                                          "5": "publisher"})
    if choice is None:
        return
    keyword = ask_text("Keyword", validator.validate_keyword)
    if keyword is None:
        return
    books = book_service.search_books(choice, keyword)
    print_books_table(books)
    pause()


def input_choice(prompt, mapping):
    from cli.console import read_input
    while True:
        value = read_input(prompt + " (type /back to cancel): ").lower()
        if value == "/back":
            return None
        if value in mapping:
            return mapping[value]
        print_error("Invalid choice.")


def history_flow():
    history = borrow_service.get_user_history(_current_student_id())
    print_history(history)
    pause()


def book_status_flow():
    book_id = ask_text("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        report(False, "Book not found.")
        return
    status = book_service.get_circulation_status(book_id)
    print_book_detail(book, status)
    pause()


def register_user_flow():
    """Register a new regular account (also used by administrators)."""
    values = collect_fields([
        ("Student ID (letters/digits, max 20)", validator.validate_student_id, False),
        ("Name (1-20 characters)", validator.validate_name, False),
    ])
    if values is None:
        return
    student_id, name = values
    while True:
        password = ask_password("Password")
        confirm_password = ask_password("Confirm password")
        if password == confirm_password:
            break
        print_error("Passwords do not match. Please try again.")
    tel = ask_text("Contact phone or email (optional)", validator.validate_tel, allow_empty=True)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report(ok, message)


def run_user_menu(back_label="Logout"):
    """Show the regular user menu for the logged-in user."""
    user = auth_service.current_user
    if user is None:
        print_error("Please log in first.")
        return
    menu = Menu(
        f"Regular User Menu - {user.name} ({user.student_id})",
        [
            MenuItem("1", "b", "Borrow a book", borrow_flow),
            MenuItem("2", "r", "Return a book", return_flow),
            MenuItem("3", "v", "Reserve an out-of-stock book", reserve_flow),
            MenuItem("4", "x", "Cancel a reservation", cancel_reservation_flow),
            MenuItem("5", "s", "Search books", search_books_flow),
            MenuItem("6", "h", "My circulation history", history_flow),
            MenuItem("7", "t", "Book status and circulation", book_status_flow),
        ],
        back_label=back_label,
        help_text=("User menu help:\n"
                   "  - Borrow: a book with stock available (max 5 active loans, 30-day loan period).\n"
                   "  - Return: a book you currently have on loan.\n"
                   "  - Reserve: join the queue for a book with no copies available.\n"
                   "  - Search: title (fuzzy), author, category, book ID or publisher.\n"
                   "  - History: current loans, reservations and past returns.\n"
                   "  - Shortcut letters are shown in brackets; 0 or q goes back."),
    )
    menu.run()
