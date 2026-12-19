"""Help text: input formats, function descriptions and shortcut keys."""


def show_input_format_help():
    print("""
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 characters, letters and digits only (no special characters).
  Name       : 1-20 characters; Chinese characters or English letters, spaces, '.', '-', "'".
  Password   : cannot be empty (up to 64 characters). Stored as an MD5 hash.
  Contact    : optional, up to 30 characters (phone number or e-mail address).
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Book title : 1-30 characters. Author: 1-20 characters. Category: optional, up to 10.
  Publisher  : optional, up to 30 characters.
  Date       : YYYY-MM-DD (for example 2024-03-15).
  Stock      : non-negative whole number.
  Type 'cancel' at any prompt to abandon the current operation.
""")


def show_function_help():
    print("""
FUNCTION DESCRIPTIONS
  Main menu        : log in, register a new account, view system information, help, exit.
  Regular user     : borrow a book (limit 5 at a time, 30-day loan period), return a book,
                     reserve a book that is out of stock (queue number is assigned),
                     cancel a reservation, search books (title, author, category, ID, publisher),
                     view book status, view your circulation history.
  Administrator    : user management (list, view, update, change role, delete, create),
                     book management (add, modify, delete with confirmation, search, list),
                     circulation management (active loans, reservation queue, borrow/return
                     on behalf of a user), system statistics (totals, low stock books with
                     stock below 3, circulation ranking, PNG charts in data/charts),
                     data management (export users to CSV, books to JSON, import JSON/CSV,
                     backup and restore database, view system log).
""")


def show_shortcut_help():
    print("""
SHORTCUT KEYS
  Numbers       : select the menu item shown with that number.
  Letters       : press the shortcut letter shown in [brackets] next to a menu item.
  0 or b        : go back to the previous menu (in the main menu this exits the system).
  h or ?        : show this shortcut key help at any menu.
  cancel        : type at any input prompt to abort the current operation.
""")
