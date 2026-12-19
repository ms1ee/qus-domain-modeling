"""Regular user menu: borrow, return, reserve and query functions."""
from menus.base_menu import ask, pause, print_header, print_result, print_table, run_menu
from menus.book_menu import book_status_action, search_books_action
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from services.user_service import user_service
from utils.validators import validator


def _logged_in():
    if auth_service.current_user is None:
        print("  [X] Please log in first.")
        pause()
        return False
    return True


def _sid():
    return auth_service.current_user["StudentId"]


def borrow_action():
    if not _logged_in():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print_result(*borrow_service.borrow_book(_sid(), book_id))
    pause()


def return_action():
    if not _logged_in():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print_result(*borrow_service.return_book(_sid(), book_id))
    pause()


def reserve_action():
    if not _logged_in():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print_result(*borrow_service.reserve_book(_sid(), book_id))
    pause()


def cancel_reservation_action():
    if not _logged_in():
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    print_result(*borrow_service.cancel_reservation(_sid(), book_id))
    pause()


def history_action():
    if not _logged_in():
        return
    history = query_service.get_user_history(_sid())
    print_header("MY CIRCULATION HISTORY")
    print("  Currently borrowed:")
    print_table(history["borrowed"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("DueDate", "Due date"), ("Status", "Status"),
    ])
    print("\n  Past returns:")
    print_table(history["returned"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned"),
    ])
    print("\n  Reservations (queue):")
    print_table(history["reserved"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueuePosition", "Queue #"),
    ])
    pause()


def account_action():
    if not _logged_in():
        return
    user = user_service.get_user_by_id(_sid())
    print_header("MY ACCOUNT")
    if user is None:
        print("  [X] Account not found.")
    else:
        print(f"  Student ID : {user['StudentId']}")
        print(f"  Name       : {user['Name']}")
        print(f"  Role       : {'Administrator' if int(user.get('IsAdmin') or 0) == 1 else 'Regular user'}")
        print(f"  Contact    : {user.get('tel') or '-'}")
        print(f"  Registered : {user.get('CreateTime')}")
    pause()


def run_user_menu(include_logout=True):
    if not _logged_in():
        return
    name = auth_service.current_user["Name"]
    run_menu(
        f"USER MENU - {name} ({_sid()})",
        [
            ("o", "Borrow a book", borrow_action),
            ("e", "Return a book", return_action),
            ("v", "Reserve a book (join queue)", reserve_action),
            ("c", "Cancel a reservation", cancel_reservation_action),
            ("s", "Search books", search_books_action),
            ("d", "Book status and details", book_status_action),
            ("m", "My circulation history", history_action),
            ("a", "My account", account_action),
        ],
        back_label="Logout" if include_logout else "Back to admin menu",
    )
