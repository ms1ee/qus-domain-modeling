"""Text report writers for result files and the analysis summary."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Iterable, List, Mapping

LOGGER = logging.getLogger(__name__)


def write_text_file(path: object, lines: Iterable[str]) -> Path:
    """Write lines to a UTF-8 text file, creating parent directories."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    LOGGER.info("Wrote %s", out)
    return out


def _fmt(value: object, digits: int = 3) -> str:
    """Format numbers for reports, passing other values through."""
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def write_analysis_summary(path: object, results: Mapping[str, object]) -> Path:
    """Write output/reports/analysis_summary.txt from collected stage results."""
    lines: List[str] = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    sir = results.get("sir")
    if isinstance(sir, dict):
        lines.append(
            f"- SIR (beta={sir['beta']}, gamma={sir['gamma']}): R0 = beta/gamma = {_fmt(sir['R0'])}; "
            f"peak infectious = {_fmt(sir['peak_I'], 1)} on day {sir['peak_day']}"
        )
        for note in sir.get("edge_notes", []):
            lines.append(f"  edge case: {note}")
    seir = results.get("seir")
    if isinstance(seir, dict):
        lines.append(
            f"- SEIR: R0 = {_fmt(seir['R0_basic'])}; peak infectious = {_fmt(seir['peak_infected'], 1)} "
            f"on day {seir['peak_day']}; final epidemic size = {_fmt(seir['final_size'], 1)}"
        )
    si = results.get("si")
    if isinstance(si, dict):
        lines.append(f"- SI: final infectious count = {_fmt(si['final_I'], 1)}")
    iso = results.get("isolation")
    if isinstance(iso, dict):
        lines.append(
            f"- Isolation SEIR: peak infectious without isolation = {_fmt(iso['peak_no_isolation'], 1)}, "
            f"with isolation = {_fmt(iso['peak_with_isolation'], 1)} "
            f"(reduction {_fmt(iso['peak_reduction_percent'], 2)}%)"
        )
        lines.append(
            f"  cumulative infections: {_fmt(iso['cumulative_no_isolation'], 1)} without isolation vs "
            f"{_fmt(iso['cumulative_with_isolation'], 1)} with isolation"
        )
    spatial = results.get("spatial")
    if isinstance(spatial, dict):
        lines.append(f"- Spatial model: {spatial.get('frames', 0)} animation frames written")

    lines += ["", "2. Parameter estimation results"]
    data = results.get("data") or {}
    if isinstance(data, dict) and data.get("available"):
        lines += [f"  {line}" for line in data.get("estimates_lines", [])]
    else:
        lines.append("- Real data unavailable; parameter estimation was skipped.")

    lines += ["", "3. Prediction accuracy"]
    metrics = data.get("metrics") if isinstance(data, dict) else None
    if metrics:
        for name, values in metrics.items():
            lines.append(f"- {name}: MSE = {values['mse']:.4f}, MAE = {values['mae']:.4f}")
        lines.append(f"- Best model by MSE: {data.get('best')}")
    else:
        lines.append("- No prediction comparison available.")

    lines += ["", "4. Sensitivity analysis results"]
    sens = results.get("sensitivity_lines")
    if sens:
        lines += [f"  {line}" for line in sens]
    else:
        lines.append("- Sensitivity analysis not available.")

    lines += ["", "5. Model comparison conclusions"]
    latent = results.get("latent")
    if latent:
        base = next((r for r in latent if r["latent_infectivity"] == 0.0), None)
        top = max(latent, key=lambda r: r["final_size"])
        lines.append(
            f"- Latent-period infectiousness: largest final size {_fmt(top['final_size'], 1)} "
            f"at k = {top['latent_infectivity']:.2f}"
            + (f" (baseline {_fmt(base['final_size'], 1)})" if base else "")
        )
    if isinstance(iso, dict):
        verdict = "effective" if iso["peak_reduction_percent"] > 0 else "not effective"
        lines.append(f"- Isolation measures are {verdict} in reducing the infectious peak.")
    if isinstance(spatial, dict) and spatial.get("strategies"):
        strategies: Dict[str, dict] = spatial["strategies"]
        best = min(strategies, key=lambda k: strategies[k]["final_cumulative_infected"])
        lines.append(
            f"- Spatial model: strategy '{best}' gives the smallest final cumulative infections "
            f"({_fmt(strategies[best]['final_cumulative_infected'], 1)})."
        )
        for name, values in strategies.items():
            lines.append(
                f"  {name}: peak infectious {_fmt(values['peak_infected'], 1)} on day {values['peak_day']}, "
                f"final cumulative infections {_fmt(values['final_cumulative_infected'], 1)}"
            )
    failures = results.get("failures") or []
    lines += ["", "6. Run status"]
    lines.append("- All stages completed." if not failures else f"- Failed stages: {', '.join(failures)}")
    return write_text_file(path, lines)
