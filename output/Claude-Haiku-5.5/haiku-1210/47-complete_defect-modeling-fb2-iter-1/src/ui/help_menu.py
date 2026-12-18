"""Help screens: input formats, function descriptions and shortcut keys."""
from ui.console import Menu, pause


def show_formats():
    print(
        """
----- Input format instructions -----
  Student ID : letters and digits only, 1-20 characters (no spaces or symbols)
  Name       : 1-20 characters; Chinese characters, English letters, spaces, '.' or '-'
  Password   : cannot be empty, up to 64 characters
  Contact    : optional; phone (digits, '+', '-', spaces) or e-mail address, max 30 characters
  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended), must be unique
  Title      : 1-30 characters; Author: 1-20 characters; Category: optional, max 10
  Publisher  : optional, max 30 characters
  Date       : YYYY-MM-DD (e.g. 2024-05-31)
  Quantity   : non-negative whole number
  Illegal    : quotes, < > ; ` \\ and control characters are rejected in text fields
  Cancel     : type /back at any input prompt to cancel the current action
"""
    )
    pause()


def show_functions():
    print(
        """
----- Function descriptions -----
  Regular user:
    Borrow        - borrow an available book (max 5 books at a time, 30-day loan period)
    Return        - return a borrowed book; the reservation queue is processed automatically
    Reserve       - join the queue for a book that is out of stock
    Cancel        - cancel your reservation
    Search        - fuzzy title search or exact author/category/book ID/publisher search
    History       - view current loans, reservations and past records
    Book status   - view a book's details, borrowers and reservation queue
  Administrator (in addition to the above):
    User mgmt     - list, view, add, update, change role and delete accounts
    Book mgmt     - add, update (modify), delete (with confirmation) and search books
    Circulation   - list active or overdue loans; borrow or return on behalf of a student
    Statistics    - totals, low-stock books (< 3 copies), circulation ranking, PNG charts
    Data          - export users (CSV) and books (JSON); import JSON/CSV; backup and restore
"""
    )
    pause()


def show_shortcuts():
    print(
        """
----- Shortcut keys -----
  Each menu item can be chosen by its number or by its shortcut letter (case-insensitive).
  Main menu     : l login, r register, i system info, h help, q exit
  Help menu     : f formats, d functions, k shortcuts, b back
  User menu     : w borrow, r return, v reserve, c cancel reservation, s search,
                  h history, t book status, o logout
  Admin menu    : u users, k books, c circulation, s statistics, d data, m regular functions, o logout
  Book menu     : a add, e update, x delete, s search, l list all, t status, b back
  User menu     : l list, v view, a add, e update, r change role, x delete, b back
  Circulation   : l active loans, o overdue, w borrow for student, r return for student, b back
  Statistics    : s summary, c charts, b back
  Data          : u export users, k export books, i import books, m import users,
                  p backup, z restore, b back
  Input prompts : type /back to cancel; press Enter on update prompts to keep current values
"""
    )
    pause()


def show_help():
    menu = Menu("Help")
    menu.add("1", "f", "Input format instructions", show_formats)
    menu.add("2", "d", "Function descriptions", show_functions)
    menu.add("3", "k", "Shortcut keys", show_shortcuts)
    menu.add_back()
    menu.run()
    return None
