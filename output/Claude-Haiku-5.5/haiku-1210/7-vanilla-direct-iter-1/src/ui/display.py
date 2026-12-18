"""ASCII board rendering with compact / standard / expanded display styles."""

SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


def render_board(cells, row_labels, col_labels, style="standard", middle_lines=None):
    """Render a grid of single-cell strings with labels.

    cells: list of rows, each a list of strings.
    middle_lines: optional {row_index: text} printed after that row (e.g. the river).
    """
    sep = SEPARATORS.get(style, SEPARATORS["standard"])
    middle_lines = middle_lines or {}
    label_width = max(len(str(label)) for label in row_labels) if row_labels else 1
    pad = " " * (label_width + 1)
    lines = [pad + sep.join(col_labels)]
    for index, row in enumerate(cells):
        label = str(row_labels[index]).rjust(label_width)
        lines.append(f"{label} {sep.join(row)}")
        if index in middle_lines:
            lines.append(pad + middle_lines[index])
    return "\n".join(lines)
