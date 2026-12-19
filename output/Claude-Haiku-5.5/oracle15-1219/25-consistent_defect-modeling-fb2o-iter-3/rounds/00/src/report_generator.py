"""Builds the textual analysis summary report."""

from __future__ import annotations

import datetime as _dt
import os
from typing import Dict, List

from utils import ensure_dir, get_logger

logger = get_logger()


def _fmt(value, spec=".2f") -> str:
    if value is None:
        return "n/a"
    try:
        return format(float(value), spec)
    except (TypeError, ValueError):
        return str(value)


def build_analysis_summary(context: Dict) -> str:
    """Compose the analysis report text from the results collected by the main program.

    Expected context keys (all optional):
        classic: {"SI"|"SIR"|"SEIR": summary dict}
        real_data: {"available", "issues", "match_accuracy", "estimates",
                    "evaluations", "best_model"}
        isolation: {"baseline": summary, "isolation": summary}
        spatial: {"main": summary, "strategies": {name: summary}}
        sensitivity: {"ranking": {model: [(param, elasticity), ...]}}
        latent: list of LatentPeriodComparison objects
    """
    lines: List[str] = []
    add = lines.append
    add("ANALYSIS SUMMARY")
    add("=" * 72)
    add(f"Generated: {_dt.datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    add("1. MODEL FIT ASSESSMENT")
    add("-" * 72)
    classic = context.get("classic", {})
    if not classic:
        add("  No classic model results available.")
    for name in ("SI", "SIR", "SEIR"):
        s = classic.get(name)
        if not s:
            continue
        add(
            f"  {name}: population {s['N']}, horizon {s['days']} days, "
            f"peak infectious {_fmt(s['peak_I'], '.1f')} at day {_fmt(s['peak_time'], '.0f')}, "
            f"final recovered {_fmt(s.get('final_R'), '.1f')}"
        )
    seir = classic.get("SEIR")
    if seir and seir.get("R0_basic") is not None:
        add(f"  SEIR basic reproduction number R0 = {_fmt(seir['R0_basic'], '.3f')}")
    add("")

    add("2. PARAMETER ESTIMATION RESULTS")
    add("-" * 72)
    real = context.get("real_data") or {}
    if not real.get("available"):
        add("  Real data (data/epidemic_data.xlsx) not available; estimation skipped.")
    else:
        add(f"  Column mapping accuracy: {real.get('match_accuracy', 0.0) * 100:.0f}%")
        for issue in real.get("issues", []):
            add(f"  Data note: {issue}")
        for res in real.get("estimates", []):
            params = ", ".join(
                f"{e.parameter_name}={e.fitted_value:.5g} (SE {e.estimation_error:.3g})"
                for e in res.estimates
            )
            add(f"  {res.model_name}: {params}; RMSE={res.rmse:.2f}")
    add("")

    add("3. PREDICTION ACCURACY ANALYSIS")
    add("-" * 72)
    if real.get("evaluations"):
        for ev in real["evaluations"]:
            add(f"  {ev.model_name}: MSE={ev.mse:.2f}, MAE={ev.mae:.2f} (infectious series)")
    else:
        add("  Not available.")
    add("")

    add("4. SENSITIVITY ANALYSIS RESULTS")
    add("-" * 72)
    ranking = (context.get("sensitivity") or {}).get("ranking", {})
    if ranking:
        for model_name, entries in ranking.items():
            if entries:
                ordered = ", ".join(f"{p} ({v:+.3f})" for p, v in entries)
                add(f"  {model_name} elasticity of final size: {ordered}")
    else:
        add("  Not available.")
    add("")

    add("5. ISOLATION AND SPATIAL RESULTS")
    add("-" * 72)
    iso = context.get("isolation") or {}
    if iso:
        base = iso.get("baseline", {})
        with_iso = iso.get("isolation", {})
        add(
            f"  Seven-state isolation model: peak infectious without isolation "
            f"{_fmt(base.get('peak_infectious'), '.1f')}, with isolation "
            f"{_fmt(with_iso.get('peak_infectious'), '.1f')}"
        )
        add(
            f"  Cumulative infections without / with isolation: "
            f"{_fmt(base.get('cumulative_infections'), '.1f')} / "
            f"{_fmt(with_iso.get('cumulative_infections'), '.1f')}"
        )
    spatial = context.get("spatial") or {}
    for name, summary in (spatial.get("strategies") or {}).items():
        add(
            f"  Spatial strategy '{name}': peak infectious {_fmt(summary.get('peak_I'), '.1f')}, "
            f"final recovered {_fmt(summary.get('final_R'), '.1f')}"
        )
    add("")

    add("6. LATENT PERIOD INFECTIOUSNESS")
    add("-" * 72)
    for row in context.get("latent") or []:
        add(
            f"  {row.scenario_name}: difference {row.difference_metric:+.2f}%, "
            f"peak I {row.peak_infectious:.1f}, final R {row.final_recovered:.1f}"
        )
    add("")

    add("7. MODEL COMPARISON CONCLUSIONS")
    add("-" * 72)
    if real.get("best_model"):
        add(
            f"  Best fit to the observed infectious series: {real['best_model']} "
            "(lowest MSE among SI, SIR and SEIR)."
        )
    if iso and iso.get("baseline") and iso.get("isolation"):
        base_peak = iso["baseline"].get("peak_infectious", 0.0)
        iso_peak = iso["isolation"].get("peak_infectious", 0.0)
        if base_peak:
            reduction = (base_peak - iso_peak) / base_peak * 100.0
            add(f"  Isolation reduced the peak of infectious individuals by {reduction:.2f}%.")
    add("  Limitations: the real-data compartments are approximations (E is the daily new")
    add("  confirmed count, S = population minus cumulative confirmed cases).")
    add("")
    return "\n".join(lines)


def write_analysis_summary(path: str, context: Dict) -> str:
    """Write the analysis summary report to ``path`` and return the path."""
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    text = build_analysis_summary(context)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    logger.info("analysis summary written to %s", path)
    return path
