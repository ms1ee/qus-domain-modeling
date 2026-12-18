"""CSV export helpers."""
import csv
import os


def write_csv(path, header, rows, descriptions=None):
    """Write rows to a CSV file.

    descriptions: optional list of (field_name, description) tuples written as
    comment lines ("# ...") before the header row, documenting every field.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        if descriptions:
            fh.write("# 字段说明\n")
            for name, text in descriptions:
                fh.write(f"# {name}: {text}\n")
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path
