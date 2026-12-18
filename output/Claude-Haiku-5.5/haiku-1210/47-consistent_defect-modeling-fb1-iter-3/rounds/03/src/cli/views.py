"""Reusable display and interactive screens shared by the menus."""
from cli.common import ask_new_password, ask_valid, print_table, read_input
from config.database_mode import db_mode_manager
from services.borrow_service import compute_due_date
from services.book_service import book_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def print_book_table(books):
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Pub. date", "Stock", "Available", "Reserved"]
    rows = [[b["BookId"], b["BookName"], b["Auth"], b["Category"] or "-", b["Publisher"] or "-",
             b["PublishTime"] or "-", b["NumStorage"], b["NumCanBorrow"], b["NumBookinged"]] for b in books]
    print_table(headers, rows)


def print_book_detail(book):
    print("\n-- Book details --")
    labels = [("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"), ("Category", "Category"),
              ("Publisher", "Publisher"), ("Publication date", "PublishTime"), ("Stock quantity", "NumStorage"),
              ("Available quantity", "NumCanBorrow"), ("Reservations", "NumBookinged")]
    for label, key in labels:
        value = book.get(key)
        print(f"  {label:<20}: {'-' if value in (None, '') else value}")


def print_user_table(users):
    headers = ["Student ID", "Name", "Role", "Contact", "Created"]
    rows = [[u["StudentId"], u["Name"], "Administrator" if u["IsAdmin"] == 1 else "Regular",
             u["tel"] or "-", u["CreateTime"]] for u in users]
    print_table(headers, rows)


def _ask_term(label):
    raw = read_input(f"  {label} (blank to skip): ")
    if len(raw) > 30:
        print("  Search term is too long (max 30 characters).")
        return False, None
    return True, raw


def search_books_interactive():
    print("\n-- Book search (combine any conditions; leave blank to skip) --")
    terms = {}
    for key, label in (("title", "Title keyword (fuzzy)"), ("author", "Author (exact)"),
                       ("category", "Category (exact)"), ("book_id", "Book ID (exact)"),
                       ("publisher", "Publisher (exact)")):
        ok, value = _ask_term(label)
        if not ok:
            return
        terms[key] = value or None
    if not any(terms.values()):
        print("Please enter at least one search condition.")
        return
    books = book_service.search_books(**terms)
    print(f"Found {len(books)} book(s).")
    print_book_table(books)


def show_book_status_interactive():
    bid = ask_valid("Book ID (or /cancel)", validator.validate_book_id)
    if bid is None:
        return
    status = book_service.get_book_status(bid)
    if status is None:
        print("Book not found.")
        return
    print_book_detail(status["book"])
    print("\n[Current loans]")
    loan_rows = []
    for loan in status["loans"]:
        due = compute_due_date(loan["BorrowTime"])
        loan_rows.append([loan["StudentId"], loan["UserName"] or "-", loan["BorrowTime"], due])
    print_table(["Student ID", "Name", "Borrowed", "Due"], loan_rows)
    print("\n[Reservation queue]")
    res_rows = [[r["BookingState"], r["StudentId"], r["UserName"] or "-", r["BorrowTime"]]
                for r in status["reservations"]]
    print_table(["Queue", "Student ID", "Name", "Reserved on"], res_rows)
    print(f"\nPast returned loans: {status['history_count']}")


def show_user_records(student_id):
    records = db_manager and __import__("services.borrow_service", fromlist=["borrow_service"]).borrow_service.get_user_records(student_id)
    print("\n[Currently borrowed]")
    print_table(["Book ID", "Title", "Borrowed", "Due", "Status"],
                [[r["BookId"], r["BookName"] or "-", r["BorrowTime"], r["DueDate"],
                  "OVERDUE" if r["Overdue"] else "On time"] for r in records["borrowed"]])
    print("\n[Reservations]")
    print_table(["Queue no.", "Book ID", "Title", "Reserved on"],
                [[r["BookingState"], r["BookId"], r["BookName"] or "-", r["BorrowTime"]]
                 for r in records["reservations"]])
    print("\n[History (returned)]")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r["BookId"], r["BookName"] or "-", r["BorrowTime"], r["ReturnTime"] or "-"]
                 for r in records["history"]])


def print_database_status():
    print("\n-- Database status --")
    connected = db_manager.test_connection()
    print(f"  Mode          : {db_mode_manager.mode or 'unknown'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if connected else 'FAILED'}")
    tables = db_manager.check_tables()
    for table, columns in db_manager.describe_tables().items():
        status = "accessible" if tables.get(table) else "MISSING"
        print(f"\n  Table '{table}' ({status}):")
        print_table(["Column", "Type", "Not null", "Default", "Primary key"],
                    [[c["name"], c["type"], "yes" if c["notnull"] else "no", c["dflt_value"] or "-",
                      "yes" if c["pk"] else "no"] for c in columns])


def print_system_information():
    print_database_status()
    print("\n-- System overview --")
    for label, value in stats_service.get_overview().items():
        print(f"  {label:<40}: {value}")


def collect_new_user():
    """Prompt for the four registration items. Returns (sid, name, password, tel) or None."""
    sid = ask_valid("Student ID (1-20 letters/digits, /cancel to abort)", validator.validate_student_id)
    if sid is None:
        return None
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return None
    password = ask_new_password()
    if password is None:
        return None
    tel = ask_valid("Contact phone/e-mail (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    return sid, name, password, (tel or None)
