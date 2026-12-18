"""Actions shared by the regular user menu and the administrator menu."""
from cli.console import (
    ask,
    ask_password,
    ask_secret_validated,
    ask_validated,
    confirm,
    pause,
    print_book_detail,
    print_books,
    print_error,
    print_header,
    print_info,
    print_section,
    print_success,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.circulation_utils import due_date_of, is_overdue
from services.user_service import user_service
from utils.validators import validator


def _show_result(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()


def action_register():
    """Register a new regular user (used by the main menu and admin user management)."""
    print_header("User Registration")
    print_info("Enter your details. Type 'b' at any prompt to cancel.")
    student_id = ask_validated("Student ID (3-20 letters/digits)", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_validated("Name (1-20 Chinese/English characters)", validator.validate_name)
    if name is None:
        return
    while True:
        password = ask_secret_validated(
            "Password (6-32 characters, no spaces)", validator.validate_password
        )
        confirm_pwd = ask_password("Confirm password")
        if password == confirm_pwd:
            break
        print_error("The two passwords do not match. Please try again.")
    tel = ask_validated("Contact (phone or email)", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    _show_result(ok, msg)


def action_borrow(student_id):
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, msg = borrow_service.borrow_book(student_id, book_id)
    _show_result(ok, msg)


def action_return(student_id):
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, msg = borrow_service.return_book(student_id, book_id)
    _show_result(ok, msg)


def action_reserve(student_id):
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, msg = borrow_service.reserve_book(student_id, book_id)
    _show_result(ok, msg)


def action_search():
    print_header("Search Books")
    print_info("Fill in one or more conditions; leave a field empty to skip it.")
    print_info("Title is a fuzzy match; author, category, ID and publisher are exact matches.")
    terms = {
        "title": ask("Title keyword"),
        "author": ask("Author"),
        "category": ask("Category"),
        "book_id": ask("Book ID"),
        "publisher": ask("Publisher"),
    }
    if not any(terms.values()):
        print_error("Enter at least one search condition.")
        pause()
        return
    for label, value in terms.items():
        ok, err = validator.validate_search_term(value)
        if not ok:
            print_error(f"{label}: {err}")
            pause()
            return
    books = book_service.search_books(**terms)
    print_books(books)
    print_info(f"{len(books)} book(s) found.")
    pause()


def action_book_details():
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error(f"Book {book_id} does not exist.")
        pause()
        return
    print_header(f"Book Details - {book.bookName}")
    print_book_detail(book)
    circulation = borrow_service.get_book_circulation(book.bookId)
    if circulation is None:
        print_error("Circulation status is unavailable due to a database error.")
    else:
        print_section("Current loans")
        if not circulation["loans"]:
            print("  No active loans.")
        for row in circulation["loans"]:
            status = "OVERDUE" if is_overdue(row["BorrowTime"]) else "on time"
            print(
                f"  {row['StudentId']:<14}{row['Name']:<16}borrowed {row['BorrowTime']}"
                f"  due {due_date_of(row['BorrowTime'])}  [{status}]"
            )
        print_section("Reservation queue")
        if not circulation["reservations"]:
            print("  Queue is empty.")
        for row in circulation["reservations"]:
            print(f"  #{row['BookingState']}  {row['StudentId']:<14}{row['Name']}")
        print_section("Circulation statistics")
        print(f"  Returned records: {circulation['returned_records']}")
    pause()


def action_history(student_id):
    data = borrow_service.get_user_history(student_id)
    if data is None:
        print_error("History is unavailable due to a database error.")
        pause()
        return
    print_header("My Circulation History")
    print_section(f"Currently borrowed ({len(data['borrowed'])})")
    for r in data["borrowed"]:
        status = "OVERDUE" if is_overdue(r.borrowTime) else "on time"
        print(
            f"  {r.bookId:<14}{r.bookName or '-':<26}borrowed {r.borrowTime}"
            f"  due {due_date_of(r.borrowTime)}  [{status}]"
        )
    print_section(f"Reservations ({len(data['reserved'])})")
    for r in data["reserved"]:
        print(f"  {r.bookId:<14}{r.bookName or '-':<26}queue number {r.bookingState}")
    print_section(f"Returned history ({len(data['returned'])})")
    for r in data["returned"]:
        print(
            f"  {r.bookId:<14}{r.bookName or '-':<26}borrowed {r.borrowTime}"
            f"  returned {r.returnTime or '-'}"
        )
    pause()


def action_change_password(student_id):
    print_header("Change Password")
    old_password = ask_password("Current password")
    new_password = ask_secret_validated("New password (6-32 characters, no spaces)", validator.validate_password)
    if new_password == old_password:
        print_error("The new password must differ from the current password.")
        pause()
        return
    if not confirm("Change your password?"):
        print_info("Password change cancelled.")
        pause()
        return
    ok, msg = user_service.change_password(student_id, old_password, new_password)
    _show_result(ok, msg)
    if ok and auth_service.current_user is not None:
        refreshed = user_service.get_user_by_id(student_id)
        if refreshed is not None:
            auth_service.current_user = refreshed
