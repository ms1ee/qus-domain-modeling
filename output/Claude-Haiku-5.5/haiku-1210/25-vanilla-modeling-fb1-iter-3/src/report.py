"""Generation of the brief analysis report (output/reports/analysis_summary.txt)."""

from datetime import datetime
from pathlib import Path

SECTIONS = [
    ("Model fit assessment", "model_fit"),
    ("Parameter estimation results", "parameter_estimation"),
    ("Prediction accuracy analysis", "prediction_accuracy"),
    ("Sensitivity analysis results", "sensitivity"),
    ("Model comparison conclusions", "model_comparison"),
    ("Latent period comparison", "latent_period"),
    ("Isolation measures", "isolation"),
    ("Spatial Brownian motion model", "spatial"),
    ("Data processing", "data"),
]


def write_analysis_summary(path, sections):
    """Write the analysis report.

    Parameters
    ----------
    path : str or Path
        Output file.
    sections : dict
        Section key (see SECTIONS) -> list of text lines.  Missing or empty
        sections are reported as "not available".
    """
    lines = [
        "Analysis summary: Markov chain infectious disease models with Brownian motion",
        f"Generated at {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, key in SECTIONS:
        lines.append(title)
        items = sections.get(key) or ["not available"]
        lines.extend(f"  {item}" for item in items)
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)
