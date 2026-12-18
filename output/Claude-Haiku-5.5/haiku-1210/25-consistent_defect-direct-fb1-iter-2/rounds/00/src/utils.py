"""General file-system, text-table and logging helpers used across the project."""

import csv
import logging
import os

from config import (
    DATA_DIR,
    IMAGES_DIR,
    OUTPUT_DATA_DIR,
    OUTPUT_DIR,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
)

OUTPUT_DIRECTORIES = (
    DATA_DIR,
    OUTPUT_DIR,
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    OUTPUT_DATA_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)


def ensure_dir(path):
    """Create a directory (and parents) if it does not exist and return the path."""
    os.makedirs(path, exist_ok=True)
    return path


def ensure_output_dirs():
    """Create every directory used by the program."""
    for directory in OUTPUT_DIRECTORIES:
        ensure_dir(directory)


def write_text(path, text):
    """Write UTF-8 text to ``path``, creating parent directories as needed."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def write_csv(path, header, rows):
    """Write a list of dictionaries to a CSV file with the given header order."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    return path


def format_table(rows, columns, float_fmt="{:.6g}"):
    """Render a list of dictionaries as a fixed-width plain-text table."""
    widths = {column: len(column) for column in columns}
    rendered = []
    for row in rows:
        cells = {}
        for column in columns:
            value = row.get(column, "")
            text = float_fmt.format(value) if isinstance(value, float) else str(value)
            cells[column] = text
            widths[column] = max(widths[column], len(text))
        rendered.append(cells)
    header = "  ".join(column.ljust(widths[column]) for column in columns)
    separator = "  ".join("-" * widths[column] for column in columns)
    body = ["  ".join(cells[column].ljust(widths[column]) for column in columns)
            for cells in rendered]
    return "\n".join([header, separator] + body)


def setup_logging(level=logging.INFO):
    """Configure a simple console logger for the whole program."""
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
