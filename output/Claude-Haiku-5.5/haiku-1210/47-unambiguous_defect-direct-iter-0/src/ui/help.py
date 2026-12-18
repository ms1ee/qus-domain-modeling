"""Help text: input formats, function descriptions and shortcut keys."""
from ui.console import print_header, pause


def show_input_help():
    print_header("HELP: INPUT FORMATS")
    print("Student ID : 4-10 letters or digits (no spaces or symbols), e.g. stu2024 or 20240101")
    print("Password   : 6-32 characters, no spaces")
    print("Name       : 1-20 characters; letters, Chinese characters, spaces, dots, apostrophes, hyphens")
    print("Contact    : phone number (digits, + - ( ) and spaces) or email address, max 30 characters")
    print("Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended)")
    print("Title      : 1-30 characters | Author: 1-20 characters | Category: up to 10 characters")
    print("Publisher  : up to 30 characters")
    print("Dates      : YYYY-MM-DD, must be a real calendar date, e.g. 2023-09-01")
    print("Quantities : non-negative whole numbers, e.g. 0, 3, 12")
    print("Import file: .json (list of records or {\"books\": [...]} / {\"users\": [...]}) or .csv with a header row")
    pause()


def show_function_help():
    print_header("HELP: FUNCTION DESCRIPTIONS")
    print("Regular users can:")
    print("  - Borrow a book (limit: 5 books at once; loan period: 30 days)")
    print("  - Return a book (returns update stock and the circulation record)")
    print("  - Reserve an out-of-stock book (joins a first-come queue) and cancel a reservation")
    print("  - Query borrowing history, search books and view book status")
    print("Administrators additionally can:")
    print("  - Manage user accounts (create, view, update, delete, change role)")
    print("  - Manage books (add, modify, delete with confirmation, search, status)")
    print("  - Manage circulation for any student ID and list all active loans")
    print("  - View system statistics (low-stock list, circulation frequency) and generate PNG charts")
    print("  - Import/export users and books (JSON/CSV) and back up or restore the database")
    print("Borrowing rules: stock must be available; a book cannot be borrowed twice at once;")
    print("reserved copies are held for the queue; books with insufficient stock (< 3) are flagged.")
    pause()


def show_shortcut_help():
    print_header("HELP: SHORTCUT KEYS")
    print("Every menu accepts its option number OR its shortcut letter.")
    print("  b        Back to previous menu (logs out from the administrator menu)")
    print("  ?        Show shortcut keys")
    print(":back     Cancel the form you are filling in and return to the menu")
    print("Main menu: l = log in, r = register, i = system information, h = help, x = exit")
    print("User menu: o = borrow, i = return, r = reserve, c = cancel reservation,")
    print("           m = my records, s = search books, d = book status")
    print("Admin menu: u = user management, k = book management, c = circulation,")
    print("            s = statistics, d = data import/export, g = backup, a = my account")
    pause()
