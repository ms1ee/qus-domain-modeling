"""Coordinate encoding/decoding shared by the game modules and the analytics center."""

import re

GOMOKU_SIZE = 15
COL_LETTERS_GOMOKU = "ABCDEFGHIJKLMNO"
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
COL_LETTERS_XIANGQI = "ABCDEFGHI"

_XIANGQI_TEXT_PATTERN = re.compile(r"^([A-Ia-i])([0-9])([A-Ia-i])([0-9])$")


def gomoku_token(row, col):
    """Encode a 0-based (row, col) as a gomoku coordinate such as 'A10'."""
    return f"{COL_LETTERS_GOMOKU[col]}{row + 1}"


def parse_gomoku_token(text):
    """Decode a gomoku coordinate like 'H8' into 0-based (row, col); None if invalid."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().upper()
    if len(cleaned) < 2 or len(cleaned) > 3:
        return None
    letter, digits = cleaned[0], cleaned[1:]
    if letter not in COL_LETTERS_GOMOKU or not (digits.isascii() and digits.isdigit()):
        return None
    row = int(digits) - 1
    if not 0 <= row < GOMOKU_SIZE:
        return None
    return row, COL_LETTERS_GOMOKU.index(letter)


def xiangqi_token(from_row, from_col, to_row, to_col):
    """Encode a xiangqi move as 'fr,fc,tr,tc' for storage."""
    return f"{from_row},{from_col},{to_row},{to_col}"


def parse_xiangqi_token(token):
    """Decode a stored xiangqi move token; returns (fr, fc, tr, tc) or None."""
    if not isinstance(token, str):
        return None
    parts = token.strip().split(",")
    if len(parts) != 4:
        return None
    try:
        values = tuple(int(part) for part in parts)
    except ValueError:
        return None
    fr, fc, tr, tc = values
    if not (0 <= fr < XIANGQI_ROWS and 0 <= tr < XIANGQI_ROWS
            and 0 <= fc < XIANGQI_COLS and 0 <= tc < XIANGQI_COLS):
        return None
    return values


def parse_xiangqi_move_text(text):
    """Parse user input such as 'b2e2' (column letter A-I, row digit 0-9) into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    match = _XIANGQI_TEXT_PATTERN.match(text.strip())
    if not match:
        return None
    fc = COL_LETTERS_XIANGQI.index(match.group(1).upper())
    fr = int(match.group(2))
    tc = COL_LETTERS_XIANGQI.index(match.group(3).upper())
    tr = int(match.group(4))
    if fr >= XIANGQI_ROWS or tr >= XIANGQI_ROWS:
        return None
    return fr, fc, tr, tc


def xiangqi_move_text(from_row, from_col, to_row, to_col):
    """Render a xiangqi move in user notation such as 'b2e2'."""
    return f"{COL_LETTERS_XIANGQI[from_col]}{from_row}{COL_LETTERS_XIANGQI[to_col]}{to_row}"
