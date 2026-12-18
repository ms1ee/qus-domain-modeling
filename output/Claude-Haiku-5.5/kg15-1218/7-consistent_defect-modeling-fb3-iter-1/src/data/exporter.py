"""CSV export with field-description header and ASCII heatmap rendering."""

import csv
import os

HEAT_SCALE = " .:-=+*#%@"


def _cell_char(count, max_count):
    if count <= 0 or max_count <= 0:
        return HEAT_SCALE[0]
    levels = len(HEAT_SCALE) - 1
    index = 1 + min(levels - 1, int((levels - 1) * count / max_count))
    return HEAT_SCALE[index]


def render_heatmap(counts, rows, cols, row_labels, col_labels, title=""):
    """Render a count grid as ASCII. counts maps (row, col) -> count."""
    max_count = max(counts.values(), default=0)
    lines = []
    if title:
        lines.append(title)
    lines.append("    " + "".join(f"{label} " for label in col_labels[:cols]))
    for row in range(rows):
        cells = []
        for col in range(cols):
            cells.append(_cell_char(counts.get((row, col), 0), max_count) + " ")
        label = row_labels[row] if row < len(row_labels) else str(row)
        lines.append(f"{label:>3} " + "".join(cells))
    lines.append(f"图例：空格=0次，'.'最少，'@'最多（单格最高 {max_count} 次）")
    return "\n".join(lines)


class DataExporter:
    """Writes analysis results to a CSV file."""

    def __init__(self, file_path):
        self.file_path = file_path
        self.csv_header = ""

    def export(self, title, field_descriptions, header, rows):
        self.csv_header = ",".join(header)
        directory = os.path.dirname(os.path.abspath(self.file_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write(f"# {title}\n")
            for name, description in field_descriptions:
                handle.write(f"# 字段 {name}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return self.file_path
