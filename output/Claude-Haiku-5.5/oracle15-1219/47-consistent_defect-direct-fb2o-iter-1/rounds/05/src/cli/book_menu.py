"""Administrator book management: list, add, update, delete, search and status."""
from cli.display import print_book_detail, print_book_table, print_table, BOOK_LOAN_COLUMNS, \
    BOOK_RESERVATION_COLUMNS
from cli.menu_utils import Menu, MenuItem, ask_valid, confirm, pause, print_result, print_title
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from cli.display import book_search_prompt
from utils.validators import validator


def _admin_guard():
    if not auth_service.is_admin():
        print_result(False, "Access denied: administrator privileges required.")
        return False
    return True


class BookManagementMenu:
    def __init__(self):
        self.menu = Menu("BOOK MANAGEMENT", [
            MenuItem("1", "l", "List all books", self.list_books),
            MenuItem("2", "a", "Add a book", self.add_book),
            MenuItem("3", "u", "Update book information", self.update_book),
            MenuItem("4", "d", "Delete a book", self.delete_book),
            MenuItem("5", "s", "Search books", self.search),
            MenuItem("6", "t", "Book status (circulation)", self.status),
            MenuItem("0", "b", "Back", None, back=True),
        ])

    def run(self):
        if _admin_guard():
            self.menu.run()

    def list_books(self):
        print_title("ALL BOOKS")
        print_book_table(book_service.get_all_books())
        pause()

    def add_book(self):
        print_title("ADD A BOOK")
        title = ask_valid("Book title", validator.validate_book_name)
        if title is None:
            print("Cancelled.")
            pause()
            return
        bid = ask_valid("Book ID (ISBN recommended)", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
            pause()
            return
        author = ask_valid("Author", validator.validate_author)
        category = ask_valid("Category", validator.validate_category, optional=True)
        publisher = ask_valid("Publisher", validator.validate_publisher, optional=True)
        pub_date = ask_valid("Publication date (YYYY-MM-DD)", validator.validate_date, optional=True)
        stock = ask_valid("Stock quantity", validator.validate_quantity)
        if None in (author, category, publisher, pub_date, stock):
            print("Cancelled.")
            pause()
            return
        ok, msg = book_service.add_book(title, bid, author, category=category or None,
                                        publisher=publisher or None, publish_time=pub_date or None,
                                        num_storage=stock)
        print_result(ok, msg)
        pause()

    def update_book(self):
        print_title("UPDATE BOOK")
        bid = ask_valid("Book ID to update", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
            pause()
            return
        book = book_service.get_book_by_id(bid)
        if book is None:
            print_result(False, "Book not found.")
            pause()
            return
        print("Current information:")
        print_book_detail(book)
        print("\nPress Enter to keep the current value.")
        title = ask_valid(f"New title [{book['BookName']}]", validator.validate_book_name, optional=True)
        author = ask_valid(f"New author [{book['Auth']}]", validator.validate_author, optional=True)
        category = ask_valid(f"New category [{book['Category'] or '-'}]", validator.validate_category,
                             optional=True)
        publisher = ask_valid(f"New publisher [{book['Publisher'] or '-'}]", validator.validate_publisher,
                              optional=True)
        pub_date = ask_valid(f"New publication date [{book['PublishTime'] or '-'}]",
                             validator.validate_date, optional=True)
        stock = ask_valid(f"New stock quantity [{book['NumStorage']}]", validator.validate_quantity,
                          optional=True)
        if None in (title, author, category, publisher, pub_date, stock):
            print("Cancelled.")
            pause()
            return
        ok, msg = book_service.update_book(bid, book_name=title or None, auth=author or None,
                                           category=category or None, publisher=publisher or None,
                                           publish_time=pub_date or None, num_storage=stock or None)
        print_result(ok, msg)
        pause()

    def delete_book(self):
        print_title("DELETE A BOOK")
        bid = ask_valid("Book ID to delete", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
            pause()
            return
        if not confirm(f"Are you sure you want to delete book '{bid}'? This cannot be undone."):
            print("Deletion cancelled.")
            pause()
            return
        ok, msg = book_service.delete_book(bid)
        print_result(ok, msg)
        pause()

    def search(self):
        print_title("SEARCH BOOKS")
        criteria = book_search_prompt()
        if criteria is not None:
            results = book_service.search_books(**criteria)
            print(f"\nFound {len(results)} book(s):")
            print_book_table(results)
        pause()

    def status(self):
        print_title("BOOK CIRCULATION STATUS")
        bid = ask_valid("Book ID", validator.validate_book_id)
        if bid is None:
            print("Cancelled.")
            pause()
            return
        info = borrow_service.get_book_circulation(bid)
        if info is None:
            print_result(False, "Book not found.")
        else:
            print()
            print_book_detail(info["book"])
            print("\nCurrent loans:")
            print_table(BOOK_LOAN_COLUMNS, info["loans"])
            print("\nReservation queue:")
            print_table(BOOK_RESERVATION_COLUMNS, info["reservations"])
        pause()
