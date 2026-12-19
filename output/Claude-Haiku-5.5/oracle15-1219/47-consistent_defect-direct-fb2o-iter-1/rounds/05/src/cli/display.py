"""Formatting helpers for tables and detail views."""
from cli.menu_utils import prompt

BOOK_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
                ("Category", "Category"), ("Publisher", "Publisher"), ("Published", "PublishTime"),
                ("Stock", "NumStorage"), ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")]
USER_COLUMNS = [("Student ID", "StudentId"), ("Name", "Name"), ("Role", "role"),
                ("Contact", "tel"), ("Created", "CreateTime")]
LOAN_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Borrowed", "BorrowTime"),
                ("Due", "due_date"), ("Status", "status")]
RETURNED_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Borrowed", "BorrowTime"),
                    ("Returned", "ReturnTime"), ("Status", "status")]
RESERVATION_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Reserved", "BorrowTime"),
                       ("Status", "status")]
BOOK_LOAN_COLUMNS = [("Student ID", "StudentId"), ("Borrowed", "BorrowTime"),
                     ("Due", "due_date"), ("Status", "status")]
BOOK_RESERVATION_COLUMNS = [("Student ID", "StudentId"), ("Queue", "BookingState"), ("Reserved", "BorrowTime")]
LOW_STOCK_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Stock", "NumStorage")]
FREQUENCY_COLUMNS = [("Book ID", "BookId"), ("Title", "BookName"), ("Times", "times")]
OVERDUE_COLUMNS = [("Student ID", "StudentId"), ("Book ID", "BookId"), ("Title", "BookName"),
                   ("Borrowed", "BorrowTime"), ("Due", "due_date")]


def _cell(value):
    return "" if value is None else str(value)


def _truncate(text, width):
    return text if len(text) <= width else text[:width - 3] + "..."


def print_table(columns, rows, max_width=28):
    if not rows:
        print("  (no records)")
        return
    widths = []
    for title, key in columns:
        width = len(title)
        for row in rows:
            width = max(width, min(len(_cell(row.get(key))), max_width))
        widths.append(width)
    header = "  ".join(title.ljust(w) for (title, _), w in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        print("  ".join(_truncate(_cell(row.get(key)), max_width).ljust(w)
                        for (_, key), w in zip(columns, widths)))


def print_book_table(books):
    print_table(BOOK_COLUMNS, books)


def print_user_table(users):
    rows = []
    for user in users:
        entry = dict(user)
        entry["role"] = "Admin" if entry.get("IsAdmin") == 1 else "User"
        rows.append(entry)
    print_table(USER_COLUMNS, rows)


def print_book_detail(book):
    on_loan = (book.get("NumStorage") or 0) - (book.get("NumCanBorrow") or 0)
    fields = [("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
              ("Category", "Category"), ("Publisher", "Publisher"), ("Publish date", "PublishTime"),
              ("Total stock", "NumStorage"), ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged")]
    for label, key in fields:
        value = book.get(key)
        print(f"  {label:<14}: {_cell(value) or '-'}")
    print(f"  {'On loan':<14}: {on_loan}")


def print_user_detail(user):
    role = "Administrator" if user.get("IsAdmin") == 1 else "Regular user"
    print(f"  {'Student ID':<14}: {user.get('StudentId')}")
    print(f"  {'Name':<14}: {user.get('Name')}")
    print(f"  {'Role':<14}: {role}")
    print(f"  {'Contact':<14}: {_cell(user.get('tel')) or '-'}")
    print(f"  {'Created':<14}: {_cell(user.get('CreateTime'))}")


def book_search_prompt():
    """Ask for multiple optional search conditions. Returns a dict of keyword arguments or None."""
    print("Enter search conditions. Leave a field blank to skip it (at least one is required).")
    criteria = {
        "title": prompt("Title (partial match): "),
        "author": prompt("Author (exact match): "),
        "category": prompt("Category (exact match): "),
        "book_id": prompt("Book ID (exact match): "),
        "publisher": prompt("Publisher (exact match): "),
    }
    if any(len(value) > 50 for value in criteria.values()):
        print("Input error: each search term may be at most 50 characters.")
        return None
    if not any(criteria.values()):
        print("Input error: at least one search condition is required.")
        return None
    return criteria


def print_result(ok, message):
    from cli.menu_utils import print_result as _print_result
    _print_result(ok, message)
