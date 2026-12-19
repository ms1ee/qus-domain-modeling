"""CSV export with a field-description header."""
import csv
import os


class CSVExporter:
    def __init__(self, file_path, includes_header=True):
        self.file_path = file_path
        self.includes_header = includes_header

    def export(self, title, columns, rows):
        """
        columns: list of (field_name, description) tuples.
        rows: iterable of sequences matching the columns.
        Returns the number of data rows written.
        """
        directory = os.path.dirname(os.path.abspath(self.file_path))
        os.makedirs(directory, exist_ok=True)
        count = 0
        with open(self.file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            if self.includes_header:
                writer.writerow([f"# {title}"])
                for name, description in columns:
                    writer.writerow([f"# field: {name} - {description}"])
                writer.writerow([name for name, _ in columns])
            for row in rows:
                writer.writerow(list(row))
                count += 1
        return count
