"""CSV export of analysis results with a field-description header."""
import csv
import os


class CSVExporter:
    """Writes analysis results to a CSV file."""

    def __init__(self, output_path, include_header=True):
        self.output_path = output_path
        self.include_header = include_header

    def export(self, result_type, headers, rows, descriptions=None):
        """Write the CSV file and return its path."""
        directory = os.path.dirname(os.path.abspath(self.output_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.output_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            if self.include_header:
                writer.writerow([f"# result_type: {result_type}"])
                for field, description in (descriptions or {}).items():
                    writer.writerow([f"# field {field}: {description}"])
                writer.writerow(headers)
            for row in rows:
                writer.writerow(row)
        return self.output_path
