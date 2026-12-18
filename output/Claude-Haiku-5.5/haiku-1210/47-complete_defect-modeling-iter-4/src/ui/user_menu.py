"""Regular user menus: borrow, return, reserve and query. Also reused by administrators."""
from models.circulation import due_date_for  # noqa: F401  (used for documentation of due dates)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import (
    ask_valid, confirm, print_books, print_error, print_header,
    print_message, print_table,
)
from ui.forms import collect_search_conditions
from ui.menu import Menu
from utils.validators import validator


def borrow_flow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print_message(ok, message)


def return_flow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    print_message(ok, message)


def reserve_flow(student_id):
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print_message(ok, message)


def search_books_flow():
    print_header("BOOK SEARCH")
    print("Combine any conditions; leave a field empty to skip it. Title matching is fuzzy.")
    conditions = collect_search_conditions()
    if conditions is None:
        return
    books = book_service.search_books(**conditions)
    print(f"Found {len(books)} book(s).")
    print_books(books)


def show_book_status(status):
    book = status["book"]
    print_header(f"BOOK STATUS: {book.book_name}")
    print(f"Book ID: {book.book_id} | Author: {book.author} | Category: {book.category or '-'} "
          f"| Publisher: {book.publisher or '-'} | Published: {book.publish_time or '-'}")
    print(f"Stock: {book.num_storage} | Available: {book.num_can_borrow} | "
          f"Reserved: {book.num_bookinged} | Total circulations: {status['total_circulations']}")
    print("\n[Current loans]")
    loan_rows = []
    for loan in status["active_loans"]:
        due = due_date_for(loan["BorrowTime"]) or "-"
        loan_rows.append({"student": loan["StudentId"], "name": loan["Name"] or "-",
                          "borrow": loan["BorrowTime"], "due": due})
    print_table(loan_rows, [("student", "Student ID"), ("name", "Name"),
                            ("borrow", "Borrow Date"), ("due", "Due Date")])
    print("\n[Reservation queue]")
    queue_rows = [{"position": r["BookingState"], "student": r["StudentId"],
                   "name": r["Name"] or "-", "reserved": r["BorrowTime"]}
                  for r in status["reservations"]]
    print_table(queue_rows, [("position", "Queue No."), ("student", "Student ID"),
                             ("name", "Name"), ("reserved", "Reserved On")])


def book_status_flow():
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    show_book_status(status)


def my_history_flow(student_id):
    records = borrow_service.get_user_records(student_id)
    print_header("MY CIRCULATION HISTORY")
    print("\n[Currently borrowed]")
    print_table([{"book_id": r.book_id, "title": r.book_name or "-", "borrow": r.borrow_time,
                  "due": r.due_date, "status": "OVERDUE" if r.is_overdue else "On loan"}
                 for r in records["borrowed"]],
                [("book_id", "Book ID"), ("title", "Title"), ("borrow", "Borrow Date"),
                 ("due", "Due Date"), ("status", "Status")])
    print("\n[Reservations]")
    print_table([{"book_id": r.book_id, "title": r.book_name or "-", "queue": r.booking_state,
                  "reserved": r.borrow_time}
                 for r in records["reservations"]],
                [("book_id", "Book ID"), ("title", "Title"), ("queue", "Queue No."),
                 ("reserved", "Reserved On")])
    print("\n[Past records]")
    print_table([{"book_id": r.book_id, "title": r.book_name or "-", "borrow": r.borrow_time,
                  "return": r.return_time or "-"} for r in records["history"]],
                [("book_id", "Book ID"), ("title", "Title"), ("borrow", "Borrow Date"),
                 ("return", "Return Date")])


def query_menu():
    Menu("QUERY MENU", [
        ("1", "s", "Search books (multi-condition)", search_books_flow),
        ("2", "d", "Book status and circulation", book_status_flow),
        ("3", "m", "My circulation history", lambda: my_history_flow(auth_service.current_user.student_id)),
    ], back_label="Back", back_shortcut="x").run()


def run_user_menu(back_label="Logout"):
    """Regular user function menu. Operations always act on the logged-in account."""
    user = auth_service.current_user
    if user is None:
        print_error("Please log in first.")
        return
    Menu(f"USER MENU - {user.name} ({user.student_id})", [
        ("1", "b", "Borrow a book", lambda: borrow_flow(auth_service.current_user.student_id)),
        ("2", "r", "Return a book", lambda: return_flow(auth_service.current_user.student_id)),
        ("3", "v", "Reserve a book (queue when out of stock)",
         lambda: reserve_flow(auth_service.current_user.student_id)),
        ("4", "q", "Query books, status and my records", query_menu),
    ], back_label=back_label, back_shortcut="x").run()
