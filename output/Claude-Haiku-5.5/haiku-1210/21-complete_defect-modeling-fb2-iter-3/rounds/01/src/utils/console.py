"""Console helpers: input validation, ANSI colour support and table formatting."""

import os


def enable_ansi_on_windows():
    """Enable ANSI escape processing on Windows terminals."""
    if os.name == "nt":
        os.system("")


def ask(prompt):
    """Prompt the user and return the stripped answer."""
    return input(prompt).strip()


def ask_int(prompt, minimum=1, maximum=None):
    """Ask repeatedly until the user enters an integer within the given bounds."""
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value < minimum:
            print(f"Please enter an integer greater than or equal to {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Please enter an integer less than or equal to {maximum}.")
            continue
        return value


def ask_yes_no(prompt):
    """Ask a yes/no question and return a boolean."""
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def format_table(headers, rows):
    """Return a plain-text table with aligned columns."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in str_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def format_row(cells):
        return " | ".join(cell.ljust(widths[index]) for index, cell in enumerate(cells))

    separator = "-+-".join("-" * width for width in widths)
    lines = [format_row([str(h) for h in headers]), separator]
    lines.extend(format_row(row) for row in str_rows)
    return "\n".join(lines)
