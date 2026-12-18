"""Help screens: input formats, function descriptions and shortcut keys."""


def show_input_format_help():
    print()
    print("=== INPUT FORMAT INSTRUCTIONS ===")
    print("  Student ID : 1-20 characters, letters and digits only (e.g. S2024001).")
    print("  Name       : 1-20 characters; letters (Chinese or English), spaces, ' . - allowed.")
    print("  Password   : 6-32 characters (passwords are stored as MD5 hashes).")
    print("  Contact    : optional, 1-30 characters, phone number or e-mail address.")
    print("  Book ID    : 1-30 characters, letters digits and hyphens (ISBN recommended).")
    print("  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.")
    print("  Date       : YYYY-MM-DD, must be a real calendar date (e.g. 2024-02-29).")
    print("  Stock      : non-negative whole number (e.g. 0, 5, 12).")
    print("  Import file: .json (list of records or {\"books\": [...]} / {\"users\": [...]})")
    print("               or .csv with a header row. Books: book_name, book_id, auth,")
    print("               category, publisher, publish_time, num_storage.")
    print("               Users: student_id, name, password, tel.")
    print()


def show_function_help():
    print()
    print("=== FUNCTION DESCRIPTIONS ===")
    print("  Regular users : borrow books (max 5 at once), return books, reserve books")
    print("                  that are out of stock (queue number), query search,")
    print("                  book status and personal circulation history.")
    print("  Administrators: user management (list, register, update, delete, privileges),")
    print("                  book management (add, update, delete with confirmation, search),")
    print("                  circulation management (active loans, overdue items, returns,")
    print("                  reservation queues), system statistics and charts (PNG in")
    print("                  data/charts), data import/export, backup/restore and system log.")
    print("  Loan period   : 30 days. Borrow limits: regular users 5, administrators 10.")
    print("  Low stock     : books with fewer than 3 copies appear in system statistics.")
    print("  Administrator accounts are created by the system administrator; see")
    print("  config/settings.py for the bootstrap account used on first start.")
    print()


def show_shortcut_help():
    print()
    print("=== SHORTCUT KEYS ===")
    print("  Numbers or the letter shown in brackets select a menu item.")
    print("  0 or q        : go back to the previous menu (or log out / exit)")
    print("  ?             : show this shortcut help")
    print("  /cancel       : abort the current input (at any input prompt)")
    print("  Enter         : skip an optional field, or continue after a message")
    print("  Ctrl+C        : leave the program safely")
    print()
