"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import ask, print_header


def show_input_formats() -> None:
    print_header("Input Format Instructions")
    print("  Student ID : 1-20 letters or digits (no special characters)")
    print("  Name       : 1-20 characters; Chinese characters, English letters and spaces")
    print("  Password   : 6-40 characters (stored as an MD5 hash)")
    print("  Contact    : optional; phone (digits, +, -, spaces) or email, max 30 characters")
    print("  Book ID    : 1-30 characters; letters, digits, '-', '_' and '.' (ISBN recommended)")
    print("  Book title : 1-30 characters")
    print("  Author     : 1-20 characters")
    print("  Category   : optional, max 10 characters")
    print("  Publisher  : optional, max 30 characters")
    print("  Date       : YYYY-MM-DD (e.g. 2024-03-15); real calendar dates only")
    print("  Quantity   : non-negative whole number")
    print("  Cancel     : type /back at any prompt to cancel the current operation")


def show_function_descriptions() -> None:
    print_header("Function Descriptions")
    print("  Register     : create a regular user account (student ID, name, password, contact)")
    print("  Login        : log in as a regular user or an administrator")
    print("  Borrow       : borrow a book (max 5 books for users, 10 for administrators;")
    print("                 max 2 copies of the same book; requires available stock)")
    print("  Return       : return a borrowed book; the reservation queue is advanced")
    print("  Reserve      : join the reservation queue for a book with no available copies")
    print("  History      : view borrowed, reserved and returned records")
    print("  Search       : multi-condition book search (title, author, category, ID, publisher)")
    print("  Book status  : detailed book information and circulation status")
    print("  User mgmt    : administrators create, view, update, change roles and delete users")
    print("  Book mgmt    : administrators add, update, delete and list books")
    print("  Circulation  : view active loans and reservation queues; process returns")
    print("  Statistics   : totals, low-stock books, circulation frequency and PNG charts")
    print("  Data         : import/export users and books (JSON/CSV), backup and restore")


def show_shortcut_keys() -> None:
    print_header("Shortcut Keys")
    print("  Number     : select the numbered option")
    print("  Letter     : select the option shown in square brackets, e.g. [l] for Login")
    print("  0 or b     : go back to the previous menu")
    print("  h          : show this help")
    print("  q          : quit the program")
    print("  Enter      : accept the default value or skip an optional field")
    print("  /back      : cancel the current input prompt")


def show_help() -> None:
    """Interactive help with three topics."""
    print_header("Help Information")
    print("  1. Input format instructions")
    print("  2. Function descriptions")
    print("  3. Shortcut keys")
    print("  0. Back")
    choice = ask("Select a topic: ")
    if choice == "1":
        show_input_formats()
    elif choice == "2":
        show_function_descriptions()
    elif choice == "3":
        show_shortcut_keys()
    elif choice not in ("0", "b", ""):
        print("Unknown topic.")
