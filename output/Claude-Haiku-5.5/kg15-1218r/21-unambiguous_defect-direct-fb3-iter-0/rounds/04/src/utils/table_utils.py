"""Plain-text table formatting helpers."""


def format_table(headers, rows):
    """Return a list of aligned text lines for the given headers and rows."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in str_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def render(cells):
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    lines = [render([str(h) for h in headers]),
             "  ".join("-" * w for w in widths)]
    lines.extend(render(row) for row in str_rows)
    return lines
