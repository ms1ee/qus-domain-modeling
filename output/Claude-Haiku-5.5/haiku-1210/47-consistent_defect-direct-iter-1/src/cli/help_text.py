"""Static help text used by the help menu and the 'h' shortcut."""

INPUT_FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-30 characters, letters and digits only.
  Password   : 6-40 characters (stored as an MD5 hash).
  Name       : 1-20 characters; Chinese or English letters, spaces, '.', '-', "'".
  Contact    : optional; phone number (e.g. 13800138000) or e-mail address; max 30.
  Book ID    : 1-30 characters; letters, digits, '-', '_' or '.'. Must be unique.
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, max 10 characters.  Publisher: optional, max 30 characters.
  Dates      : YYYY-MM-DD (real calendar dates only), e.g. 2024-02-29.
  Stock      : non-negative whole number.
  Files      : .json or .csv; paths may be typed with or without quotes.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Regular users (after login):
    Borrow      : borrow a book (max 5 books at a time, max 2 copies of one title).
    Return      : return a borrowed book; the reservation queue is notified.
    Reserve     : join the queue for a book that is currently out of stock.
    Search      : multi-condition search (title fuzzy, author/category/ID/publisher exact).
    Book status : detailed book information with loans and reservation queue.
    My history  : currently borrowed items, returned items and reservations.
  Administrators (in addition to the above):
    User management        : register, list, view, update, change role, delete users.
    Book management        : add, modify, delete (confirmed) and search books.
    Circulation management : active loans, overdue loans, reservation queue, circulation
                             on behalf of a user.
    System statistics      : totals, low-stock list, circulation frequency, PNG charts.
    Data management        : export users (CSV) and books (JSON), import users/books,
                             backup, list backups, restore backup, auto-backup.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS
  <number>  select a menu item (e.g. 1)
  <letter>  shortcut shown in [brackets] next to each item
  0 or b    back to the previous menu (0 exits the system from the main menu)
  h         show help
  q         quit the program
  'cancel'  type at most prompts to abandon the current action
"""


def show_help(topic="overview"):
    """Print the requested help topic (or all topics for 'overview')."""
    sections = {
        "input": INPUT_FORMAT_HELP,
        "functions": FUNCTION_HELP,
        "shortcuts": SHORTCUT_HELP,
    }
    if topic in sections:
        print(sections[topic])
    else:
        for text in sections.values():
            print(text)
