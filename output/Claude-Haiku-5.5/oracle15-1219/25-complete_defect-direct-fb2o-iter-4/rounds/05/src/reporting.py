"""Writing the consolidated analysis summary report."""

from pathlib import Path


def write_analysis_summary(path, sections):
    """Write ``sections`` (list of (title, lines)) as a plain-text report."""
    lines = ["Analysis Summary: Markov chain / SEIR epidemic models with",
             "Brownian motion spatial extension", "=" * 72, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
