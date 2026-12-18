"""Shared CLI helpers: result messages, prompts, book search, status and history views."""

from cli.input_utils import print_table, prompt_optional_text_placeholder
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Publish date"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]

LOAN_COLUMNS = [
    ("RecordId", "Rec"),
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("StudentId", "Student ID"),
    ("UserName", "Reader"),
    ("BorrowTime", "Borrowed"),
    ("Due", "Due"),
    ("ReturnTime", "Returned"),
    ("Status", "Status"),
]
