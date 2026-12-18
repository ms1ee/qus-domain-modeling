"""Helpers for writing plain-text result files and the analysis summary."""
from datetime import datetime
from pathlib import Path


def write_lines(path, lines):
    """Write a list of text lines to a file (UTF-8), creating parent directories."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(str(line) for line in lines) + "\n", encoding="utf-8")
    return str(out)


def write_key_value_file(path, title, pairs):
    """Write a titled list of key: value pairs."""
    lines = [title, "=" * len(title)]
    lines.extend(f"{key}: {value}" for key, value in pairs)
    return write_lines(path, lines)


def write_analysis_summary(path, sections):
    """Write the analysis summary report.

    sections: list of (title, lines) tuples; each becomes a headed block of text.
    """
    lines = [
        "Analysis Summary",
        f"Generated at: {datetime.now().isoformat(timespec='seconds')}",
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
    return write_lines(path, lines)
