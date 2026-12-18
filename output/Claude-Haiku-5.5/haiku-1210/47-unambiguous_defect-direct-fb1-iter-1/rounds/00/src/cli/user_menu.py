"""Regular user menu. Administrators can also open it as 'regular user functions'."""
from cli.book_menu import search_books_interactive, show_book_status_interactive
from cli.console import Menu, MenuItem, ask, pause, print_header, report_result
from cli.help_menu import show_help_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _student_id():
    return auth_service.current_student_id()


def borrow_action():
    print_header("Borrow a Book")
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_student_id(), book_id)
    report_result(ok, message)
    pause()


def return_action():
    print_header("Return a Book")
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(_student_id(), book_id)
    report_result(ok, message)
    pause()


def reserve_action():
    print_header("Reserve a Book")
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_student_id(), book_id)
    report_result(ok, message)
    pause()


def cancel_reservation_action():
    print_header("Cancel a Reservation")
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_student_id(), book_id)
    report_result(ok, message)
    pause()


def my_history_action():
    print_header("My Circulation History")
    data = borrow_service.get_user_circulation(_student_id())
    columns = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date")]
    print("\n-- Currently borrowed --")
    _print_rows(data["borrowed"], columns + [("Status", "Status")])
    print("\n-- Reservations --")
    _print_rows(data["reserved"], [("BookId", "Book ID"), ("BookName", "Title"), ("Status", "Queue")])
    print("\n-- Past records (returned) --")
    _print_rows(data["history"], [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                                  ("ReturnTime", "Returned")])
    pause()


def _print_rows(rows, columns):
    from cli.console import print_table

    print_table(rows, columns)


def run_user_menu(back_label="Logout", back_shortcut="o"):
    name = auth_service.current_user["Name"] if auth_service.current_user else "guest"
    menu = Menu(
        f"USER MENU - {name}",
        [
            MenuItem("1", "b", "Borrow a book", borrow_action),
            MenuItem("2", "r", "Return a book", return_action),
            MenuItem("3", "v", "Reserve an out-of-stock book", reserve_action),
            MenuItem("4", "c", "Cancel a reservation", cancel_reservation_action),
            MenuItem("5", "s", "Search books", search_books_interactive),
            MenuItem("6", "m", "My circulation history", my_history_action),
            MenuItem("7", "t", "Book status query", show_book_status_interactive),
        ],
        back_label=back_label,
        back_shortcut=back_shortcut,
        help_callback=show_help_menu,
    )
    menu.run()
