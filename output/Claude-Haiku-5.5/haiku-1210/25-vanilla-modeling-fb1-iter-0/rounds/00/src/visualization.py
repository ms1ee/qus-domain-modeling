"""Plotting utilities: model curves, isolation comparison, spatial frames."""

from __future__ import annotations

from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")  # non-interactive backend so the program runs headless
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return str(target)


def plot_si(result: dict, path) -> str:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["I"]))
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(days, result["S"], label="Susceptible (S)")
    ax.plot(days, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path) -> str:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    days = np.arange(len(result["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("Susceptible (S)")
    ax1.set_ylabel("Infectious (I)")
    ax1.set_title("SIR phase diagram (S vs I)")
    ax1.grid(alpha=0.3)

    ax2.plot(days, result["S"], label="S")
    ax2.plot(days, result["I"], label="I")
    ax2.plot(days, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path) -> str:
    """Multi-state time series for the SEIR model."""
    days = np.asarray(result.get("time", np.arange(len(result["I"]))))
    fig, ax = plt.subplots(figsize=(10, 6))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(days, result[key], label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolation: dict, path) -> str:
    """Compare transmission curves before and after isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))
    days = baseline["time"]
    ax1.plot(days, baseline["I"], "--", label="Infectious, no isolation")
    ax1.plot(days, isolation["I"], label="Infectious, with isolation")
    ax1.plot(days, baseline["H"], "--", label="Hospitalized, no isolation")
    ax1.plot(days, isolation["H"], label="Hospitalized, with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Population")
    ax1.set_title("Infectious and hospitalized curves")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)

    ax2.plot(days, isolation["Sq"] + isolation["Eq"], label="Isolated (Sq + Eq), with isolation")
    ax2.plot(days, isolation["E"], label="Exposed, with isolation")
    ax2.plot(days, baseline["E"], "--", label="Exposed, no isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Population")
    ax2.set_title("Isolation and exposed curves")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(frames: List[dict], grid_size: float, directory) -> List[str]:
    """Save one PNG per snapshot as ``frame_<day>.png`` in ``directory``."""
    out_dir = Path(directory)
    out_dir.mkdir(parents=True, exist_ok=True)
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    saved = []
    for frame in frames:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in colors.items():
            mask = (frame["state"] == state) & (~frame["isolated"])
            ax.scatter(frame["x"][mask], frame["y"][mask], s=8, c=color, label=state)
            iso_mask = (frame["state"] == state) & frame["isolated"]
            if np.any(iso_mask):
                ax.scatter(
                    frame["x"][iso_mask], frame["y"][iso_mask], s=18,
                    c=color, marker="x", label=f"{state} (isolated)",
                )
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, day {frame['day']}")
        ax.legend(fontsize=7, loc="upper right")
        path = out_dir / f"frame_{frame['day']}.png"
        saved.append(_save(fig, path))
    return saved


def plot_spatial_timeseries(result: dict, path) -> str:
    """Time series of state counts and isolated individuals for the spatial model."""
    days = result["time"]
    fig, ax = plt.subplots(figsize=(10, 6))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(days, result[key], label=label)
    ax.plot(days, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
</visualization>

<file path="src/report.py">
"""Generation of the analysis summary report."""

from __future__ import annotations

from datetime import date
from pathlib import Path


def _fmt(value, spec=".4f") -> str:
    if value is None:
        return "n/a"
    try:
        return format(value, spec)
    except (TypeError, ValueError):
        return str(value)


def build_analysis_report(state: dict, path) -> Path:
    """Write output/reports/analysis_summary.txt from the collected results.

    Missing sections (for example when the real data could not be loaded) are
    reported as not available instead of raising errors.
    """
    lines = []
    add = lines.append
    add("ANALYSIS SUMMARY")
    add("=" * 70)
    add(f"Generated: {date.today().isoformat()}")
    add("")

    add("1. Model fit assessment")
    add("-" * 70)
    for key, label in (("si", "SI"), ("sir", "SIR"), ("seir", "SEIR")):
        info = state.get(key)
        if not info:
            add(f"  {label}: not available")
            continue
        add(
            f"  {label}: peak infected = {_fmt(info.get('peak_infected'), '.2f')} "
            f"on day {info.get('peak_day', 'n/a')}, final size = {_fmt(info.get('final_size'), '.2f')}"
        )
        if info.get("R0") is not None:
            add(f"        basic reproduction number R0 = {_fmt(info['R0'])}")
    add("")

    add("2. Parameter estimation results (real data)")
    add("-" * 70)
    fits = state.get("fits") or []
    if not fits:
        add("  not available (observed data missing)")
    for fit in fits:
        params = ", ".join(
            f"{name}={values['fitted']:.6g} (error {values['std_error']:.3g})"
            for name, values in fit["parameters"].items()
        )
        add(f"  {fit['model']}: {params}")
        add(f"        RMSE: " + ", ".join(f"{k}={v:.2f}" for k, v in fit["rmse"].items()))
        if fit.get("R0") is not None:
            add(f"        estimated R0 = {fit['R0']:.4f}")
    add("")

    add("3. Prediction accuracy analysis (out-of-sample, active infectious cases)")
    add("-" * 70)
    comparison = state.get("comparison")
    if not comparison:
        add("  not available")
    else:
        for row in comparison["rows"]:
            add(f"  {row['model']}: MSE(I)={row['mse_I']:.4f}, MAE(I)={row['mae_I']:.4f}")
    add("")

    add("4. Sensitivity analysis results (SEIR)")
    add("-" * 70)
    sensitivity = state.get("sensitivity")
    if not sensitivity:
        add("  not available")
    else:
        for param in sensitivity["ranking"]:
            add(f"  {param}: sensitivity index = {sensitivity['indices'][param]:.4f}")
        add(f"  most sensitive parameter: {sensitivity['most_sensitive']}")
    add("")

    add("5. Model comparison conclusions")
    add("-" * 70)
    if comparison:
        add(f"  best predictive model (lowest out-of-sample MSE on I): {comparison['best_model']}")
    else:
        add("  not available")
    add("")

    add("6. Latent-period infectiousness")
    add("-" * 70)
    latent = state.get("latent")
    if not latent:
        add("  not available")
    else:
        for row in latent:
            add(
                f"  infectious during latency={row['infectiousDuringLatent']}: "
                f"peak infected={row['peakInfected']}, final size={row['finalSize']}"
            )
    add("")

    add("7. Isolation measures (seven-state model)")
    add("-" * 70)
    isolation = state.get("isolation")
    if not isolation:
        add("  not available")
    else:
        m = isolation["metrics"]
        add(
            f"  peak infected: {m['baseline']['peak_infected']:.1f} -> {m['isolation']['peak_infected']:.1f} "
            f"({m['peak_reduction_percent']:.2f}% reduction)"
        )
        add(
            f"  final epidemic size: {m['baseline']['final_size']:.1f} -> {m['isolation']['final_size']:.1f} "
            f"({m['final_size_reduction_percent']:.2f}% reduction)"
        )
    add("")

    add("8. Spatial Brownian-motion model with isolation strategy")
    add("-" * 70)
    spatial = state.get("spatial")
    if not spatial:
        add("  not available")
    else:
        with_iso = spatial["with_isolation"]
        without = spatial["without_isolation"]
        inhibition = spatial["inhibition"]
        add(
            f"  peak infected: {without['peak_infected']:.0f} (no isolation) -> "
            f"{with_iso['peak_infected']:.0f} (with isolation)"
        )
        add(
            f"  final epidemic size: {without['final_size']:.0f} -> {with_iso['final_size']:.0f}"
        )
        add(
            f"  isolation inhibition: peak {inhibition['peak_reduction_percent']:.2f}%, "
            f"final size {inhibition['final_size_reduction_percent']:.2f}%"
        )
    add("")

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
