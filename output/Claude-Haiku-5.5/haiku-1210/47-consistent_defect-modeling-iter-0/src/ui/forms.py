"""Reusable input forms and display helpers."""
from __future__ import annotations

import getpass
from typing import Any, Optional

from models.book import Book
from models.circulation import CirculationRecord
from ui.menu import ask, print_table
from utils.validators import validator


def ask_student_id() -> Optional[str]:
    return ask("Student ID (letters/digits, max 20)", validator.validate_student_id)


def ask_new_password() -> str:
    while True:
        password = getpass.getpass("Password (6-40 characters): ")
        ok, message = validator.validate_password(password)
        if not ok:
            print(f"Invalid input: {message}")
            continue
        repeated = getpass.getpass("Confirm password: ")
        if repeated != password:
            print("Passwords do not match. Please try again.")
            continue
        return password


def ask_registration() -> Optional[tuple[str, str, str, str]]:
    """Collect the four registration items: student ID, name, password and contact."""
    student_id = ask_student_id()
    if student_id is None:
        return None
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return None
    password = ask_new_password()
    tel = ask("Contact (phone or e-mail)", lambda value: validator.validate_tel(value, required=True))
    if tel is None:
        return None
    return student_id, name, password, tel


def ask_new_book() -> Optional[dict[str, Any]]:
    """Collect all seven book items for adding a book."""
    book_id = ask("Book ID (letters/digits/hyphen, max 30)", validator.validate_book_id)
    if book_id is None:
        return None
    title = ask("Title (1-30 characters)", validator.validate_book_name)
    if title is None:
        return None
    author = ask("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return None
    category = ask("Category (optional, max 10 characters)", validator.validate_category, allow_empty=True)
    if category is None:
        return None
    publisher = ask("Publisher (optional, max 30 characters)", validator.validate_publisher, allow_empty=True)
    if publisher is None:
        return None
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_optional_date,
                       allow_empty=True)
    if publish_time is None:
        return None
    stock = ask("Stock quantity (non-negative integer)", validator.validate_stock)
    if stock is None:
        return None
    return {
        "book_name": title,
        "book_id": book_id,
        "auth": author,
        "category": category or None,
        "publisher": publisher or None,
        "publish_time": publish_time or None,
        "num_storage": int(stock),
    }


def ask_search_criteria() -> Optional[dict[str, Optional[str]]]:
    print("Enter one or more conditions (combined with AND). Press Enter to skip a condition.")
    title = ask("Title keyword (fuzzy)", allow_empty=True)
    if title is None:
        return None
    author = ask("Author (exact match)", allow_empty=True)
    if author is None:
        return None
    category = ask("Category (exact match)", allow_empty=True)
    if category is None:
        return None
    book_id = ask("Book ID (exact match)", validator.validate_book_id, allow_empty=True)
    if book_id is None:
        return None
    publisher = ask("Publisher (exact match)", allow_empty=True)
    if publisher is None:
        return None
    return {
        "title": title or None,
        "author": author or None,
        "category": category or None,
        "book_id": book_id or None,
        "publisher": publisher or None,
    }


def show_books(books: list[Book]) -> None:
    rows = [[b.bookId, b.title, b.author, b.category, b.publisher, b.publishTime,
             b.numStorage, b.numCanBorrow, b.numBookinged] for b in books]
    print_table(["Book ID", "Title", "Author", "Category", "Publisher", "Published",
                 "Stock", "Available", "Reserved"], rows)


def show_records(records: list[CirculationRecord]) -> None:
    rows = []
    for record in records:
        due = record.due_date.isoformat() if record.due_date else "-"
        if record.borrowState:
            status = "OVERDUE" if record.is_overdue() else "Borrowed"
        elif record.bookingState > 0:
            status = f"Reserved (queue #{record.bookingState})"
        else:
            status = "Returned"
        rows.append([record.recordId, record.studentId, record.bookId, record.title or "-",
                     record.borrowTime, due, record.returnTime or "-", status])
    print_table(["Rec", "Student ID", "Book ID", "Title", "Borrowed", "Due", "Returned", "Status"], rows)


def show_book_status(status: dict[str, Any]) -> None:
    book: Book = status["book"]
    print(f"\nTitle      : {book.title}")
    print(f"Book ID    : {book.bookId}")
    print(f"Author     : {book.author}")
    print(f"Category   : {book.category or '-'}")
    print(f"Publisher  : {book.publisher or '-'}")
    print(f"Published  : {book.publishTime or '-'}")
    print(f"Stock      : {book.numStorage}   Available: {book.numCanBorrow}   Reserved: {book.numBookinged}")
    print(f"Past loans : {status['history_count']}")
    if status["borrowed"]:
        print("\nCurrent loans:")
        show_records(status["borrowed"])
    if status["reserved"]:
        print("\nReservation queue:")
        show_records(status["reserved"])
