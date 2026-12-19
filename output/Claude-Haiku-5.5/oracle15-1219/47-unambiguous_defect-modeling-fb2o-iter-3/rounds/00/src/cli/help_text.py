"""Help information: input formats, function descriptions and shortcut keys."""

from cli.console import ask


def _print_input_formats():
    print("""
INPUT FORMAT INSTRUCTIONS
  Student ID : 4-20 characters, letters and digits only (no special characters)
  Password   : 6-20 characters (avoid spaces)
  Name       : 1-20 characters; letters, digits, spaces, '.', '-' or apostrophe
  Contact    : optional; phone number (e.g. +1 555-0100) or email address
  Book ID    : 1-30 characters; letters, digits, '-', '_' or '.' (ISBN recommended)
  Title      : 1-30 characters
  Author     : 1-20 characters
  Category   : optional, up to 10 characters
  Publisher  : optional, up to 30 characters
  Date       : YYYY-MM-DD (valid calendar date), e.g. 2024-03-15
  Stock      : whole number, 0 or more
  Role       : 0 = regular user, 1 = administrator
  Import files: .json (list of records) or .csv (header row), e.g. BookName,BookId,Auth,...
""")


def _print_functions():
    print("""
FUNCTION DESCRIPTIONS
  Main menu  : log in, register, view system information, help, exit
  Borrow     : borrow an available book (limit: 5 for users, 10 for administrators)
  Return     : return a borrowed book; stock is restored and the reservation queue is notified
  Reserve    : join the queue for a book that is out of stock
  Cancel     : cancel your own reservation
  Query      : view your circulation records, search books, view book status
  Admin      : user management, book management, circulation management,
               system statistics and charts, data import/export, backup and recovery
""")


def _print_shortcuts():
    print("""
SHORTCUT KEYS
  Numbers or the letter shown as 'shortcut' select a menu item (e.g. 1 or B)
  0  : go back to the previous menu (or log out from the top user menu)
  ?  : show this help at any menu
  0  : cancel the current input prompt
  yes: confirm critical actions such as deleting books or users
""")


def show_help():
    """Interactive help with three topics."""
    while True:
        print()
        print("HELP - select a topic")
        print("  [1] Input format instructions")
        print("  [2] Function descriptions")
        print("  [3] Shortcut keys")
        print("  [0] Back")
        topic = ask("Help topic: ")
        if topic in ("", "0"):
            return
        if topic == "1":
            _print_input_formats()
        elif topic == "2":
            _print_functions()
        elif topic == "3":
            _print_shortcuts()
        else:
            print("Invalid topic.")
