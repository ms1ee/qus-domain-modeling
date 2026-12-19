"""Plain-text table formatting helper."""


def format_table(headers, rows):
    """Render headers and rows as an aligned plain-text table."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in str_rows:
        for index, cell in enumerate(row):
            if index < len(widths):
                widths[index] = max(widths[index], len(cell))

    def render(cells):
        return " | ".join(
            cell.ljust(widths[index]) for index, cell in enumerate(cells)
        ).rstrip()

    separator = "-+-".join("-" * width for width in widths)
    lines = [render([str(h) for h in headers]), separator]
    lines.extend(render(row) for row in str_rows)
    return "\n".join(lines)
