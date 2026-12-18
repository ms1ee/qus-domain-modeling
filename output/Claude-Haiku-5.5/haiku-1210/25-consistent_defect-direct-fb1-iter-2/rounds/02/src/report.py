"""Writing the consolidated analysis summary report."""

from utils import write_text


def write_analysis_summary(path, sections):
    """Write the analysis report.

    ``sections`` is a list of (title, lines) tuples; each title becomes a heading
    followed by its lines of text.
    """
    lines = ["Analysis Summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(str(item) for item in body)
        lines.append("")
    return write_text(path, "\n".join(lines))
