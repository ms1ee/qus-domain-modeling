"""Regular user menu. Administrators reach it as 'regular user functions' and may enter any student ID."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.book_menu import run_book_search, run_book_status
from ui.console import ask, choose, press_enter, print_table, run_action
from utils.validators import validator

RECORD_COLUMNS_BORROWED = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                           ("DueDate", "Due date"), ("Overdue", "Overdue")]
RECORD_COLUMNS_RESERVED = [("BookId", "Book ID"), ("BookName", "Title"), ("BookingState", "Queue no.")]
RECORD_COLUMNS_HISTORY = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                          ("ReturnTime", "Returned")]


def _acting_student(is_admin):
    """Regular users always act on their own account; administrators enter the student ID."""
    if not is_admin:
        return auth_service.current_user["StudentId"]
    return ask("Student ID", validator.validate_student_id)


def _show(ok, message):
    print(f"  {message}")


def _borrow_flow(is_admin):
    sid = _acting_student(is_admin)
    if sid is None:
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _show(*borrow_service.borrow_book(sid, bid))


def _return_flow(is_admin):
    sid = _acting_student(is_admin)
    if sid is None:
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _show(*borrow_service.return_book(sid, bid))


def _reserve_flow(is_admin):
    sid = _acting_student(is_admin)
    if sid is None:
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _show(*borrow_service.reserve_book(sid, bid))


def _cancel_reservation_flow(is_admin):
    sid = _acting_student(is_admin)
    if sid is None:
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    _show(*borrow_service.cancel_reservation(sid, bid))


def _records_flow(is_admin):
    sid = _acting_student(is_admin)
    if sid is None:
        return
    records = borrow_service.get_user_records(sid)
    if records is None:
        print("  Could not load circulation records. Please try again later.")
        return
    print(f"\n  Currently borrowed ({len(records['borrowed'])}):")
    print_table(records["borrowed"], RECORD_COLUMNS_BORROWED)
    print(f"\n  Reservation queue ({len(records['reserved'])}):")
    print_table(records["reserved"], RECORD_COLUMNS_RESERVED)
    print(f"\n  History ({len(records['history'])}):")
    print_table(records["history"], RECORD_COLUMNS_HISTORY)
    press_enter()


def run_user_menu():
    is_admin = auth_service.is_admin()
    user = auth_service.current_user
    title = f"{'USER FUNCTIONS (ADMIN)' if is_admin else 'USER MENU'} - {user['Name']}"
    while True:
        choice = choose(title, [
            ("1", "b", "Borrow a book"),
            ("2", "t", "Return a book"),
            ("3", "v", "Reserve a book (join queue)"),
            ("4", "c", "Cancel a reservation"),
            ("5", "m", "My circulation records"),
            ("6", "s", "Search books"),
            ("7", "d", "Book status / details"),
            ("0", "x", "Back to previous menu"),
        ])
        if choice == "0":
            return
        if choice == "1":
            run_action(_borrow_flow, is_admin)
        elif choice == "2":
            run_action(_return_flow, is_admin)
        elif choice == "3":
            run_action(_reserve_flow, is_admin)
        elif choice == "4":
            run_action(_cancel_reservation_flow, is_admin)
        elif choice == "5":
            run_action(_records_flow, is_admin)
        elif choice == "6":
            run_action(run_book_search)
        elif choice == "7":
            run_action(run_book_status)
