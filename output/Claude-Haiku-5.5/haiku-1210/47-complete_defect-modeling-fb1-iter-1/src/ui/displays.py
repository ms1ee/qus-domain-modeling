"""Shared display helpers for books, users and circulation records."""
from ui.console import print_info, print_section, print_table


def _value(value):
    return "-" if value in (None, "") else value


def print_book_table(books):
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
               "Stock", "Available", "Reserved"]
    rows = [[b.book_id, b.book_name, b.author, _value(b.category), _value(b.publisher),
             _value(b.publish_time), b.num_storage, b.num_can_borrow, b.num_booked]
            for b in books]
    print_table(headers, rows)


def print_book_detail(book):
    print_section("Book details")
    fields = [
        ("Book ID", book.book_id), ("Title", book.book_name), ("Author", book.author),
        ("Category", book.category), ("Publisher", book.publisher),
        ("Published", book.publish_time), ("Stock", book.num_storage),
        ("Available", book.num_can_borrow), ("Reserved", book.num_booked),
    ]
    for label, value in fields:
        print(f"  {label:<12}: {_value(value)}")


def print_user_table(users):
    headers = ["Student ID", "Name", "Role", "Contact", "Created"]
    rows = [[u.student_id, u.name, u.role_name, _value(u.tel), _value(u.create_time)] for u in users]
    print_table(headers, rows)


def status_text(record):
    if record.borrow_state:
        return "OVERDUE" if record.is_overdue else "BORROWED"
    if record.is_reservation:
        return f"RESERVED (queue #{record.booking_state})"
    return "RETURNED"


def print_circulation_table(records):
    headers = ["Record", "Student ID", "Book ID", "Title", "Borrowed", "Due", "Returned", "Status"]
    rows = [[r.record_id, r.student_id, r.book_id, _value(r.book_name), _value(r.borrow_time),
             _value(r.due_date), _value(r.return_time), status_text(r)] for r in records]
    print_table(headers, rows)


def print_book_status(status):
    print_book_detail(status["book"])
    print_section(f"Active loans ({len(status['loans'])})")
    print_circulation_table(status["loans"])
    print_section(f"Reservation queue ({len(status['reservations'])})")
    print_circulation_table(status["reservations"])
    print_info(f"Completed loans recorded for this book: {status['returned_count']}")
