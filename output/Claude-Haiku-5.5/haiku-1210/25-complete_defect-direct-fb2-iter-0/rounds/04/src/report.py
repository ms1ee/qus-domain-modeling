"""Text reports: SEIR summary and the overall analysis summary."""

import os


def _write_lines(path, lines):
    """Write lines to a UTF-8 text file, creating directories if necessary."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_seir_summary(path, result, params):
    """Write a short summary of the SEIR simulation to a text file."""
    infected = result["I"]
    peak_index = int(infected.argmax())
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Total population N = {params['N']}",
        f"beta = {params['beta']}, sigma = {params['sigma']}, gamma = {params['gamma']}",
        f"Simulation length = {params['days']} days",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious = {infected[peak_index]:.2f} on day {peak_index}",
        f"Final S = {result['S'][-1]:.2f}",
        f"Final E = {result['E'][-1]:.2f}",
        f"Final I = {result['I'][-1]:.2f}",
        f"Final R = {result['R'][-1]:.2f}",
    ]
    return _write_lines(path, lines)


def write_analysis_summary(path, sections):
    """Write the analysis report.

    sections: list of (title, list_of_lines) tuples.
    """
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return _write_lines(path, lines)
