"""Console helpers: input prompts, multi-level menus, confirmations and table output."""

import getpass

from utils.logger import log_error

LINE_WIDTH = 72
MAX_CELL_WIDTH = 40
CANCEL_WORD = "!cancel"


class ExitApplication(Exception):
    """Raised when the user chooses to exit the whole program."""


class OperationCancelled(Exception):
    """Raised when the user cancels the current operation."""


def input_raw(prompt: str = "") -> str:
    try:
        return input(prompt)
    except EOFError as exc:
        raise ExitApplication() from exc


def print_title(title: str) -> None:
    print()
    print("=" * LINE_WIDTH)
    print(f" {title}")
    print("=" * LINE_WIDTH)


def print_result(ok: bool, message: str) -> None:
    tag = "SUCCESS" if ok else "FAILED"
    print(f"  [{tag}] {message}")


def pause() -> None:
    input_raw("  Press Enter to continue...")


def prompt_text(label: str, required: bool = True, validator_fn=None, max_length: int = 255) -> str:
    """Prompt for text with real-time validation. Raises OperationCancelled on '!cancel'."""
    while True:
        text = input_raw(f"{label}: ").strip()
        if text.lower() == CANCEL_WORD:
            raise OperationCancelled()
        if not text:
            if required:
                print("  This field cannot be empty. (Type !cancel to abort.)")
                continue
            return ""
        if len(text) > max_length:
            print(f"  Input is too long (maximum {max_length} characters).")
            continue
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            print("  Input contains illegal control characters.")
            continue
        if validator_fn is not None:
            ok, msg = validator_fn(text)
            if not ok:
                print(f"  Invalid input: {msg}")
                continue
        return text


def prompt_password(label: str = "Password", required: bool = True, max_length: int = 64) -> str:
    while True:
        try:
            raw = getpass.getpass(f"{label}: ")
        except EOFError as exc:
            raise ExitApplication() from exc
        if raw.strip().lower() == CANCEL_WORD:
            raise OperationCancelled()
        if not raw:
            if required:
                print("  Password cannot be empty.")
                continue
            return ""
        if len(raw) > max_length:
            print(f"  Password is too long (maximum {max_length} characters).")
            continue
        return raw


def confirm_action(message: str) -> bool:
    print(f"  {message}")
    answer = input_raw("  Type 'yes' to confirm, anything else to cancel: ").strip().lower()
    return answer == "yes"


def _cell(value) -> str:
    text = "-" if value is None or value == "" else str(value)
    text = text.replace("\n", " ")
    if len(text) > MAX_CELL_WIDTH:
        text = text[: MAX_CELL_WIDTH - 3] + "..."
    return text


def print_table(headers: list[str], rows: list[list]) -> None:
    if not rows:
        print("  (no records)")
        return
    body = [[_cell(value) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in body:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    fmt = "  " + "  ".join(f"{{:<{width}}}" for width in widths)
    print(fmt.format(*headers))
    print("  " + "  ".join("-" * width for width in widths))
    for row in body:
        print(fmt.format(*row))


def print_books(books) -> None:
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"]
    rows = [
        [b.book_id, b.book_name, b.author, b.category, b.publisher, b.publish_time,
         b.num_storage, b.num_can_borrow, b.num_booked]
        for b in books
    ]
    print_table(headers, rows)
    print(f"  Total: {len(books)} book(s)")


def print_loans(rows: list[dict]) -> None:
    headers = ["Book ID", "Title", "Student ID", "Name", "Borrowed", "Due date", "Status"]
    data = [
        [r.get("book_id"), r.get("book_name"), r.get("student_id"), r.get("user_name"),
         r.get("borrow_time"), r.get("due_date"), "OVERDUE" if r.get("overdue") else "On loan"]
        for r in rows
    ]
    print_table(headers, data)
    print(f"  Total: {len(rows)} record(s)")


def print_reservations(rows: list[dict]) -> None:
    headers = ["Queue", "Book ID", "Title", "Student ID", "Name", "Reserved on"]
    data = [
        [r.get("queue_no"), r.get("book_id"), r.get("book_name"), r.get("student_id"),
         r.get("user_name"), r.get("borrow_time")]
        for r in rows
    ]
    print_table(headers, data)
    print(f"  Total: {len(rows)} reservation(s)")


def print_history(rows: list[dict]) -> None:
    headers = ["Book ID", "Title", "Borrowed", "Returned"]
    data = [[r.get("book_id"), r.get("book_name"), r.get("borrow_time"), r.get("return_time")] for r in rows]
    print_table(headers, data)
    print(f"  Total: {len(rows)} record(s)")


def print_book_detail(detail: dict) -> None:
    book = detail.get("book")
    if book is None:
        print_result(False, "Book not found.")
        return
    status = "Available" if book.num_can_borrow > 0 else "Out of stock"
    print(f"  Book ID     : {book.book_id}")
    print(f"  Title       : {book.book_name}")
    print(f"  Author      : {book.author}")
    print(f"  Category    : {book.category or '-'}")
    print(f"  Publisher   : {book.publisher or '-'}")
    print(f"  Published   : {book.publish_time or '-'}")
    print(f"  Stock       : {book.num_storage}")
    print(f"  Available   : {book.num_can_borrow}")
    print(f"  Reserved    : {book.num_booked}")
    print(f"  Status      : {status}")
    print("  Current borrowers:")
    print_loans(detail.get("borrowers", []))
    print("  Reservation queue:")
    print_reservations(detail.get("queue", []))


class MenuItem:
    def __init__(self, shortcut: str, label: str, action, exits: bool = False) -> None:
        self.shortcut = shortcut
        self.label = label
        self.action = action
        self.exits = exits
        self.number = ""


class Menu:
    """A command menu. Options are selected by number or shortcut letter."""

    BACK_WORDS = ("0", "q", "back")
    HELP_WORDS = ("h", "help", "?")

    def __init__(self, title: str, items: list[MenuItem], allow_back: bool = True,
                 back_label: str = "Back to previous menu") -> None:
        self.title = title
        self.items = items
        self.allow_back = allow_back
        self.back_label = back_label
        for index, item in enumerate(items, start=1):
            item.number = str(index)

    def show(self) -> None:
        print()
        print("-" * LINE_WIDTH)
        print(f" {self.title}")
        print("-" * LINE_WIDTH)
        for item in self.items:
            print(f"  [{item.number}] {item.label:<42} (shortcut: {item.shortcut})")
        if self.allow_back:
            print(f"  [0] {self.back_label:<42} (shortcut: q)")
        print("  [h] Help information                          (shortcut: h or ?)")

    def _find(self, choice: str) -> MenuItem | None:
        for item in self.items:
            if choice == item.number or (item.shortcut and choice == item.shortcut.lower()):
                return item
        return None

    def run(self) -> None:
        while True:
            self.show()
            choice = input_raw("Select an option: ").strip().lower()
            if choice in self.HELP_WORDS:
                from cli.help_menu import show_help_menu

                show_help_menu()
                continue
            if self.allow_back and choice in self.BACK_WORDS:
                return
            item = self._find(choice)
            if item is None:
                print("  Invalid option. Please try again.")
                continue
            try:
                item.action()
            except OperationCancelled:
                print("  Operation cancelled.")
            except ExitApplication:
                raise
            except Exception as exc:  # noqa: BLE001 - keep the program running
                log_error("menu", f"{item.label}: {exc!r}")
                print("  An unexpected error occurred. The operation was aborted; details were logged.")
            if item.exits:
                return
