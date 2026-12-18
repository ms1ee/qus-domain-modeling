"""Help information: input formats, function descriptions, shortcut keys and business rules."""
from config.settings import (
    CANCEL_KEYWORD,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_ADMIN,
    MAX_BORROW_USER,
)
from ui.console import print_header, run_menu


def _page(title, lines):
    print_header(title)
    for line in lines:
        print(f"  {line}")
    input("\nPress Enter to return...")


def show_input_formats():
    _page("INPUT FORMAT INSTRUCTIONS", [
        "Student ID : 4-10 letters or digits, unique.",
        "Name       : 1-20 characters; Chinese or English letters, spaces, . - '",
        "Password   : 6-20 characters, no spaces (stored as an MD5 hash).",
        "Contact    : optional; phone number (digits, + - ( ) spaces) or email, max 30.",
        "Book ID    : 1-30 letters, digits or hyphens (ISBN recommended), unique.",
        "Title      : 1-30 characters.   Author: 1-20 characters.",
        "Category   : optional, max 10 characters.   Publisher: optional, max 30.",
        f"Dates      : YYYY-MM-DD, for example 2024-03-15 (must be a real date).",
        "Stock      : non-negative integer.",
        f"Cancel     : type '{CANCEL_KEYWORD}' at any prompt to cancel the current action.",
        "Import     : JSON (a list of records, or an object with 'books'/'users') or CSV",
        "             with a header row. Book keys: BookName, BookId, Auth, Category,",
        "             Publisher, PublishTime, NumStorage. User keys: StudentId, Name,",
        "             Password, tel, IsAdmin.",
    ])


def show_function_descriptions():
    _page("FUNCTION DESCRIPTIONS", [
        "Login / Registration : sign in, or create a regular user account.",
        "Borrow               : borrow an available copy of a book (30-day loan period).",
        "Return               : return a borrowed book; the reservation queue is notified.",
        "Reserve              : join the queue for a book that is out of stock.",
        "Query                : view your borrowed, reserved and returned records,",
        "                       search books, or view a book's status.",
        "User management      : (admin) list, add, update, change role, or delete users.",
        "Book management      : (admin) add, update, delete, search and list books.",
        "Circulation          : (admin) view active loans and reservations; return on behalf.",
        "Statistics           : (admin) summary, low-stock list, circulation frequency,",
        "                       charts (PNG in data/charts) and the system log.",
        "Data import/export   : (admin) JSON/CSV import and export of users and books.",
        "Backup and recovery  : (admin) manual backup, list backups, restore a backup.",
    ])


def show_shortcuts():
    _page("SHORTCUT KEYS", [
        "Every menu item can be chosen by its number or by its letter shortcut.",
        "0 or b : go back to the previous menu (or exit from the main menu).",
        "?      : open this help from any menu.",
        "Main menu : l login, n register, i system information, h help",
        "User menu : o borrow, i return, r reserve, q query",
        "Admin menu: u users, k books, c circulation, s statistics,",
        "            d data import/export, p backup, x regular user functions",
        f"Prompts  : type '{CANCEL_KEYWORD}' to cancel; Ctrl+C exits the program safely.",
    ])


def show_business_rules():
    _page("BUSINESS RULES", [
        f"Borrowing limit : regular users {MAX_BORROW_USER} books, administrators {MAX_BORROW_ADMIN} books.",
        "Duplicate borrow: you cannot borrow the same book twice at the same time.",
        f"Loan period     : {LOAN_PERIOD_DAYS} days; later returns are marked overdue.",
        "Stock           : borrowing decreases stock by 1, returning increases it by 1.",
        "Reservations    : only when no copy is free; queue size cannot exceed stock.",
        "Queue order    : first come, first served; the head of the queue is notified on return.",
        f"Low stock      : books with fewer than {LOW_STOCK_THRESHOLD} copies are listed in statistics.",
        "Deletion       : books and users with active loans or reservations cannot be deleted.",
        "Confirmation   : deleting books or users and restoring backups require confirmation.",
    ])


def show_help_topics():
    run_menu("HELP", [
        ("i", "Input format instructions", show_input_formats),
        ("f", "Function descriptions", show_function_descriptions),
        ("k", "Shortcut keys", show_shortcuts),
        ("r", "Business rules", show_business_rules),
    ], back_label="Back")
