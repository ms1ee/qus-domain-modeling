"""Help information: input formats, function descriptions and shortcut keys."""
from cli.common import print_header, print_info, run_menu


def _show_input_formats():
    print_header("Input Format Instructions")
    print_info("Student ID : 1-20 characters, letters and digits only.")
    print_info("Name       : 1-20 characters, letters (English or Chinese), spaces, '.', '-', apostrophe.")
    print_info("Password   : 6-40 characters.")
    print_info("Contact    : optional; phone number (digits, + - ( ) and spaces) or e-mail address.")
    print_info("Book ID    : 1-30 characters, letters, digits, '-', '_' or '.' (ISBN recommended).")
    print_info("Title      : 1-30 characters.   Author: 1-20 characters.")
    print_info("Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.")
    print_info("Dates      : YYYY-MM-DD (the date must exist).")
    print_info("Quantity   : non-negative whole number.")
    print_info("Import files: .json (a list of objects, or an object with a 'users'/'books' list)")
    print_info("              or .csv with a header row. Column names: StudentId, Name, Password, IsAdmin, tel")
    print_info("              (users) and BookId, BookName, Auth, Category, Publisher, PublishTime, NumStorage (books).")


def _show_functions():
    print_header("Function Descriptions")
    print_info("Login / Register : sign in with student ID and password, or create a regular account.")
    print_info("Borrow           : borrow one copy (max 2 copies of the same book; 5 books for users, 10 for admins).")
    print_info("Return           : return a borrowed copy; the reservation queue is notified in order.")
    print_info("Reserve          : join the queue for a book that has no available copies.")
    print_info("Query            : search books (title/author/category/ID/publisher), book status, your history.")
    print_info("User management  : administrators list, add, update, change privileges, reset passwords, delete users.")
    print_info("Book management  : administrators add, update, delete (confirmed) and search books.")
    print_info("Circulation      : administrators view loans and reservations, and act on behalf of users.")
    print_info("Statistics       : totals, low-stock books (< 5 copies), circulation ranking, PNG charts in data/images.")
    print_info("Data             : export/import users and books (JSON/CSV); backup and restore the database.")
    print_info("Logs             : logs/operation.log (business operations) and logs/system.log (system and errors).")


def _show_shortcuts():
    print_header("Shortcut Keys")
    print_info("Each menu lists options with a number and a shortcut letter in brackets; either may be typed.")
    print_info("0 or q : go back to the previous menu (or log out from the main user/admin menu).")
    print_info("h      : show this help at any menu.")
    print_info("Press Ctrl+C at any prompt to stop the program safely.")


def show_help():
    items = [
        ("i", "Input format instructions", _show_input_formats),
        ("f", "Function descriptions", _show_functions),
        ("k", "Shortcut key prompts", _show_shortcuts),
    ]
    run_menu("Help Information", items, back_label="Back to previous menu")
