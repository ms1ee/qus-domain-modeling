"""Administrator menus: user management, book management and circulation management."""
from cli.admin_system_menu import build_data_menu, build_stats_menu
from cli.console import Menu, ask, ask_password, ask_validated, confirm, print_table
from cli.user_menu import (
    ask_book_id,
    book_status_action,
    borrow_action,
    build_user_menu,
    return_action,
    reserve_action,
    search_action,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_COLUMNS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]


# ---------- User management ----------

def list_users_action():
    print_table(user_service.get_all_users(), USER_COLUMNS)
    return None


def add_user_action():
    print("\n-- Create user account --")
    sid = ask_validated("Student ID: ", validator.validate_student_id)
    name = ask_validated("Name: ", validator.validate_name)
    from cli.console import ask_new_password
    password = ask_new_password()
    tel = ask_validated("Contact (optional): ", validator.validate_tel, allow_empty=True)
    make_admin = ask("Make this user an administrator? (y/N): ", allow_empty=True).lower() in ("y", "yes")
    ok, message = user_service.register_user(sid, name, password, tel or None)
    if ok and make_admin:
        _ok, role_message = user_service.set_user_role(sid, True)
        message += f" {role_message}"
    print(f"  {message}")
    return None


def update_user_action():
    sid = ask_validated("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return None
    print(f"  Current: name={user['Name']}, contact={user['tel'] or '-'}")
    name = ask_validated("New name (blank to keep): ", validator.validate_name, allow_empty=True)
    tel = ask_validated("New contact (blank to keep): ", validator.validate_tel, allow_empty=True)
    password = ask_password("New password (blank to keep): ")
    if password:
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {message}")
            return None
    ok, message = user_service.update_user(sid, name=name or None, password=password or None, tel=tel or None)
    print(f"  {message}")
    return None


def change_role_action():
    sid = ask_validated("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return None
    current = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
    print(f"  Current role: {current}")
    choice = ask_validated("New role (1 = administrator, 0 = regular user): ",
                           lambda t: (t in ("0", "1"), "Enter 0 or 1."))
    if not confirm(f"Change the role of {sid} to {'administrator' if choice == '1' else 'regular user'}?"):
        print("  Role change cancelled.")
        return None
    _ok, message = user_service.set_user_role(sid, choice == "1")
    print(f"  {message}")
    return None


def delete_user_action():
    sid = ask_validated("Student ID to delete: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return None
    if auth_service.current_user and auth_service.current_user["StudentId"] == sid:
        print("  You cannot delete the account you are logged into.")
        return None
    if not confirm(f"Delete user {sid} ({user['Name']})? Their history will be removed."):
        print("  Deletion cancelled.")
        return None
    _ok, message = user_service.delete_user(sid)
    print(f"  {message}")
    return None


def build_user_management_menu():
    return Menu(
        "User Management",
        [
            ("l", "List all users", list_users_action),
            ("a", "Add user", add_user_action),
            ("u", "Update user information", update_user_action),
            ("p", "Change user role", change_role_action),
            ("d", "Delete user", delete_user_action),
        ],
        exit_label="Back",
    )


# ---------- Book management ----------

def list_books_action():
    print_table(book_service.get_all_books(), BOOK_COLUMNS)
    return None


def add_book_action():
    print("\n-- Add book --")
    bid = ask_validated("Book ID (ISBN recommended): ", validator.validate_book_id)
    if book_service.get_book_by_id(bid) is not None:
        print(f"  Book ID {bid} already exists. Use the update function instead.")
        return None
    title = ask_validated("Title: ", validator.validate_book_title)
    author = ask_validated("Author: ", validator.validate_author)
    category = ask_validated("Category (optional): ", validator.validate_category, allow_empty=True)
    publisher = ask_validated("Publisher (optional): ", validator.validate_publisher, allow_empty=True)
    publish_time = ask_validated("Publication date YYYY-MM-DD (optional): ",
                                 validator.validate_optional_date, allow_empty=True)
    stock = ask_validated("Stock quantity: ", validator.validate_stock)
    _ok, message = book_service.add_book(title, bid, author, category or None, publisher or None,
                                         publish_time or None, int(stock))
    print(f"  {message}")
    return None


def update_book_action():
    bid = ask_book_id()
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        return None
    print(f"  Current: '{book['BookName']}' by {book['Auth']}, stock {book['NumStorage']}, "
          f"available {book['NumCanBorrow']}")
    print("  Leave a field blank to keep its current value.")
    title = ask_validated("New title: ", validator.validate_book_title, allow_empty=True)
    author = ask_validated("New author: ", validator.validate_author, allow_empty=True)
    category = ask_validated("New category: ", validator.validate_category, allow_empty=True)
    publisher = ask_validated("New publisher: ", validator.validate_publisher, allow_empty=True)
    publish_time = ask_validated("New publication date (YYYY-MM-DD): ",
                                 validator.validate_optional_date, allow_empty=True)
    stock = ask_validated("New stock quantity: ", validator.validate_stock, allow_empty=True)
    if not any([title, author, category, publisher, publish_time, stock]):
        print("  No changes were entered.")
        return None
    _ok, message = book_service.update_book(
        bid,
        book_name=title or None,
        auth=author or None,
        category=category or None,
        publisher=publisher or None,
        publish_time=publish_time or None,
        num_storage=stock or None,
    )
    print(f"  {message}")
    return None


def delete_book_action():
    bid = ask_book_id()
    book = book_service.get_book_by_id(bid)
    if book is None:
        print("  Book not found.")
        return None
    if not confirm(f"Delete '{book['BookName']}' (ID: {bid})? This cannot be undone."):
        print("  Deletion cancelled.")
        return None
    _ok, message = book_service.delete_book(bid)
    print(f"  {message}")
    return None


def build_book_management_menu():
    return Menu(
        "Book Management",
        [
            ("l", "List all books", list_books_action),
            ("a", "Add book", add_book_action),
            ("u", "Update book", update_book_action),
            ("d", "Delete book", delete_book_action),
            ("s", "Search books", search_action),
            ("t", "Book status details", book_status_action),
        ],
        exit_label="Back",
    )


# ---------- Circulation management ----------

LOAN_COLUMNS = ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"]


def active_loans_action():
    print_table(borrow_service.get_active_loans(), LOAN_COLUMNS)
    return None


def overdue_loans_action():
    print_table(borrow_service.get_overdue_loans(), LOAN_COLUMNS)
    return None


def reservation_queue_action():
    print_table(borrow_service.get_reservation_queue(),
                ["BookId", "BookingState", "StudentId", "Name", "BookName"])
    return None


def build_circulation_menu():
    return Menu(
        "Circulation Management",
        [
            ("l", "View active loans", active_loans_action),
            ("o", "View overdue loans", overdue_loans_action),
            ("w", "View reservation queues", reservation_queue_action),
            ("b", "Borrow on behalf of a user", borrow_action),
            ("r", "Return on behalf of a user", return_action),
            ("v", "Reserve on behalf of a user", reserve_action),
        ],
        exit_label="Back",
    )


def build_admin_menu():
    """Top-level administrator menu."""
    return Menu(
        "Administrator Menu",
        [
            ("u", "User management", build_user_management_menu().run),
            ("b", "Book management", build_book_management_menu().run),
            ("c", "Circulation management", build_circulation_menu().run),
            ("s", "System statistics and charts", build_stats_menu().run),
            ("d", "Data import/export and backup", build_data_menu().run),
            ("f", "Regular user functions", build_user_menu("Regular User Functions", "Back").run),
        ],
        exit_label="Logout",
    )
