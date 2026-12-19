"""Formatting helpers for tables and detail views."""
from config.settings import LOAN_PERIOD_DAYS
from ui.console import print_info


def _cut(value, width):
    text = "" if value is None else str(value)
    return text if len(text) <= width else text[: width - 3] + "..."


def print_book_table(books):
    if not books:
        print_info("No books found.")
        return
    header = (f"{'Book ID':<16}{'Title':<30}{'Author':<16}{'Category':<12}{'Publisher':<20}"
              f"{'Pub. date':<12}{'Stock':>6}{'Avail.':>8}{'Reserved':>10}")
    print(header)
    print("-" * len(header))
    for b in books:
        print(f"{_cut(b.book_id, 16):<16}{_cut(b.book_name, 30):<30}{_cut(b.auth, 16):<16}"
              f"{_cut(b.category, 12):<12}{_cut(b.publisher, 20):<20}{_cut(b.publish_time, 12):<12}"
              f"{b.num_storage:>6}{b.num_can_borrow:>8}{b.num_booked:>10}")


def print_book_details(book):
    rows = [
        ("Book ID", book.book_id),
        ("Title", book.book_name),
        ("Author", book.auth),
        ("Category", book.category or "-"),
        ("Publisher", book.publisher or "-"),
        ("Publication date", book.publish_time or "-"),
        ("Stock", book.num_storage),
        ("Available", book.num_can_borrow),
        ("Reservations", book.num_booked),
    ]
    for label, value in rows:
        print(f"  {label:<18}: {value}")


def print_user_table(users):
    if not users:
        print_info("No users found.")
        return
    header = f"{'Student ID':<16}{'Name':<22}{'Role':<16}{'Contact':<26}{'Created':<20}"
    print(header)
    print("-" * len(header))
    for u in users:
        print(f"{_cut(u.student_id, 16):<16}{_cut(u.name, 22):<22}{u.role_name:<16}"
              f"{_cut(u.tel, 26):<26}{_cut(u.create_time, 20):<20}")


def print_user_details(user):
    print(f"  {'Student ID':<14}: {user.student_id}")
    print(f"  {'Name':<14}: {user.name}")
    print(f"  {'Role':<14}: {user.role_name}")
    print(f"  {'Contact':<14}: {user.tel or '-'}")
    print(f"  {'Created':<14}: {user.create_time or '-'}")
    print(f"  {'Updated':<14}: {user.update_time or '-'}")


def print_loans(loans):
    if not loans:
        print_info("  (none)")
        return
    header = f"  {'Student ID':<14}{'Book ID':<16}{'Title':<28}{'Borrowed':<12}{'Due date':<12}{'Status':<10}"
    print(header)
    for loan in loans:
        due = loan.due_date(LOAN_PERIOD_DAYS)
        status = "OVERDUE" if loan.is_overdue(LOAN_PERIOD_DAYS) else "On time"
        print(f"  {_cut(loan.student_id, 14):<14}{_cut(loan.book_id, 16):<16}{_cut(loan.book_name, 28):<28}"
              f"{_cut(loan.borrow_time, 12):<12}{(due.isoformat() if due else '-'):<12}{status:<10}")


def print_returned(records):
    if not records:
        print_info("  (none)")
        return
    header = f"  {'Book ID':<16}{'Title':<30}{'Borrowed':<12}{'Returned':<12}"
    print(header)
    for rec in records:
        print(f"  {_cut(rec.book_id, 16):<16}{_cut(rec.book_name, 30):<30}"
              f"{_cut(rec.borrow_time, 12):<12}{_cut(rec.return_time, 12):<12}")


def print_reservations(records):
    if not records:
        print_info("  (none)")
        return
    header = f"  {'Queue #':<9}{'Student ID':<14}{'Book ID':<16}{'Title':<30}{'Reserved on':<12}"
    print(header)
    for rec in records:
        print(f"  {rec.booking_state:<9}{_cut(rec.student_id, 14):<14}{_cut(rec.book_id, 16):<16}"
              f"{_cut(rec.book_name, 30):<30}{_cut(rec.borrow_time, 12):<12}")
