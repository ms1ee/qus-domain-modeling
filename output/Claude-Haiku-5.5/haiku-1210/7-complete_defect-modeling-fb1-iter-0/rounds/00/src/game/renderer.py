"""ASCII board rendering shared by the game modules."""


def render_board(rows, cols, cell_fn, style, col_labels, row_labels, extra_after=None):
    """Renders a board.

    style: 'compact' (no labels), 'standard' (labels), 'expanded' (labels, wider spacing).
    cell_fn(row, col) returns the text of one cell.
    extra_after: optional {row_index: text} lines inserted after the given row.
    """
    extra_after = extra_after or {}
    separator = "   " if style == "expanded" else " "
    show_labels = style != "compact"
    label_width = max(len(label) for label in row_labels) if show_labels else 0
    lines = []
    if show_labels:
        lines.append(" " * (label_width + 1) + separator.join(col_labels))
    for r in range(rows):
        cells = separator.join(cell_fn(r, c) for c in range(cols))
        prefix = f"{row_labels[r]:>{label_width}} " if show_labels else ""
        lines.append(prefix + cells)
        if style == "expanded" and r < rows - 1:
            lines.append("")
        if r in extra_after:
            lines.append(extra_after[r])
    return "\n".join(lines)
