"""Help information menu: input formats, function descriptions and shortcut keys."""
from cli.console import pause, print_header
from cli.menu import BACK, Menu, MenuItem


def _show_input_formats():
    print_header("Input Format Instructions")
    print("  Student ID : 3-20 characters, letters and digits only.")
    print("  Password   : 6-32 characters, no spaces (MD5 hashed when stored).")
    print("  Name       : 1-20 Chinese characters or English letters/spaces.")
    print("  Contact    : phone number (digits, +, -, spaces) or an email address, max 30.")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).")
    print("  Title      : 1-30 characters.  Author: 1-20 characters.")
    print("  Category   : 1-10 characters.  Publisher: 1-30 characters.")
    print("  Date       : YYYY-MM-DD (e.g. 2023-09-01), must be a real calendar date.")
    print("  Stock      : non-negative whole number.")
    print("  Illegal characters: < > ; ' \" \\ ` and control characters are rejected.")
    print("  Default administrator account: student ID 'admin' (change its password after login).")
    pause()
    return None


def _show_functions():
    print_header("Function Descriptions")
    print("  Registration : create a regular reader account.")
    print("  Login        : regular readers see the reader menu; administrators see the admin menu.")
    print("  Borrow       : borrow a book if you are under the limit (readers 5, admins 10),")
    print("                 it is not already on loan to you, and copies are available.")
    print("  Return       : return a borrowed book; stock increases and the record is closed.")
    print("  Reserve      : join the queue for a book with no free copies.")
    print("  Search       : fuzzy title search and exact author/category/ID/publisher filters.")
    print("  Book details : book information plus current loans and the reservation queue.")
    print("  History      : currently borrowed, reserved and returned records.")
    print("  Administration: manage users and books, circulation, statistics, charts,")
    print("                 import/export (JSON/CSV), backup and restore.")
    print("  Loan period  : 30 days. Overdue loans are flagged.")
    pause()
    return None


def _show_shortcuts():
    print_header("Shortcut Keys")
    print("  Any menu: enter the number OR the shortcut letter shown in brackets.")
    print("  ?  open help        q  quit the system (with confirmation)")
    print("  b  back to previous menu (in sub-menus)")
    print("  Main menu : l login, r register, i system info, h help, x exit")
    print("  Reader    : o borrow, e return, v reserve, s search, d details,")
    print("              h history, p password, l logout")
    print("  Admin     : u users, k books, c circulation, t statistics, e data, f reader functions, b logout")
    pause()
    return None


def show_help():
    """Display the help menu until the user returns."""
    menu = Menu(
        "Help Center",
        [
            MenuItem("1", "Input format instructions", _show_input_formats, "i"),
            MenuItem("2", "Function descriptions", _show_functions, "f"),
            MenuItem("3", "Shortcut key prompts", _show_shortcuts, "s"),
            MenuItem("0", "Back to previous menu", lambda: BACK, "b"),
        ],
    )
    menu.run()
