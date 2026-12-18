"""Plain-text table formatting helper."""


def format_table(headers: list, rows: list[list]) -> list[str]:
    """Return lines of a left-aligned text table."""
    header_cells = [str(h) for h in headers]
    body = [[str(cell) for cell in row] for row in rows]

    widths = [len(h) for h in header_cells]
    for row in body:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def render(cells: list[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    lines = [render(header_cells), "  ".join("-" * w for w in widths)]
    lines.extend(render(row) for row in body)
    return lines
