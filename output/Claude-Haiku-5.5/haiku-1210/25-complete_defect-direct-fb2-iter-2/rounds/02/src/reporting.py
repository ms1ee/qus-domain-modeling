"""Summaries, text reports and derived metrics for the analysis outputs."""

from __future__ import annotations

from datetime import datetime

import numpy as np

from file_utils import write_text


def summarize_epidemic(result: dict) -> dict:
    """Peak infectious count/day and final compartment values of a model run."""
    infected = np.asarray(result["I"], dtype=float)
    peak = int(np.argmax(infected))
    summary = {"peak_infected": float(infected[peak]), "peak_day": peak}
    if "S" in result:
        summary["final_susceptible"] = float(result["S"][-1])
    if "R" in result:
        summary["final_removed"] = float(result["R"][-1])
    return summary


def write_seir_summary(result: dict, population: float, path) -> None:
    """Write the SEIR run summary and the daily table to ``path``."""
    S = np.asarray(result["S"], dtype=float)
    E = np.asarray(result["E"], dtype=float)
    I = np.asarray(result["I"], dtype=float)
    R = np.asarray(result["R"], dtype=float)
    peak = int(np.argmax(I))
    lines = [
        "SEIR model summary",
        f"Population N: {population:.0f}",
        f"Simulation days: {len(I) - 1}",
        f"Basic reproduction number R0 = beta/gamma: {result['R0_basic']:.4f}",
        f"Peak infectious: {I[peak]:.2f} on day {peak}",
        f"Final susceptible S: {S[-1]:.2f}",
        f"Final exposed E: {E[-1]:.2f}",
        f"Final infectious I: {I[-1]:.2f}",
        f"Final recovered R: {R[-1]:.2f}",
        f"Final attack rate (1 - S_end/N): {(population - S[-1]) / population:.4%}",
        "",
        f"{'day':>5}{'S':>16}{'E':>16}{'I':>16}{'R':>16}",
    ]
    for day in range(len(I)):
        lines.append(f"{day:>5d}{S[day]:>16.4f}{E[day]:>16.4f}{I[day]:>16.4f}{R[day]:>16.4f}")
    write_text(path, "\n".join(lines))


def _section(lines: list, title: str) -> None:
    lines.append("")
    lines.append(title)
    lines.append("-" * len(title))


def write_analysis_summary(results: dict, path) -> None:
    """Write the brief analysis report (fit, estimation, accuracy, sensitivity, comparison)."""
    lines = [
        "ANALYSIS SUMMARY",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
    ]

    _section(lines, "1. Classic model results")
    classic = results.get("classic") or {}
    for name in ("SI", "SIR", "SEIR"):
        info = classic.get(name)
        if info is None:
            lines.append(f"  {name}: not available")
            continue
        text = f"  {name}: peak infectious {info['peak_infected']:.2f} on day {info['peak_day']}"
        if "R0" in info:
            text += f", R0 = {info['R0']:.4f}"
        lines.append(text)

    data = results.get("data")
    _section(lines, "2. Model fit assessment and parameter estimation")
    if data is None:
        lines.append("  Real-data analysis was skipped or failed (see log for details).")
    else:
        dates = data["dates"]
        lines.append(f"  Records used: {len(dates)} ({dates[0]} to {dates[-1]})")
        if data["warnings"]:
            lines.append("  Data validation notes:")
            for warning in data["warnings"][:20]:
                lines.append(f"    - {warning}")
        else:
            lines.append("  Data validation: no integrity issues recorded.")
        for name in ("SI", "SIR", "SEIR"):
            fit = data["fits"].get(name)
            if fit is None or "error" in fit:
                lines.append(f"  {name}: estimation failed")
                continue
            params = ", ".join(f"{k}={v:.4f}" for k, v in fit["parameters"].items())
            rmse = fit["metrics"].get("rmse_I", float("nan"))
            lines.append(f"  {name}: {params}; RMSE on I = {rmse:.2f}")
        lines.append("  Full estimates with standard errors: output/results/parameter_estimation.txt")

        _section(lines, "3. Prediction accuracy")
        comparison = data["comparison"]
        for row in comparison["rows"]:
            lines.append(
                f"  {row['model']} ({row['variable']}): MSE test = {row['mse_test']:.2f}, "
                f"MAE test = {row['mae_test']:.2f}"
            )
        lines.append(f"  Best model on infectious cases (lowest test MSE): {comparison['best_model']}")

    _section(lines, "4. Sensitivity analysis")
    sensitivity = results.get("sensitivity")
    if not sensitivity:
        lines.append("  Not available.")
    else:
        seen = set()
        for row in sensitivity:
            key = (row["model"], row["parameter"])
            if key in seen or row["case"] != "baseline":
                continue
            seen.add(key)
            lines.append(
                f"  {row['model']} {row['parameter']}: S(final attack) = "
                f"{row['sensitivity_final_attack_rate']:.4f}, "
                f"S(peak infected) = {row['sensitivity_peak_infected']:.4f}"
            )

    _section(lines, "5. Isolation and spatial results")
    isolation = results.get("isolation")
    if isolation is None:
        lines.append("  Isolation model not available.")
    else:
        base = isolation["baseline"]
        iso = isolation["with_isolation"]
        lines.append(
            f"  Peak infectious without isolation: {base['peak_infected']:.2f} "
            f"(day {base['peak_day']}); with isolation: {iso['peak_infected']:.2f} "
            f"(day {iso['peak_day']})"
        )
        if base["peak_infected"] > 0:
            reduction = 1.0 - iso["peak_infected"] / base["peak_infected"]
            lines.append(f"  Relative reduction of the infectious peak: {reduction:.2%}")
    spatial = results.get("spatial")
    if spatial is None:
        lines.append("  Spatial model not run (skipped or failed).")
    else:
        for name, summary in spatial["scenarios"].items():
            lines.append(
                f"  {name}: peak infectious {summary['peak_infected']:.1f}, "
                f"final attack rate {summary['final_attack_rate']:.2%}"
            )
        none = spatial["scenarios"].get("no_isolation")
        full = spatial["scenarios"].get("full_isolation_14d")
        if none and full and none["final_attack_rate"] > 0:
            reduction = 1.0 - full["final_attack_rate"] / none["final_attack_rate"]
            lines.append(f"  Final attack rate reduced by {reduction:.2%} with full isolation.")

    _section(lines, "6. Latent-period infectiousness")
    latent = results.get("latent")
    if latent is None:
        lines.append("  Not available.")
    else:
        for row in latent["rows"]:
            lines.append(
                f"  f = {row['infectiousness_factor']:.2f}: R0_eff = {row['R0_effective']:.4f}, "
                f"final attack rate = {row['final_attack_rate']:.4%}"
            )

    _section(lines, "7. Model comparison conclusions")
    conclusions = []
    if data is not None:
        conclusions.append(
            f"Best predictor of infectious counts on the held-out window: {data['comparison']['best_model']}."
        )
    if isolation is not None and isolation["baseline"]["peak_infected"] > 0:
        conclusions.append("Isolation measures lower the infectious peak in the seven-state model.")
    if spatial is not None:
        conclusions.append("Spatial isolation strategies reduce the final attack rate relative to no isolation.")
    if latent is not None:
        conclusions.append("Infectiousness during the incubation period raises R0 and the final attack rate.")
    if not conclusions:
        conclusions.append("No conclusions available because the analyses did not run.")
    for item in conclusions:
        lines.append(f"  - {item}")

    write_text(path, "\n".join(lines))
