"""ASCII rendering helpers for boards and heatmaps."""

STYLE_COMPACT = "compact"
STYLE_STANDARD = "standard"
STYLE_EXPANDED = "expanded"

SEPARATORS = {
    STYLE_COMPACT: " ",
    STYLE_STANDARD: "  ",
    STYLE_EXPANDED: "   ",
}

GOMOKU_SYMBOLS = {None: "+", "B": "●", "W": "○"}
XIANGQI_COLUMNS = "abcdefghi"
HEATMAP_SHADES = " .:-=+*#%@"


def _separator(style):
    return SEPARATORS.get(style, SEPARATORS[STYLE_STANDARD])


def render_gomoku_board(grid, style=STYLE_STANDARD, column_letters="ABCDEFGHIJKLMNO"):
    """Render the Gomoku board. '+' empty, '●' black, '○' white."""
    sep = _separator(style)
    size = len(grid)
    lines = ["   " + sep.join(column_letters[:size])]
    for r, row in enumerate(grid):
        cells = [GOMOKU_SYMBOLS.get(value, "?") for value in row]
        lines.append(f"{r + 1:>2} " + sep.join(cells))
    return "\n".join(lines)


def render_xiangqi_board(grid, style=STYLE_STANDARD):
    """Render the Xiangqi board. Uppercase = Red, lowercase = Black, '.' = empty."""
    sep = _separator(style)
    lines = ["   " + sep.join(XIANGQI_COLUMNS)]
    for r, row in enumerate(grid):
        cells = [value if value else "." for value in row]
        lines.append(f"{r:>2} " + sep.join(cells))
        if r == 4:
            lines.append("   " + "-" * 6 + " 楚河   汉界 " + "-" * 6)
    lines.append("   (大写=红方, 小写=黑方; 行0为黑方底线, 行9为红方底线)")
    return "\n".join(lines)


def render_heatmap(matrix, col_labels, row_labels):
    """Render a matrix of counts as an ASCII heatmap using shade characters."""
    peak = max((value for row in matrix for value in row), default=0)
    levels = len(HEATMAP_SHADES)
    lines = ["   " + "".join(f"{label:<2}" for label in col_labels)]
    for label, row in zip(row_labels, matrix):
        cells = []
        for value in row:
            if value <= 0 or peak <= 0:
                index = 0
            else:
                index = min(levels - 1, 1 + (value * (levels - 2)) // peak)
            cells.append(HEATMAP_SHADES[index] * 2)
        lines.append(f"{label:>2} " + "".join(cells))
    lines.append(f"图例: 空白=0次, '.'到'@'表示频次递增, 最高频次 {peak} 次")
    return "\n".join(lines)
