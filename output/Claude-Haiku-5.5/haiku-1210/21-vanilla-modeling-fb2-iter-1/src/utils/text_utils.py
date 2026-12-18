"""Text formatting helpers for console tables."""


def format_table(headers, rows):
    """Return a plain-text table string built from headers and rows."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt(cells):
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    separator = "-+-".join("-" * w for w in widths)
    lines = [fmt([str(h) for h in headers]), separator]
    lines.extend(fmt(row) for row in str_rows)
    return "\n".join(lines)
