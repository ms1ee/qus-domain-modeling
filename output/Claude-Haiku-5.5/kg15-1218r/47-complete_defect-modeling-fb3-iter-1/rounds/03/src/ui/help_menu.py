"""Help screens: input formats, function descriptions and shortcut keys."""

from ui.console import print_header, read_input

HELP_TEXTS = {
    "1": """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 letters or digits only (no special characters), e.g. 2024001
  Name       : 1-20 characters; English or Chinese letters, spaces, . ' -
  Password   : not empty, up to 64 characters (stored as an MD5 hash)
  Contact    : optional for updates; phone digits (+ - spaces) or an e-mail address
  Book ID    : 1-30 characters, ISBN recommended; letters, digits and hyphens
  Title      : 1-30 characters; Author: 1-20 characters; Category: 1-10; Publisher: 1-30
  Dates      : YYYY-MM-DD, e.g. 2023-09-01
  Quantities : whole numbers, 0 or greater
  Any prompt : type /cancel to abort the current operation
""",
    "2": """
FUNCTION DESCRIPTIONS
  Login / Register : sign in with student ID and password, or create a regular account.
  Borrow           : borrow a book if copies are available (limit 5 books, 30-day loan period).
  Return           : return a borrowed book; stock is restored and the reservation queue is notified.
  Reserve          : join the first-come queue for a book that is currently out of stock.
  Cancel reserve   : withdraw one of your pending reservations.
  Query books      : search by title (fuzzy), author, category, book ID and publisher.
  Book status      : view details, borrowers and reservations of one book.
  My history       : see your current loans, reservations and past records.
  User management  : (administrator) list, add, update, change permission, delete users.
  Book management  : (administrator) add, modify, delete and search books.
  Circulation      : (administrator) view loans and overdue items, borrow/return for users.
  Statistics       : (administrator) totals, low-stock books, circulation ranking, PNG charts.
  Data & backup    : (administrator) export/import users and books, backup and restore.
""",
    "3": """
SHORTCUT KEYS
  Numbers  : type the option number shown in the menu (e.g. 1) and press Enter
  Letters  : type the shortcut letter shown in brackets, e.g. l for Login
  0        : go back to the previous menu (or exit from the main menu)
  h        : open this help from any menu
  /cancel  : abort the current input or operation at any prompt
""",
}


def show_help():
    while True:
        print_header("HELP")
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut keys")
        print("  0. Back")
        choice = read_input("Select a help topic: ").lower()
        if choice == "0":
            return
        if not choice:
            continue
        text = HELP_TEXTS.get(choice)
        if text is None:
            print("Invalid option. Please try again.")
            continue
        print(text)
        read_input("Press Enter to return to the help topics...")
