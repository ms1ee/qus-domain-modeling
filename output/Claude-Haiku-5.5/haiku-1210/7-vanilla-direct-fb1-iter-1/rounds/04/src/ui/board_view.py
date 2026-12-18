"""ASCII board rendering with compact / standard / expanded display styles."""
import unicodedata

GOMOKU_SYMBOLS = {None: "+", 1: "●", 2: "○"}
XIANGQI_SYMBOLS = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
CELL_WIDTHS = {"compact": 2, "standard": 3, "expanded": 4}
GOMOKU_COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMN_LETTERS = "abcdefghi"


def normalize_style(style):
    return style if style in CELL_WIDTHS else "standard"


def display_width(text):
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad_center(text, width):
    extra = max(0, width - display_width(text))
    left = extra // 2
    return " " * left + text + " " * (extra - left)


def render_gomoku(grid, style="standard"):
    style = normalize_style(style)
    width = CELL_WIDTHS[style]
    size = len(grid)
    letters = GOMOKU_COLUMN_LETTERS[:size]
    lines = ["    " + "".join(pad_center(ch, width) for ch in letters)]
    for r in range(size):
        cells = "".join(pad_center(GOMOKU_SYMBOLS.get(grid[r][c], "?"), width) for c in range(size))
        lines.append("%3d %s" % (r + 1, cells))
        if style == "expanded" and r < size - 1:
            lines.append("    " + "-" * (width * size))
    return "\n".join(lines)


def render_xiangqi(grid, style="standard"):
    style = normalize_style(style)
    width = CELL_WIDTHS[style]
    header = "   " + "".join(pad_center(ch, width) for ch in XIANGQI_COLUMN_LETTERS)
    lines = [header]
    for r, row in enumerate(grid):
        cells = "".join(
            pad_center(XIANGQI_SYMBOLS[p] if p else "+", width) for p in row
        )
        lines.append("%2d %s" % (r, cells))
        if r == 4:
            lines.append("   " + pad_center("楚 河      汉 界", width * len(XIANGQI_COLUMN_LETTERS)))
    lines.append(header)
    return "\n".join(lines)
