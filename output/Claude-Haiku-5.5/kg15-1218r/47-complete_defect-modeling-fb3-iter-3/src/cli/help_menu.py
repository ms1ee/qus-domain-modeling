"""Help information: input formats, function descriptions and shortcut keys."""
from cli.common import print_header, run_menu


def show_input_formats():
    print_header("Input Format Instructions")
    print("  Student ID : 1-20 letters or digits, no spaces or special characters.")
    print("  Name       : 1-20 characters (English or Chinese letters, digits, spaces, . ' -).")
    print("  Password   : non-empty, up to 64 characters.")
    print("  Contact    : optional; phone number (digits, + - ( ) spaces) or e-mail address.")
    print("  Book ID    : 1-30 characters; letters, digits, - _ . (ISBN recommended).")
    print("  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.")
    print("  Dates      : YYYY-MM-DD (for example 2024-05-31). Publication date is optional.")
    print("  Stock      : whole number, 0 or greater.")
    print("  Import file: .json (list of records) or .csv (header row with column names).")


def show_function_descriptions():
    print_header("Function Descriptions")
    print("  Main menu     : login, register, system information, help.")
    print("  Regular users : borrow (max 5 books, 30-day loan), return, reserve a book")
    print("                  when it is out of stock (queue number is shown), query books,")
    print("                  view your own circulation records and book status.")
    print("  Administrators: user management (CRUD, roles), book management (add, update,")
    print("                  delete with confirmation, search, import/export), circulation")
    print("                  management (loans, reservation queue, on-behalf return),")
    print("                  statistics (overview, low stock below 3 copies, circulation")
    print("                  frequency, PNG charts in data/charts), data management")
    print("                  (JSON/CSV export and import, backup and restore, system log).")
    print("  Backups       : automatic backups are written to data/backup periodically.")
    print("  Logs          : key operations and errors are recorded in logs/system.log.")
    print("  Default admin : the first run creates administrator ID 'admin'. The initial")
    print("                  password is defined in config/settings.py - change it after")
    print("                  the first login (User management > Update user information).")


def show_shortcut_help():
    print_header("Shortcut Keys")
    print("  Menu shortcuts : type the number or the letter shown in brackets, e.g. 1 or l.")
    print("  0              : go back (or exit at the main menu).")
    print("  h              : open help.")
    print("  q              : quit the program immediately.")
    print("  /b             : go back to the previous menu from any input prompt.")
    print("  /h             : show shortcut help from any input prompt.")
    print("  /x             : exit the program from any input prompt.")
    print("  Enter          : keep the current value (in update forms) or skip optional input.")


def show_help_menu():
    run_menu("Help Center", [
        ("1", "", "Input format instructions", show_input_formats),
        ("2", "", "Function descriptions", show_function_descriptions),
        ("3", "", "Shortcut keys", show_shortcut_help),
    ])
