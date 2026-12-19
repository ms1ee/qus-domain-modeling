"""Text reports: SEIR run summary and the consolidated analysis summary."""

from datetime import datetime

import numpy as np

from config import write_text_lines


def write_seir_summary(path, result):
    """Write key indicators of an SEIR run to a text file."""
    infected = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Duration (days): {len(infected) - 1}",
        f"Basic reproduction number R0 (beta/gamma): {result['R0_basic']:.4f}",
        f"Peak infectious: {infected[peak_idx]:.4f} at day {peak_idx}",
        f"Peak exposed: {float(np.max(result['E'])):.4f}",
        f"Final susceptible: {float(result['S'][-1]):.4f}",
        f"Final exposed: {float(result['E'][-1]):.4f}",
        f"Final infectious: {float(result['I'][-1]):.4f}",
        f"Final recovered: {float(result['R'][-1]):.4f}",
    ]
    return write_text_lines(path, lines)


def write_analysis_summary(path, sections):
    """Write the consolidated analysis report.

    Parameters
    ----------
    path : str or Path
        Output file (output/reports/analysis_summary.txt).
    sections : list[tuple[str, list[str]]]
        Pairs of (section title, lines of text).
    """
    lines = [
        "Analysis summary: Markov chain / SEIR epidemic modelling",
        f"Generated at: {datetime.now().isoformat(timespec='seconds')}",
        "=" * 60,
    ]
    for title, body in sections:
        lines.append("")
        lines.append(title)
        lines.append("-" * len(title))
        if body:
            lines.extend(str(item) for item in body)
        else:
            lines.append("(no results)")
    return write_text_lines(path, lines)
