"""Plain-text report writers for analysis summaries and model outputs."""

import os

import numpy as np


def write_lines(path, lines):
    """Write a list of text lines to ``path`` (directories are created)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_seir_summary(path, result, model):
    """Write a summary of the standard SEIR simulation."""
    peak_index = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        "==================",
        f"Population N: {model.N:.0f}",
        f"beta: {model.beta}",
        f"sigma (incubation-to-infection rate): {model.sigma}",
        f"gamma (recovery rate): {model.gamma}",
        f"r (contact rate): {model.r}",
        f"latent infectivity: {model.latent_infectivity}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Simulation length (days): {model.days}",
        f"Peak infected: {result['I'][peak_index]:.2f} on day {peak_index}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]
    return write_lines(path, lines)


def write_analysis_summary(path, sections):
    """Write the analysis report; ``sections`` is a list of (title, lines)."""
    lines = ["Analysis summary", "=" * 64, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
