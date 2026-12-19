"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import pause, print_header, read_line

INPUT_HELP = """
Input format instructions
-------------------------
Student ID : 4-10 letters or digits, no spaces or special characters.
Password   : 6-20 characters, no spaces (stored as an MD5 hash).
Name       : 1-20 characters; letters (Chinese or English), spaces, . ' -
Contact    : optional; phone number (e.g. +86 13800000000) or email; max 30 characters.
Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended); unique.
Book title : 1-30 characters. Author: 1-20 characters.
Category   : optional, max 10 characters. Publisher: optional, max 30 characters.
Publication date : YYYY-MM-DD (e.g. 2023-09-01); must be a real calendar date.
Stock quantity   : a non-negative whole number.
Any prompt accepts /cancel to abort the current operation.
"""

FUNCTION_HELP = """
Function descriptions
---------------------
Regular users:
  Borrow      - borrow an in-stock book (max 5 books at a time, 30-day loan period).
  Return      - return a borrowed book; the reservation queue is notified automatically.
  Reserve     - join the queue for an out-of-stock book.
  Cancel      - cancel one of your reservations.
  Query       - search books by title/author/category/ID/publisher, view book status
                and your own circulation history.
Administrators (also have all regular-user functions, up to 10 books at a time):
  User management    - list, register, update, change role, delete users.
  Book management    - add, update, delete (with confirmation), search, status, list.
  Circulation        - view active loans and reservations; act on behalf of a student.
  System statistics  - totals, low-stock books (<3 copies), circulation ranking, charts.
  Data & system      - export users (CSV) and books (JSON), import JSON/CSV, backup,
                       restore, view system log, table structure.
Default administrator: student ID 'admin', password 'admin123' (change it by updating the account).
"""

SHORTCUT_HELP = """
Shortcut keys
-------------
Type the menu number or the shortcut letter shown in brackets, e.g. '1' or 'l' for login.
  0 - go back to the previous menu
  h - show help from any menu
  /cancel - abort the current input form (at any prompt)
Main menu: l login | g register | i system info | h help | e exit
User menu: b borrow | r return | v reserve | x cancel reservation | q query
Admin menu: u users | k books | c circulation | s statistics | d data | p my account
"""

TOPICS = {
    "1": INPUT_HELP,
    "2": FUNCTION_HELP,
    "3": SHORTCUT_HELP,
}


def show_help():
    print_header("HELP")
    print("  1. Input format instructions")
    print("  2. Function descriptions")
    print("  3. Shortcut keys")
    choice = read_line("Select a help topic (Enter to return): ").strip()
    text = TOPICS.get(choice)
    if text is not None:
        print(text)
        pause()
    return None
