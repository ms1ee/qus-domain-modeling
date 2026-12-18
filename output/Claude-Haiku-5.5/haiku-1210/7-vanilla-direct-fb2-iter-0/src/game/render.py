"""Shared ASCII board rendering with compact / standard / expanded display styles."""

BOARD_STYLES = ("compact", "standard", "expanded")
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


def render_grid(cells, row_labels, col_labels, style="standard", extra_lines=None):
    """Render a 2-D list of cell strings.

    compact  : cells packed together, no column header
    standard : single space between cells, column header shown
    expanded : wide spacing and a blank line between rows
    extra_lines: optional {row_index: text} inserted after that row (e.g. river marker)
    """
    if style not in _SEPARATORS:
        style = "standard"
    sep = _SEPARATORS[style]
    extra_lines = extra_lines or {}
    all_cells = [str(c) for row in cells for c in row]
    width = max([len(str(x)) for x in col_labels] + [len(c) for c in all_cells] + [1])
    label_width = max([len(str(x)) for x in row_labels] + [0])
    lines = []
    if style != "compact" and col_labels:
        header = " " * (label_width + 1) + sep.join(str(x).center(width) for x in col_labels)
        lines.append(header)
    last = len(cells) - 1
    for i, row in enumerate(cells):
        label = str(row_labels[i]).rjust(label_width) if row_labels else ""
        lines.append(f"{label} " + sep.join(str(c).center(width) for c in row))
        if style == "expanded" and i < last:
            lines.append("")
        if i in extra_lines:
            lines.append(extra_lines[i])
    return "\n".join(line.rstrip() for line in lines)
