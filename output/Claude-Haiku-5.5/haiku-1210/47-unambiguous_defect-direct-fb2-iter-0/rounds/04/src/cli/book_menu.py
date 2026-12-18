"""Book management menus: CRUD, multi-condition search and book status."""
from cli.common import (MenuItem, ask, ask_valid, confirm, pause, print_header,
                        print_table, run_menu, show_result)
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_HEADERS = ["Book ID", "Title", "Author", "Category", "Publisher",
                "Publish date", "Stock", "Available", "Reserved"]


def print_books(books):
    rows = [[b["BookId"], b["BookName"], b["Auth"], b["Category"] or "-",
             b["Publisher"] or "-", b["PublishTime"] or "-", b["NumStorage"],
             b["NumCanBorrow"], b["NumBookinged"]] for b in books]
    print_table(BOOK_HEADERS, rows)


def show_book_status(book_id=None):
    """Show book details, current loans and the reservation queue."""
    bid = book_id or ask_valid("Book ID", validator.validate_book_id)
    if not bid:
        return
    status = borrow_service.get_book_status(bid)
    if status is None:
        show_result(False, f"Book '{bid}' was not found.")
        pause()
        return
    book = status["book"]
    print_header(f"BOOK STATUS - {book['BookName']}")
    on_loan = int(book["NumStorage"]) - int(book["NumCanBorrow"])
    details = [
        ("Book ID", book["BookId"]),
        ("Title", book["BookName"]),
        ("Author", book["Auth"]),
        ("Category", book["Category"] or "-"),
        ("Publisher", book["Publisher"] or "-"),
        ("Publish date", book["PublishTime"] or "-"),
        ("Total stock", book["NumStorage"]),
        ("Available", book["NumCanBorrow"]),
        ("On loan", on_loan),
        ("Reserved (queue)", book["NumBookinged"]),
    ]
    for label, value in details:
        print(f"  {label:<18}: {value}")
    print("\n  Current loans:")
    print_table(["Student ID", "Name", "Borrowed", "Due date", "Status"],
                [[l["StudentId"], l["Name"], l["BorrowTime"], l["DueDate"],
                  "OVERDUE" if l["Overdue"] else "On loan"] for l in status["loans"]])
    print("\n  Reservation queue:")
    print_table(["Queue #", "Student ID", "Name"],
                [[q["QueuePosition"], q["StudentId"], q["Name"]] for q in status["queue"]])
    pause()


def _prompt_book_fields():
    title = ask_valid("Title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return None
    author = ask_valid("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return None
    category = ask_valid("Category (optional, max 10 characters)", validator.validate_category, optional=True)
    if category is None:
        return None
    publisher = ask_valid("Publisher (optional, max 30 characters)", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    publish_time = ask_valid("Publication date (YYYY-MM-DD, optional)",
                             validator.validate_optional_date, optional=True)
    if publish_time is None:
        return None
    stock = ask_valid("Stock quantity (whole number, 0 or more)", validator.validate_stock)
    if stock is None:
        return None
    return {
        "book_name": title,
        "auth": author,
        "category": category or None,
        "publisher": publisher or None,
        "publish_time": publish_time or None,
        "num_storage": stock,
    }


def add_book_flow():
    print_header("ADD BOOK")
    print("Type / at any prompt to cancel.")
    bid = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
    if bid is None:
        print("Cancelled.")
        return
    if book_service.get_book_by_id(bid) is not None:
        show_result(False, f"Book ID '{bid}' already exists. Use 'Update book' to change its information.")
        pause()
        return
    fields = _prompt_book_fields()
    if fields is None:
        print("Cancelled.")
        return
    ok, msg = book_service.add_book(book_name=fields["book_name"], book_id=bid,
                                    auth=fields["auth"], category=fields["category"],
                                    publisher=fields["publisher"],
                                    publish_time=fields["publish_time"],
                                    num_storage=fields["num_storage"])
    show_result(ok, msg)
    pause()


def update_book_flow():
    print_header("UPDATE BOOK")
    bid = ask_valid("Book ID to update", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, f"Book '{bid}' was not found.")
        pause()
        return
    print_books([book])
    print("Press Enter to keep the current value of a field.")
    title = ask_valid(f"Title [{book['BookName']}]", validator.validate_book_name, optional=True)
    if title is None:
        return
    author = ask_valid(f"Author [{book['Auth']}]", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask_valid(f"Category [{book['Category'] or '-'}]", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_valid(f"Publisher [{book['Publisher'] or '-'}]", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    publish_time = ask_valid(f"Publication date [{book['PublishTime'] or '-'}]",
                             validator.validate_optional_date, optional=True)
    if publish_time is None:
        return
    stock = ask_valid(f"Total stock [{book['NumStorage']}]", validator.validate_stock, optional=True)
    if stock is None:
        return
    ok, msg = book_service.update_book(
        bid,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    show_result(ok, msg)
    pause()


def delete_book_flow():
    print_header("DELETE BOOK")
    bid = ask_valid("Book ID to delete", validator.validate_book_id)
    if bid is None:
        return
    book = book_service.get_book_by_id(bid)
    if book is None:
        show_result(False, f"Book '{bid}' was not found.")
        pause()
        return
    print_books([book])
    if not confirm(f"Permanently delete '{book['BookName']}' ({bid})?"):
        show_result(False, "Deletion cancelled.")
        pause()
        return
    ok, msg = book_service.delete_book(bid)
    show_result(ok, msg)
    pause()


def search_books_flow():
    print_header("BOOK SEARCH")
    print("Enter one or more criteria; leave blank to skip. Title is a fuzzy match; other fields are exact.")
    title = ask("Title keyword (fuzzy): ")
    author = ask("Author (exact): ")
    category = ask("Category (exact): ")
    book_id = ask("Book ID (exact): ")
    publisher = ask("Publisher (exact): ")
    books = book_service.search_books(title=title or None, author=author or None,
                                      category=category or None, book_id=book_id or None,
                                      publisher=publisher or None)
    if not books:
        print("\n  No matching books found.")
    else:
        print(f"\n  {len(books)} book(s) found:")
        print_books(books)
    pause()


def list_all_books_flow():
    print_header("ALL BOOKS")
    print_books(book_service.list_books())
    pause()


def book_management_menu():
    items = [
        MenuItem("1", "a", "Add book", add_book_flow),
        MenuItem("2", "u", "Update book information", update_book_flow),
        MenuItem("3", "d", "Delete book", delete_book_flow),
        MenuItem("4", "s", "Search books (multi-condition)", search_books_flow),
        MenuItem("5", "k", "Book status and circulation details", lambda: show_book_status()),
        MenuItem("6", "l", "List all books", list_all_books_flow),
    ]
    return run_menu("BOOK MANAGEMENT", items, exit_label="Back")
