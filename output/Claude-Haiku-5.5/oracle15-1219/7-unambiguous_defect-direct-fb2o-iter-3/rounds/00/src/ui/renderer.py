"""ASCII board rendering with compact / standard / expanded display styles."""

STYLES = ("compact", "standard", "expanded")
GOMOKU_CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
XIANGQI_CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_FILES = "abcdefghi"
XIANGQI_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}


def normalize_style(style):
    return style if style in STYLES else "standard"


def _gomoku_symbol(value):
    if value in (None, 0, "", "+"):
        return "+"
    if value in (2, "2", "W", "O"):
        return "○"
    return "●"


def render_gomoku(grid, style="standard"):
    """Render a gomoku grid: '+' empty, '●' black, '○' white."""
    style = normalize_style(style)
    width = GOMOKU_CELL_WIDTH[style]
    size = len(grid)
    columns = GOMOKU_COLUMNS[:len(grid[0])] if grid else ""
    lines = ["    " + "".join(col.ljust(width) for col in columns).rstrip()]
    for r, row in enumerate(grid):
        cells = "".join(_gomoku_symbol(v).ljust(width) for v in row).rstrip()
        lines.append(f"{r + 1:>3} {cells}")
        if style == "expanded" and r < size - 1:
            lines.append("")
    return "\n".join(lines)


def render_xiangqi(grid, style="standard"):
    """Render a xiangqi grid with Chinese piece names and the river marker."""
    style = normalize_style(style)
    width = XIANGQI_CELL_WIDTH[style]
    lines = ["    " + "".join(f.ljust(width) for f in XIANGQI_FILES).rstrip()]
    for r, row in enumerate(grid):
        cells = "".join(XIANGQI_NAMES.get(v, "+") if v else "+" for v in row)
        cells = "".join(
            (XIANGQI_NAMES.get(v, "?") if v else "+").ljust(width) for v in row
        ).rstrip()
        lines.append(f"{r:>3} {cells}")
        if r == 4:
            lines.append("     楚 河" + " " * (width * 3) + "汉 界")
        if style == "expanded" and r < len(grid) - 1:
            lines.append("")
    return "\n".join(lines)
