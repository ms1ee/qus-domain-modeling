"""Static help text for the command-line interface."""


def show_input_help():
    print("\nInput format instructions")
    print("-" * 40)
    print("  Student ID : 1-20 letters or digits, no spaces or symbols")
    print("  Name       : 1-20 characters (Chinese or English letters, spaces, . ' -)")
    print("  Password   : 6-32 characters, no spaces")
    print("  Contact    : optional, up to 30 characters (phone or e-mail)")
    print("  Book ID    : 1-30 characters (letters, digits, - _ .), must be unique")
    print("  Book title : 1-30 characters;  Author: 1-20 characters")
    print("  Category   : optional, up to 10 characters")
    print("  Publisher  : optional, up to 30 characters")
    print("  Date       : YYYY-MM-DD, must be a real calendar date")
    print("  Stock      : non-negative whole number")
    print("  Type 'cancel' at most prompts to abort the operation.")


def show_function_help():
    print("\nFunction descriptions")
    print("-" * 40)
    print("  Regular users : borrow, return, reserve, cancel reservation,")
    print("                  personal history, book search and book status.")
    print("  Administrators: user management, book management (add, modify,")
    print("                  delete with confirmation, search), circulation")
    print("                  management, system statistics and charts,")
    print("                  data import/export, backup/restore, system log.")
    print("  Borrowing rules: 5 books for regular users, 10 for administrators;")
    print("                   no duplicate borrowing; stock must be available.")
    print("  Loan period   : 30 days. Reservations form a first-come queue.")


def show_shortcut_help():
    print("\nShortcut keys")
    print("-" * 40)
    print("  Type the menu number or the letter in brackets, e.g. '1' or 'b'.")
    print("  0 or q : go back to the previous menu (or log out / exit at top level)")
    print("  h      : show help in any menu")
    print("  Main menu: l login, r register, s system info, h help, x exit")


def show_all_help():
    show_input_help()
    show_function_help()
    show_shortcut_help()
