"""Move notation helpers shared by the game engines and the analytics module."""

GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_FILES = "abcdefghi"
BOARD_SHAPES = {
    "gomoku": (GOMOKU_SIZE, GOMOKU_SIZE),
    "xiangqi": (XIANGQI_ROWS, XIANGQI_COLS),
}


def parse_gomoku_position(text):
    """Parse a position such as 'A10' into a 0-based (row, col); None if invalid."""
    if not isinstance(text, str):
        return None
    token = text.strip().upper()
    if len(token) < 2 or len(token) > 3:
        return None
    column_letter = token[0]
    number_text = token[1:]
    if column_letter not in GOMOKU_COLUMNS or not number_text.isdigit():
        return None
    number = int(number_text)
    if not 1 <= number <= GOMOKU_SIZE:
        return None
    return number - 1, GOMOKU_COLUMNS.index(column_letter)


def format_gomoku_position(row, col):
    return f"{GOMOKU_COLUMNS[col]}{row + 1}"


def parse_xiangqi_move(text):
    """Parse a move such as 'b7e7' into (from_row, from_col, to_row, to_col); None if invalid."""
    if not isinstance(text, str):
        return None
    token = text.strip().lower()
    if len(token) != 4:
        return None
    from_file, from_rank, to_file, to_rank = token
    if from_file not in XIANGQI_FILES or to_file not in XIANGQI_FILES:
        return None
    if not (from_rank.isdigit() and to_rank.isdigit()):
        return None
    from_row = int(from_rank)
    to_row = int(to_rank)
    if not (0 <= from_row < XIANGQI_ROWS and 0 <= to_row < XIANGQI_ROWS):
        return None
    return from_row, XIANGQI_FILES.index(from_file), to_row, XIANGQI_FILES.index(to_file)


def format_xiangqi_move(from_row, from_col, to_row, to_col):
    return f"{XIANGQI_FILES[from_col]}{from_row}{XIANGQI_FILES[to_col]}{to_row}"
