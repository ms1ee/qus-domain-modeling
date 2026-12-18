"""ASCII rendering for Gomoku and Xiangqi boards."""

GOMOKU_GLYPHS = {0: "+", 1: "●", 2: "○"}
STYLE_STEP = {"compact": 1, "standard": 2, "expanded": 4}


def _normalize_style(style):
    return style if style in STYLE_STEP else "standard"


def render_gomoku(grid, style="standard"):
    """Render a Gomoku grid (0 empty, 1 black, 2 white) as text."""
    style = _normalize_style(style)
    step = STYLE_STEP[style]
    size = len(grid)
    lines = []
    if style != "compact":
        letters = [chr(ord("A") + i) for i in range(size)]
        lines.append("   " + "".join(letter.ljust(step) for letter in letters).rstrip())
    for row in range(size):
        cells = "".join(
            GOMOKU_GLYPHS.get(grid[row][col], "?").ljust(step) for col in range(size)
        ).rstrip()
        lines.append("%2d %s" % (row + 1, cells))
    return "\n".join(lines)


def render_xiangqi(grid, style="standard"):
    """Render a Xiangqi grid (10 x 9, None = empty) as text."""
    style = _normalize_style(style)
    step = STYLE_STEP[style]
    cols = len(grid[0])
    lines = []
    if style != "compact":
        letters = [chr(ord("A") + c) for c in range(cols)]
        lines.append("   " + "".join(letter.ljust(step) for letter in letters).rstrip())
    for row in range(len(grid)):
        cells = "".join(
            (grid[row][col] or "+").ljust(step) for col in range(cols)
        ).rstrip()
        lines.append("%2d %s" % (row, cells))
        if row == 4:
            river = "   楚河" + " " * max(1, cols * step - 6) + "汉界"
            lines.append(river)
    return "\n".join(lines)
