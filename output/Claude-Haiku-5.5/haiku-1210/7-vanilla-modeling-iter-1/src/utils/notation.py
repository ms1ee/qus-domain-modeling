"""Coordinate notation helpers for Gomoku and Xiangqi."""
import re

GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XQ_ROWS = 10
XQ_COLS = 9
XQ_FILES = "abcdefghi"
_XQ_PATTERN = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")


def gomoku_parse(text):
    """Parse a coordinate such as 'A10' into a 0-based (row, col). Returns None if invalid.

    Columns are letters A-O (left to right). The label number 1 is the bottom row,
    so row index = 15 - label.
    """
    if not isinstance(text, str):
        return None
    token = text.strip().upper()
    if len(token) < 2 or len(token) > 3:
        return None
    column = token[0]
    number = token[1:]
    if column not in GOMOKU_COLUMNS or not number.isdigit():
        return None
    label = int(number)
    if not 1 <= label <= GOMOKU_SIZE:
        return None
    return GOMOKU_SIZE - label, GOMOKU_COLUMNS.index(column)


def gomoku_format(row, col):
    """Format a 0-based (row, col) as a coordinate string such as 'A10'."""
    return f"{GOMOKU_COLUMNS[col]}{GOMOKU_SIZE - row}"


def xiangqi_parse(text):
    """Parse a move such as 'b9c7' into (from_row, from_col, to_row, to_col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    match = _XQ_PATTERN.match(text.strip().lower())
    if not match:
        return None
    from_col = XQ_FILES.index(match.group(1))
    from_row = int(match.group(2))
    to_col = XQ_FILES.index(match.group(3))
    to_row = int(match.group(4))
    if from_row >= XQ_ROWS or to_row >= XQ_ROWS:
        return None
    return from_row, from_col, to_row, to_col


def xiangqi_format(from_row, from_col, to_row, to_col):
    """Format a move as text such as 'b9c7'."""
    return f"{XQ_FILES[from_col]}{from_row}{XQ_FILES[to_col]}{to_row}"
