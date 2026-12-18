"""CSV export helper that writes a field description header."""
import csv
import os


def export_csv(file_path, description_lines, headers, rows):
    """Write description comment lines, a header row and data rows. Returns absolute path."""
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    with open(file_path, "w", newline="", encoding="utf-8") as handle:
        for line in description_lines:
            handle.write("# " + line + "\n")
        writer = csv.writer(handle)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)
    return os.path.abspath(file_path)
