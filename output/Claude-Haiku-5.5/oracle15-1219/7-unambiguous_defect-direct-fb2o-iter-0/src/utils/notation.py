"""Coordinate notation helpers shared by game modules and analytics."""
import re

GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_COLUMNS = "abcdefghi"

_GOMOKU_RE = re.compile(r"([A-Oa-o])\s*(\d{1,2})")
_XIANGQI_MOVE_RE = re.compile(
    r"\s*([a-iA-I])\s*(\d)\s*[-\s]?\s*([a-iA-I])\s*(\d)\s*"
)


def parse_gomoku_position(text):
    """Parse a Gomoku coordinate such as 'A10' into a 0-based (row, col)."""
    if not isinstance(text, str):
        return None
    match = _GOMOKU_RE.fullmatch(text.strip())
    if match is None:
        return None
    col = GOMOKU_COLUMNS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not (0 <= row < GOMOKU_SIZE):
        return None
    return row, col


def gomoku_position_text(row, col):
    return f"{GOMOKU_COLUMNS[col]}{row + 1}"


def xiangqi_position_text(row, col):
    return f"{XIANGQI_COLUMNS[col]}{row}"


def parse_xiangqi_move(text):
    """Parse 'b2-e2', 'b2 e2' or 'b2e2' into ((from_row, from_col), (to_row, to_col))."""
    if not isinstance(text, str):
        return None
    match = _XIANGQI_MOVE_RE.fullmatch(text)
    if match is None:
        return None
    from_col = XIANGQI_COLUMNS.index(match.group(1).lower())
    from_row = int(match.group(2))
    to_col = XIANGQI_COLUMNS.index(match.group(3).lower())
    to_row = int(match.group(4))
    if not (0 <= from_row < XIANGQI_ROWS and 0 <= to_row < XIANGQI_ROWS):
        return None
    return (from_row, from_col), (to_row, to_col)


def xiangqi_move_text(from_row, from_col, to_row, to_col):
    return f"{xiangqi_position_text(from_row, from_col)}-{xiangqi_position_text(to_row, to_col)}"
