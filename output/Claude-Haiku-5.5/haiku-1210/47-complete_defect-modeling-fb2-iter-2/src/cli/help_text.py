"""Static help content shown by the help menu."""


def print_input_formats():
    print("""
INPUT FORMAT INSTRUCTIONS
-------------------------
Student ID : letters and digits only, 1-20 characters (no spaces or symbols)
Name       : 1-20 characters; letters, digits, spaces, dots, hyphens
Password   : cannot be empty; typed without echo
Contact    : optional; phone number (digits, + - ( ) and spaces) or e-mail
Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended)
Book title : 1-30 characters
Author     : 1-20 characters
Category   : optional, up to 10 characters
Publisher  : optional, up to 30 characters
Dates      : YYYY-MM-DD (for example 2024-03-15)
Stock      : whole number, 0 or greater
File paths : .json or .csv files for import
Special    : typing /cancel at any prompt aborts the current operation
Optional   : leave the field blank to skip it; when updating, '-' clears a field
""")


def print_function_descriptions():
    print("""
FUNCTION DESCRIPTIONS
---------------------
Login / Register : sign in with student ID and password; create a new account
Borrow           : borrow a book if copies are in stock (max 5 books, 30-day loan)
Return           : return a borrowed book; the next reserved user is notified
Reserve          : join the queue for a book that is out of stock
Query            : search books (title, author, category, ID, publisher),
                   check book status, view your loans, reservations and history
Admin - Users    : list, add, view, update, delete users and change permissions
Admin - Books    : list, add, update, delete and search books
Admin - Circulation : view active loans, overdue books and reservation queues;
                   return a book on behalf of a user
Admin - Statistics  : totals, low-stock books (fewer than 3 copies),
                   circulation ranking and PNG charts (data/charts)
Admin - Data     : export users (CSV) and books (JSON); import users/books
                   (JSON or CSV); backup and restore; view the system log
""")


def print_shortcut_keys():
    print("""
SHORTCUT KEYS
-------------
Each menu item can be selected by its number or by the shortcut letter shown
in brackets, e.g. 'b' for Borrow in the regular user menu.
  0  : go back to the previous menu (or exit from the main menu)
  h  : open the help menu from any menu
  /cancel : cancel the current input or operation
""")
