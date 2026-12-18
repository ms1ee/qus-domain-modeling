"""Shared ASCII board rendering helpers supporting compact, standard and expanded styles."""

SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


def render_board(row_labels, col_labels, cells, style="standard", extra_lines=None):
    """Render a grid of single-character cells with labels.

    extra_lines maps a row index to a line printed right after that row (e.g. the river).
    """
    extra_lines = extra_lines or {}
    if style not in SEPARATORS:
        style = "standard"
    sep = SEPARATORS[style]
    width = len(sep) + 1
    label_width = max(len(str(label)) for label in row_labels)
    header = " " * (label_width + 2) + "".join(str(label).ljust(width) for label in col_labels).rstrip()
    lines = [header]
    last_index = len(cells) - 1
    for index, row in enumerate(cells):
        body = "".join(str(cell).ljust(width) for cell in row).rstrip()
        lines.append(f"{str(row_labels[index]).rjust(label_width)}  {body}")
        if index in extra_lines:
            lines.append(extra_lines[index])
        elif style == "expanded" and index != last_index:
            lines.append("")
    return "\n".join(lines)
