"""CSV export with a field-description header."""
import csv
import time
from dataclasses import dataclass


@dataclass
class ExportFile:
    fileName: str
    format: str
    headerDescription: str
    exportedAt: float


def export_csv(file_path, title, field_descriptions, header, rows):
    """Write an analysis result to CSV.

    field_descriptions: list of (field name, description) tuples written as
    comment lines before the real header row.
    """
    with open(file_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([f"# {title}"])
        for name, description in field_descriptions:
            writer.writerow([f"# field: {name}", f"description: {description}"])
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
    description_text = "; ".join(f"{name}={desc}" for name, desc in field_descriptions)
    return ExportFile(
        fileName=file_path,
        format="CSV",
        headerDescription=description_text,
        exportedAt=time.time(),
    )
