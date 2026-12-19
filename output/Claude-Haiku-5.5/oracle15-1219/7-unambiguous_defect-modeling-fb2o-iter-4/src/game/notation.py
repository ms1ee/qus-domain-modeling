"""Move notation helpers shared by game engines and analytics."""

import re

GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
_GOMOKU_RE = re.compile(r"^([A-O])(\d{1,2})$")

XIANGQI_ROWS = 10
XIANGQI_COLS = 9
_XIANGQI_RE = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")


def gomoku_parse(text):
    """Parse a coordinate like 'A10' into a 0-based (row, col) tuple, or None."""
    if not isinstance(text, str):
        return None
    match = _GOMOKU_RE.match(text.strip().upper())
    if not match:
        return None
    col = GOMOKU_COLUMNS.index(match.group(1))
    number = int(match.group(2))
    if not 1 <= number <= GOMOKU_SIZE:
        return None
    return number - 1, col


def gomoku_format(row, col):
    return f"{GOMOKU_COLUMNS[col]}{row + 1}"


def xiangqi_parse_move(text):
    """Parse a move like 'b2e2' or 'b2-e2' into (from_row, from_col, to_row, to_col), or None."""
    if not isinstance(text, str):
        return None
    cleaned = "".join(ch for ch in text.strip().lower() if ch not in " \t-")
    match = _XIANGQI_RE.match(cleaned)
    if not match:
        return None
    from_col = ord(match.group(1)) - ord("a")
    from_row = int(match.group(2))
    to_col = ord(match.group(3)) - ord("a")
    to_row = int(match.group(4))
    return from_row, from_col, to_row, to_col


def xiangqi_format_move(from_row, from_col, to_row, to_col):
    return f"{chr(ord('a') + from_col)}{from_row}{chr(ord('a') + to_col)}{to_row}"
