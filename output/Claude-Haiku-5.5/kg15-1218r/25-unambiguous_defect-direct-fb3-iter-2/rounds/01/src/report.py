"""Assembly of the consolidated analysis summary report."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)


def write_analysis_summary(path, sections: Dict[str, List[str]]) -> Path:
    """Write output/reports/analysis_summary.txt.

    ``sections`` maps a section title to the lines of its body.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Analysis summary: Markov chain infectious disease models and Brownian motion",
        "=" * 78,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results available)"])
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    logger.info("analysis summary written to %s", path)
    return path
