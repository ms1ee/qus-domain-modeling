"""Help screens. Kept free of other UI imports to avoid circular dependencies."""

INPUT_FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
-------------------------
Student ID : 1-20 characters, letters and digits only (e.g. S2024001).
Name       : 1-20 characters, Chinese or English letters, spaces, '.', '-', "'".
Password   : 6-40 characters.
Contact    : phone number (e.g. +86 13800000000) or e-mail address, up to 30 characters.
Book ID    : 1-30 characters: letters, digits, '-', '_', '.' (ISBN style recommended).
Title      : 1-30 characters.   Author: 1-20 characters.
Category   : 1-10 characters.   Publisher: 1-30 characters.
Pub. date  : YYYY-MM-DD (must be a real calendar date).
Stock      : non-negative whole number.
Import     : .json or .csv file path.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
---------------------
Regular users:
  Borrow      - borrow a copy of a book (max 5 books, max 2 copies of one title).
  Return      - return a borrowed book; stock is restored.
  Reserve     - join the queue for a book with no copies on the shelf.
  Cancel      - cancel one of your reservations.
  Search      - fuzzy title search, exact author/category/ID/publisher search,
                or a multi-condition search.
  History     - view current loans, reservations and past records.
  Book status - view a book's details and its circulation status.

Administrators (in addition to the above):
  User management   - register, list, update, delete users; grant/revoke admin rights.
  Book management   - add, update, delete (only books with no circulation records) and list books.
  Circulation       - list active loans and reservation queues; borrow/return on behalf of a user.
  Statistics        - overview totals, low-stock books, circulation frequency, PNG charts.
  Data              - export users (CSV) and books (JSON); import JSON/CSV files.
  Backup & recovery - create, list and restore database backups.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS AND NAVIGATION
----------------------------
In every menu:
  Type a menu number OR the shortcut letter shown in brackets (e.g. "b" for Borrow).
  0            - go back to the previous menu (or exit from the main menu).
  ?            - show this help.
  !            - cancel the current data entry and return to the menu.
Main menu: l = Login, r = Register, i = System information, h = Help.
Destructive actions (delete, restore) ask you to type 'yes' to confirm.
"""


def show_help_menu() -> None:
    """Interactive help screen with three topics."""
    while True:
        print("\n" + "=" * 64)
        print("HELP".center(64))
        print("=" * 64)
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut keys and navigation")
        print("  0. Back")
        choice = input("Select help topic: ").strip()
        if choice == "1":
            print(INPUT_FORMAT_HELP)
        elif choice == "2":
            print(FUNCTION_HELP)
        elif choice == "3":
            print(SHORTCUT_HELP)
        elif choice == "0":
            return
        else:
            print("[ERROR] Invalid option. Please try again.")
