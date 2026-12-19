"""ASCII / text rendering of boards in compact, standard and expanded styles."""

VALID_STYLES = ("compact", "standard", "expanded")
GOMOKU_SYMBOLS = {0: "+", 1: "●", 2: "○"}
XIANGQI_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
XIANGQI_EMPTY = "·"
COL_LETTERS = "ABCDEFGHI"


def _normalize_style(style):
    return style if style in VALID_STYLES else "standard"


def render_gomoku(grid, style="standard"):
    """Render the 15x15 Gomoku board. '+' empty, '●' black, '○' white."""
    style = _normalize_style(style)
    separator = {"compact": "", "standard": " ", "expanded": "   "}[style]
    lines = []
    if style != "compact":
        lines.append("    " + separator.join(COL_LETTERS[: len(grid[0])]))
    for index, row in enumerate(grid):
        cells = separator.join(GOMOKU_SYMBOLS.get(value, "+") for value in row)
        label = "" if style == "compact" else f"{index + 1:>3} "
        lines.append(label + cells)
    return "\n".join(lines)


def render_xiangqi(grid, style="standard"):
    """Render the 10x9 Xiangqi board with the river marker between rows 4 and 5."""
    style = _normalize_style(style)
    separator = {"compact": "", "standard": " ", "expanded": "  "}[style]
    lines = []
    if style != "compact":
        lines.append("   " + separator.join(COL_LETTERS[: len(grid[0])]))
    for index, row in enumerate(grid):
        cells = separator.join(XIANGQI_NAMES.get(piece, XIANGQI_EMPTY) if piece else XIANGQI_EMPTY
                               for piece in row)
        label = "" if style == "compact" else f"{index:>2} "
        lines.append(label + cells)
        if index == 4:
            lines.append("   ═════ 楚 河 ═════ 汉 界 ═════")
    return "\n".join(lines)
