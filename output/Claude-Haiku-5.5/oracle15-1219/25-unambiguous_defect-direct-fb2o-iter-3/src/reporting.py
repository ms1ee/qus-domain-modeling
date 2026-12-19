"""Text report writers for key-value results and the analysis summary."""

from file_utils import write_lines


def write_key_values(path, title, items):
    """Write a titled list of (key, value) pairs."""
    lines = [title, "=" * len(title)]
    for key, value in items:
        lines.append(f"{key}: {value}")
    return write_lines(path, lines)


def write_analysis_summary(path, sections):
    """Write the analysis report; ``sections`` is a list of (title, lines)."""
    lines = ["Analysis Summary", "================", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results available)"])
        lines.append("")
    return write_lines(path, lines)
