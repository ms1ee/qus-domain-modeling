"""Plain-text printers for books, users and circulation records."""


def _cut(value, width):
    text = "-" if value is None or value == "" else str(value)
    return text if len(text) <= width else text[: width - 1] + "~"


def print_book_table(books):
    if not books:
        print("  No books found.")
        return
    header = (f"  {'Book ID':<14} {'Title':<26} {'Author':<14} {'Category':<10} "
              f"{'Publisher':<16} {'Pub.date':<10} {'Stock':>5} {'Avail':>5} {'Resv':>4}")
    print(header)
    print("  " + "-" * (len(header) - 2))
    for b in books:
        print(f"  {_cut(b.book_id, 14):<14} {_cut(b.book_name, 26):<26} {_cut(b.author, 14):<14} "
              f"{_cut(b.category, 10):<10} {_cut(b.publisher, 16):<16} {_cut(b.publish_time, 10):<10} "
              f"{b.num_storage:>5} {b.num_can_borrow:>5} {b.num_bookinged:>4}")


def print_book_detail(book):
    print(f"  Title          : {book.book_name}")
    print(f"  Book ID        : {book.book_id}")
    print(f"  Author         : {book.author}")
    print(f"  Category       : {book.category or '-'}")
    print(f"  Publisher      : {book.publisher or '-'}")
    print(f"  Publication    : {book.publish_time or '-'}")
    print(f"  Stock          : {book.num_storage}")
    print(f"  Available      : {book.num_can_borrow}")
    print(f"  Reservations   : {book.num_bookinged}")
    print(f"  Created        : {book.create_time or '-'}")
    print(f"  Last updated   : {book.update_time or '-'}")


def print_user_table(users):
    if not users:
        print("  No users found.")
        return
    print(f"  {'Student ID':<14} {'Name':<18} {'Role':<14} {'Contact':<24} {'Created':<19}")
    print("  " + "-" * 92)
    for u in users:
        print(f"  {_cut(u.student_id, 14):<14} {_cut(u.name, 18):<18} {u.role_name():<14} "
              f"{_cut(u.tel, 24):<24} {_cut(u.create_time, 19):<19}")


def print_user_detail(user):
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name()} (IsAdmin={user.is_admin})")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")


def print_records(title, records, show_student=False):
    print(f"\n  -- {title} ({len(records)}) --")
    if not records:
        print("     (none)")
        return
    for rec in records:
        if rec.is_reservation():
            status = f"Reserved, queue number {rec.booking_state}"
        elif rec.borrow_state:
            status = f"Borrowed, due {rec.due_date() or '-'}"
            if rec.is_overdue():
                status += " [OVERDUE]"
        else:
            status = f"Returned on {rec.return_time or '-'}"
        who = f"{rec.student_id} | " if show_student else ""
        print(f"     {who}{rec.book_id} | {rec.book_name or '-'} | from {rec.borrow_time or '-'} | {status}")
