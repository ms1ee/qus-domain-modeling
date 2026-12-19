"""Book management menu (administrators) and book search (all users)."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import EXIT, Menu, MenuItem, collect, confirm, pause, print_table, report, ask
from ui.help import HELP_BOOK
from utils.validators import validator
from services.import_export_service import import_export_service

BOOK_COLUMNS = [("BookId", "Book ID"), ("Title", "Title"), ("Author", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"),
                ("Published", "Published"), ("Stock", "Stock"),
                ("Available", "Available"), ("Reserved", "Reserved")]
LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"),
                ("BorrowTime", "Borrowed on"), ("DueDate", "Due date"), ("Overdue", "Overdue")]
QUEUE_COLUMNS = [("Queue", "Position"), ("StudentId", "Student ID"), ("Name", "Name")]


def _book_row(book):
    return {"BookId": book.book_id, "Title": book.title, "Author": book.author,
            "Category": book.category or "-", "Publisher": book.publisher or "-",
            "Published": book.publish_time or "-", "Stock": book.num_storage,
            "Available": book.num_can_borrow, "Reserved": book.num_booked}


def print_books(books):
    print_table([_book_row(b) for b in books], BOOK_COLUMNS)


def _kv(value):
    """Translate an update-form value: '' keeps (None), '-' clears (''), else the text."""
    if value == "":
        return None
    if value == "-":
        return ""
    return value


class BookMenu:
    """Book menu. Administrators get CRUD and import/export; users get search and status."""

    def __init__(self, is_admin=False):
        self.is_admin = is_admin
        actions = []
        if is_admin:
            actions += [("Add a new book", "a", self.add_book),
                        ("Update book information", "u", self.update_book),
                        ("Delete a book", "d", self.delete_book)]
        actions += [("Search books (multi-condition)", "s", self.search),
                    ("List all books", "l", self.list_all),
                    ("Book status and circulation", "t", self.status)]
        if is_admin:
            actions += [("Import books (JSON/CSV)", "i", self.import_books),
                        ("Export books (JSON)", "e", self.export_books)]
        items = [MenuItem(str(n), shortcut, label, handler)
                 for n, (label, shortcut, handler) in enumerate(actions, start=1)]
        title = "BOOK MANAGEMENT" if is_admin else "BOOK SEARCH AND STATUS"
        self.menu = Menu(title, items, back_label="Back", help_text=HELP_BOOK)

    def run(self):
        return self.menu.run()

    def add_book(self):
        values = collect([
            ("title", "Book title (1-30 characters)", validator.validate_book_name, False),
            ("book_id", "Book ID", validator.validate_book_id, False),
            ("author", "Author (1-20 characters)", validator.validate_author, False),
            ("category", "Category (optional)", validator.validate_category, True),
            ("publisher", "Publisher (optional)", validator.validate_publisher, True),
            ("publish_time", "Publication date YYYY-MM-DD (optional)", validator.validate_date, True),
            ("stock", "Stock quantity", validator.validate_stock, False),
        ])
        if values is None:
            return None
        report(book_service.add_book(values["title"], values["book_id"], values["author"],
                                     values["category"] or None, values["publisher"] or None,
                                     values["publish_time"] or None, values["stock"]))
        pause()
        return None

    def update_book(self):
        book_id = ask("Book ID to update", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("  ! Book not found.")
            pause()
            return None
        print_books([book])
        print("  Press Enter to keep a value; type '-' to clear an optional field.")
        values = collect([
            ("title", "New title", None, True),
            ("author", "New author", None, True),
            ("category", "New category", None, True),
            ("publisher", "New publisher", None, True),
            ("publish_time", "New publication date YYYY-MM-DD", None, True),
            ("stock", "New stock quantity", None, True),
        ])
        if values is None:
            return None
        if values["title"]:
            ok, err = validator.validate_book_name(values["title"])
            if not ok:
                print(f"  ! {err}")
                pause()
                return None
        report(book_service.update_book(
            book_id,
            book_name=values["title"] or None,
            auth=values["author"] or None,
            category=_kv(values["category"]),
            publisher=_kv(values["publisher"]),
            publish_time=_kv(values["publish_time"]),
            num_storage=values["stock"] or None))
        pause()
        return None

    def delete_book(self):
        book_id = ask("Book ID to delete", validator.validate_book_id)
        if book_id is None:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print("  ! Book not found.")
            pause()
            return None
        if not confirm(f"Delete '{book.title}' ({book.book_id})? This cannot be undone."):
            print("  Deletion cancelled.")
            pause()
            return None
        report(book_service.delete_book(book_id))
        pause()
        return None

    def search(self):
        values = collect([
            ("book_id", "Book ID (exact, optional)", validator.validate_book_id, True),
            ("title", "Title keyword (fuzzy, optional)", validator.validate_book_name, True),
            ("author", "Author (exact, optional)", validator.validate_author, True),
            ("category", "Category (exact, optional)", validator.validate_category, True),
            ("publisher", "Publisher (exact, optional)", validator.validate_publisher, True),
        ])
        if values is None:
            return None
        if values["book_id"]:
            book = book_service.get_book_by_id(values["book_id"])
            print_books([book] if book else [])
        else:
            print_books(book_service.search_books(
                title=values["title"] or None, author=values["author"] or None,
                category=values["category"] or None, publisher=values["publisher"] or None))
        pause()
        return None

    def list_all(self):
        print_books(book_service.get_all_books())
        pause()
        return None

    def status(self):
        book_id = ask("Book ID", validator.validate_book_id)
        if book_id is None:
            return None
        status = borrow_service.get_book_status(book_id)
        if status is None:
            print("  ! Book not found.")
            pause()
            return None
        print_books([status["book"]])
        print("\n  Current loans:")
        print_table(status["loans"], LOAN_COLUMNS)
        print("\n  Reservation queue:")
        print_table(status["queue"], QUEUE_COLUMNS)
        pause()
        return None

    def import_books(self):
        path = ask("Path to a .json or .csv file")
        if path is None:
            return None
        report(import_export_service.import_books(path))
        pause()
        return None

    def export_books(self):
        path = import_export_service.export_books_json()
        print(f"  Books exported to: {path}" if path else "  ! Export failed (see logs).")
        pause()
        return None
