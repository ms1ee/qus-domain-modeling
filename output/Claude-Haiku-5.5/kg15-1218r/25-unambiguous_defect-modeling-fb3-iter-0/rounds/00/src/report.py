"""Plain-text file writing and the analysis summary report."""

import os
from datetime import datetime


def write_text_file(path, text):
    """Write text (UTF-8) to ``path``, creating parent directories as needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def write_analysis_summary(path, sections):
    """Write the analysis summary report.

    sections: iterable of (title, lines) where lines is a list of strings.
    """
    lines = [
        "Analysis summary",
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(str(item) for item in body)
        else:
            lines.append("(no data)")
        lines.append("")
    return write_text_file(path, "\n".join(lines) + "\n")
