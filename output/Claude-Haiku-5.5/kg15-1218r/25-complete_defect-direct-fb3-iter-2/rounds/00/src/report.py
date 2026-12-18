"""Report assembly and plain-text file output."""

from datetime import datetime
from pathlib import Path


def write_lines(lines, path):
    """Write text lines to ``path`` (UTF-8), creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_report(sections, failures):
    """Assemble the analysis summary as a list of lines.

    Args:
        sections: list of (title, lines) tuples in presentation order.
        failures: list of messages about stages that failed or produced warnings.
    """
    lines = [
        "Analysis summary: Markov chain infectious disease models with Brownian motion",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "=" * 72,
        "",
    ]
    for index, (title, body) in enumerate(sections, start=1):
        lines.append(f"{index}. {title}")
        lines.append("-" * 72)
        lines.extend(body)
        lines.append("")
    lines.append("Stage failures and warnings")
    lines.append("-" * 72)
    lines.extend(failures if failures else ["None"])
    return lines
