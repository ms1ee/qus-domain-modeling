"""Plain-text report writers."""

import os
from datetime import datetime

import numpy as np


def write_lines(path, lines):
    """Write lines to a UTF-8 text file and return the same lines."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return list(lines)


def write_seir_summary(result, population, path):
    """Write a summary of an SEIR run to ``path``."""
    infectious = result["I"]
    peak_day = int(np.argmax(infectious))
    lines = [
        "SEIR model summary (PRD parameters)",
        f"Simulation days: {len(result['time']) - 1}",
        f"Basic reproduction number R0 = beta/gamma: {result['R0_basic']:.4f}",
        f"Peak infectious: {infectious[peak_day]:.4f} on day {peak_day}",
        f"Final susceptible: {result['S'][-1]:.4f}",
        f"Final exposed: {result['E'][-1]:.4f}",
        f"Final infectious: {result['I'][-1]:.4f}",
        f"Final recovered: {result['R'][-1]:.4f}",
        f"Total ever infected (N - S_end): {population - result['S'][-1]:.4f}",
    ]
    return write_lines(path, lines)


def write_analysis_summary(path, sections):
    """Write the analysis report.

    Parameters
    ----------
    path : str
        Output file path.
    sections : list of (str, list of str)
        Heading and body lines for each report section.
    """
    lines = [
        "Analysis summary: Markov chain / SEIR epidemic modelling",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
