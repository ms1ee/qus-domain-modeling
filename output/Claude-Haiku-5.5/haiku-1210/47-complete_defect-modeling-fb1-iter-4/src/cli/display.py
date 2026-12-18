"""Formatting helpers for books, users, circulation records and statistics."""


def _cut(value, width):
    text = "" if value is None else str(value)
    if len(text) <= width:
        return text
    return text[: max(width - 3, 0)] + "..."


def print_books_table(books):
    if not books:
        print("No books found.")
        return
    header = (f"{'Book ID':<16}{'Title':<32}{'Author':<16}{'Category':<12}"
              f"{'Publisher':<18}{'Published':<12}{'Stock':>6}{'Avail':>7}{'Resv':>6}")
    print(header)
    print("-" * len(header))
    for book in books:
        print(f"{_cut(book.book_id, 15):<16}{_cut(book.book_name, 31):<32}"
              f"{_cut(book.auth, 15):<16}{_cut(book.category, 11):<12}"
              f"{_cut(book.publisher, 17):<18}{_cut(book.publish_time, 10):<12}"
              f"{book.num_storage:>6}{book.num_can_borrow:>7}{book.num_bookinged:>6}")
    print(f"Total: {len(books)} book(s)")


def print_book_detail(book, status=None):
    print("-" * 56)
    print(f"Title            : {book.book_name}")
    print(f"Book ID          : {book.book_id}")
    print(f"Author           : {book.auth}")
    print(f"Category         : {book.category or '-'}")
    print(f"Publisher        : {book.publisher or '-'}")
    print(f"Publication date : {book.publish_time or '-'}")
    print(f"Total stock      : {book.num_storage}")
    print(f"Available now    : {book.num_can_borrow}")
    print(f"Reservations     : {book.num_bookinged}")
    if status:
        print(f"Times circulated : {status['circulation_count']}")
        print("Current loans:")
        if not status["active_loans"]:
            print("    none")
        for loan in status["active_loans"]:
            print(f"    Student {loan['StudentId']} borrowed on {loan['BorrowTime']}")
        print("Reservation queue:")
        if not status["reservations"]:
            print("    none")
        for res in status["reservations"]:
            print(f"    #{res['QueueNumber']} Student {res['StudentId']} (reserved {res['ReservedOn']})")
    print("-" * 56)


def print_users_table(users):
    if not users:
        print("No users found.")
        return
    header = f"{'Student ID':<16}{'Name':<22}{'Role':<16}{'Contact':<26}{'Created':<20}"
    print(header)
    print("-" * len(header))
    for user in users:
        print(f"{_cut(user.student_id, 15):<16}{_cut(user.name, 21):<22}"
              f"{user.role_name:<16}{_cut(user.tel, 25):<26}{_cut(user.create_time, 19):<20}")
    print(f"Total: {len(users)} user(s)")


def print_user_detail(user):
    print("-" * 46)
    print(f"Student ID : {user.student_id}")
    print(f"Name       : {user.name}")
    print(f"Role       : {user.role_name}")
    print(f"Contact    : {user.tel or '-'}")
    print(f"Created    : {user.create_time or '-'}")
    print(f"Updated    : {user.update_time or '-'}")
    print("-" * 46)


def print_loans(rows, title="Active loans"):
    print(f"{title}:")
    if not rows:
        print("    none")
        return
    header = f"{'Student ID':<14}{'Book ID':<16}{'Title':<28}{'Borrowed':<12}{'Due':<12}{'Status':<10}"
    print(header)
    print("-" * len(header))
    for row in rows:
        status = "OVERDUE" if row.get("Overdue") else "On time"
        print(f"{_cut(row['StudentId'], 13):<14}{_cut(row['BookId'], 15):<16}"
              f"{_cut(row.get('BookName'), 27):<28}{_cut(row['BorrowTime'], 11):<12}"
              f"{_cut(row.get('DueDate'), 11):<12}{status:<10}")
    print(f"Total: {len(rows)} loan(s)")


def print_reservations(rows):
    print("Reservation queue:")
    if not rows:
        print("    none")
        return
    header = f"{'Book ID':<16}{'Title':<28}{'Queue':>6}  {'Student ID':<14}{'Reserved':<12}"
    print(header)
    print("-" * len(header))
    for row in rows:
        print(f"{_cut(row['BookId'], 15):<16}{_cut(row.get('BookName'), 27):<28}"
              f"{row['BookingState']:>6}  {_cut(row['StudentId'], 13):<14}{_cut(row['BorrowTime'], 11):<12}")
    print(f"Total: {len(rows)} reservation(s)")


def print_history(history):
    sections = (("Currently borrowed", "borrowed"),
                ("Reservations", "reservations"),
                ("Past returns", "returned"))
    for title, key in sections:
        items = history.get(key, [])
        print(f"\n{title} ({len(items)}):")
        if not items:
            print("    none")
            continue
        for item in items:
            name = _cut(item.get("BookName"), 30)
            if key == "borrowed":
                status = "OVERDUE" if item.get("Overdue") else "on time"
                print(f"    {item['BookId']} | {name} | borrowed {item['BorrowTime']} | "
                      f"due {item.get('DueDate')} | {status}")
            elif key == "reservations":
                print(f"    {item['BookId']} | {name} | queue #{item['BookingState']} | "
                      f"reserved {item['BorrowTime']}")
            else:
                print(f"    {item['BookId']} | {name} | borrowed {item['BorrowTime']} | "
                      f"returned {item.get('ReturnTime') or '-'}")


def print_summary(summary):
    print("-" * 46)
    print(f"Total books          : {summary['total_books']}")
    print(f"Total users          : {summary['total_users']}")
    print(f"Current loans        : {summary['active_loans']}")
    print(f"Overdue loans        : {summary['overdue_loans']}")
    print(f"Current reservations : {summary['active_reservations']}")
    print("-" * 46)


def print_low_stock(rows, threshold):
    print(f"Books with stock quantity below {threshold}:")
    if not rows:
        print("    none")
        return
    for row in rows:
        print(f"    {_cut(row['BookName'], 40):<42} stock: {row['NumStorage']} (ID {row['BookId']})")


def print_frequency(rows):
    print(f"{'Rank':<6}{'Book ID':<16}{'Title':<36}{'Times':>8}")
    print("-" * 66)
    for rank, row in enumerate(rows, start=1):
        print(f"{rank:<6}{_cut(row['BookId'], 15):<16}{_cut(row['BookName'], 35):<36}{row['Times']:>8}")
