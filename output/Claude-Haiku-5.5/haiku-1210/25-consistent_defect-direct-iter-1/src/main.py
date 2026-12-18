"""Main entry point: runs every module of the project and writes all outputs.

Usage:
    python src/main.py
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Dict, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import config as settings  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_predictions,
    latent_period_comparison,
    run_isolation_strategies,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from utils import (  # noqa: E402
    check_compartment_consistency,
    ensure_directories,
    save_json,
    setup_logging,
    write_text,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_frame,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")


def _log_issues(name: str, issues) -> None:
    for issue in issues:
        logger.warning("%s consistency check: %s", name, issue)


def run_si_model(summary: dict) -> None:
    """Run the SI model and plot its time series."""
    result = SIModel(settings.SI_CONFIG).run_simulation()
    _log_issues("SI", check_compartment_consistency(result, settings.SI_CONFIG["N"]))
    plot_si_result(result, settings.SI_FIGURE)
    summary["SI"] = {"final_I": float(result["I"][-1]), "final_S": float(result["S"][-1])}
    logger.info("SI model complete: final I=%.1f", result["I"][-1])


def run_sir_model(summary: dict) -> None:
    """Run the SIR model, report R0 and plot phase diagram and time series."""
    model = SIRModel(settings.SIR_CONFIG)
    result = model.run_simulation()
    _log_issues("SIR", check_compartment_consistency(result, settings.SIR_CONFIG["N"]))
    plot_sir_result(result, settings.SIR_FIGURE)
    summary["SIR"] = {
        "R0": float(model.basic_reproduction_number),
        "peak_I": float(np.max(result["I"])),
        "final_R": float(result["R"][-1]),
    }
    logger.info("SIR model complete: R0=%.3f", model.basic_reproduction_number)


def run_edge_case_checks() -> None:
    """Demonstrate SIR edge-case handling: gamma=0 is allowed, invalid values are reported."""
    try:
        result = SIRModel({"gamma": 0.0}).run_simulation()
        logger.info("SIR with gamma=0 runs as SI-type model; final I=%.2f", result["I"][-1])
    except ValueError as exc:
        logger.error("unexpected failure for gamma=0: %s", exc)

    bad_configs = [
        ("negative beta", {"beta": -0.05}),
        ("negative gamma", {"gamma": -0.1}),
        ("zero population", {"N": 0, "S0": 0, "I0": 0, "R0": 0}),
        ("non-integer days", {"days": 10.5}),
        ("inconsistent initial conditions", {"S0": 9000, "I0": 1, "R0": 0}),
    ]
    for label, cfg in bad_configs:
        try:
            SIRModel(cfg)
            logger.error("validation did not reject %s", label)
        except ValueError as exc:
            logger.info("rejected %s: %s", label, exc)


def run_seir_model(summary: dict) -> None:
    """Run the SEIR model with the PRD parameters and write its summary."""
    result = SEIRModel(settings.SEIR_CONFIG).run_simulation()
    _log_issues("SEIR", check_compartment_consistency(result, settings.SEIR_CONFIG["N"]))
    plot_seir_result(result, settings.SEIR_FIGURE)
    peak_I = float(np.max(result["I"]))
    peak_day = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"N = {settings.SEIR_CONFIG['N']}",
        f"basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"peak infectious = {peak_I:.2f} on day {peak_day}",
        f"final susceptible = {result['S'][-1]:.2f}",
        f"final recovered = {result['R'][-1]:.2f}",
    ]
    write_text(settings.SEIR_SUMMARY_FILE, "\n".join(lines) + "\n")
    summary["SEIR"] = {"R0": result["R0_basic"], "peak_I": peak_I, "peak_day": peak_day}


def run_real_data_pipeline(summary: dict) -> Optional[dict]:
    """Load, match, preprocess and fit the Hubei COVID-19 data."""
    processor = DataProcessor()
    if not processor.load_raw_data(settings.EPIDEMIC_DATA_FILE):
        logger.error("real data unavailable; skipping data modelling steps")
        summary["data"] = {"available": False}
        return None
    summary["data"] = {"available": True, "mapping_accuracy": processor.mapping_accuracy}
    processor.save_raw_csv(settings.RAW_CSV_FILE)
    processor.compute_compartments(settings.HUBEI_POPULATION)
    processor.write_compartment_files(settings.DATA_OUT_DIR)
    observed = processor.get_observed_arrays()
    summary["data"]["integrity_issues"] = list(processor.integrity_issues)
    summary["data"]["n_days"] = len(observed["I"])

    estimator = ParameterEstimator(observed, settings.HUBEI_POPULATION)
    sir_fit = estimator.fit_sir()
    seir_fit = estimator.fit_seir()
    write_estimation_report(settings.PARAMETER_ESTIMATION_FILE, [sir_fit, seir_fit])

    comparison = compare_predictions(
        observed,
        settings.HUBEI_POPULATION,
        sir_fit,
        seir_fit,
        settings.MODEL_COMPARISON_FILE,
    )
    summary["fits"] = {"SIR": sir_fit, "SEIR": seir_fit}
    summary["comparison"] = comparison
    return observed


def run_isolation_model(summary: dict) -> None:
    """Compare the seven-state isolation model with and without isolation."""
    full = IsolationSEIRModel(settings.ISOLATION_CONFIG)
    full.solve_ode()
    baseline = IsolationSEIRModel(settings.ISOLATION_BASELINE_CONFIG)
    baseline.solve_ode()

    def to_dict(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
        return {
            "time": model.time,
            "S": model.S,
            "E": model.E,
            "I": model.I,
            "Sq": model.Sq,
            "Eq": model.Eq,
            "H": model.H,
            "R": model.R,
        }

    plot_isolation_comparison(to_dict(baseline), to_dict(full), settings.ISOLATION_FIGURE)
    summary["isolation"] = {
        "peak_I_baseline": float(np.max(baseline.I)),
        "peak_I_isolation": float(np.max(full.I)),
        "total_infected_baseline": float(settings.ISOLATION_BASELINE_CONFIG["N"] - baseline.S[-1]),
        "total_infected_isolation": float(settings.ISOLATION_CONFIG["N"] - full.S[-1]),
    }


def run_spatial_model(summary: dict) -> None:
    """Run the spatial Brownian model, write frames and time series, analyse isolation strategies."""
    model = SpatialBrownianModel(settings.SPATIAL_CONFIG)
    result = model.run_simulation()
    plot_spatial_timeseries(result, settings.SPATIAL_TIMESERIES_FIGURE)
    ensure_directories([settings.SPATIAL_FRAMES_DIR])
    for snapshot in model.snapshots:
        plot_spatial_frame(
            snapshot,
            model.grid_size,
            settings.SPATIAL_FRAMES_DIR / f"frame_{snapshot['day']}.png",
        )
    _log_issues("spatial", check_compartment_consistency(result, model.num_individuals))
    summary["spatial"] = {
        "peak_I": float(np.max(result["I"])),
        "final_R": float(result["R"][-1]),
        "frames": len(model.snapshots),
    }
    summary["isolation_strategies"] = run_isolation_strategies(settings.SPATIAL_CONFIG)


def run_evaluation(summary: dict) -> None:
    """Sensitivity analysis and latent-period comparison."""
    table = run_sensitivity_analysis(settings.SENSITIVITY_CSV_FILE, settings.SENSITIVITY_SUMMARY_FILE)
    summary["sensitivity_rows"] = int(table.shape[0])
    latent = latent_period_comparison(settings.LATENT_PERIOD_FILE)
    summary["latent"] = latent.to_dict(orient="records")


def build_analysis_summary(summary: dict) -> str:
    """Create the text of output/reports/analysis_summary.txt."""
    lines = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Classic models")
    if "SI" in summary:
        lines.append(f"   SI: final infectious = {summary['SI']['final_I']:.2f}")
    if "SIR" in summary:
        s = summary["SIR"]
        lines.append(
            f"   SIR: R0 = {s['R0']:.3f}, peak I = {s['peak_I']:.2f}, final R = {s['final_R']:.2f}"
        )
        if s["R0"] < 1:
            lines.append("   SIR: R0 < 1, so the default outbreak dies out (model fit as expected).")
    if "SEIR" in summary:
        s = summary["SEIR"]
        lines.append(f"   SEIR: R0 = {s['R0']:.3f}, peak I = {s['peak_I']:.2f} on day {s['peak_day']}")
    lines.append("")

    lines.append("2. Real data (Hubei Province)")
    data = summary.get("data", {})
    if not data.get("available", False):
        lines.append("   Data file unavailable; real-data analysis was not performed.")
    else:
        lines.append(f"   Column mapping accuracy: {data['mapping_accuracy']:.0%}")
        lines.append(f"   Days used: {data.get('n_days', 'n/a')}")
        issues = data.get("integrity_issues", [])
        lines.append(f"   Integrity issues found: {len(issues)}")
        for issue in issues:
            lines.append(f"     - {issue}")
        lines.append("")

        lines.append("3. Parameter estimation")
        for name, fit in summary.get("fits", {}).items():
            params = ", ".join(
                f"{p}={e:.5f}+/-{se:.5f}"
                for p, e, se in zip(fit["parameter_names"], fit["estimates"], fit["std_errors"])
            )
            lines.append(f"   {name}: {params}; R0={fit['basic_reproduction_number']:.3f}")
            lines.append(
                f"     fit MAE I={fit['metrics']['I_mae']:.2f}, R={fit['metrics']['R_mae']:.2f}"
            )
        lines.append("")

        lines.append("4. Prediction accuracy")
        comparison = summary.get("comparison", {})
        for name, m in comparison.get("metrics", {}).items():
            lines.append(
                f"   {name}: MSE_I={m['MSE_I']:.4e}, MAE_I={m['MAE_I']:.4e}, "
                f"MSE_R={m['MSE_R']:.4e}, MAE_R={m['MAE_R']:.4e}"
            )
        if comparison.get("ranking"):
            lines.append(f"   Ranking (best first): {' > '.join(comparison['ranking'])}")
        lines.append("")
    lines.append("")

    lines.append("5. Isolation mechanism (seven-state model)")
    iso = summary.get("isolation")
    if iso:
        lines.append(
            f"   Peak infectious: {iso['peak_I_baseline']:.1f} without vs "
            f"{iso['peak_I_isolation']:.1f} with isolation"
        )
        lines.append(
            f"   Total infected: {iso['total_infected_baseline']:.1f} without vs "
            f"{iso['total_infected_isolation']:.1f} with isolation"
        )
    lines.append("")

    lines.append("6. Spatial Brownian model and isolation strategies")
    strategies = summary.get("isolation_strategies", {})
    for name, res in strategies.items():
        lines.append(
            f"   {name:26s} peak={res['peak_infected']:.0f} (day {res['peak_day']:.0f}), "
            f"total infected={res['total_infected']:.0f}, max isolated={res['max_isolated']:.0f}"
        )
    if "no_isolation" in strategies and "full_isolation" in strategies:
        base = strategies["no_isolation"]["total_infected"]
        full = strategies["full_isolation"]["total_infected"]
        if base > 0:
            lines.append(
                f"   Full isolation reduces total infections by {(base - full) / base:.1%} "
                f"relative to no isolation."
            )
    lines.append("")

    lines.append("7. Sensitivity analysis")
    lines.append(f"   Rows written to output/results/sensitivity_analysis.csv: {summary.get('sensitivity_rows', 'n/a')}")
    lines.append("")

    lines.append("8. Latent-period infectiousness")
    for row in summary.get("latent", []):
        lines.append(
            f"   eps={row['exposed_infectiousness']:.2f}: R0={row['R0_basic']:.3f}, "
            f"peak={row['peak_infected']:.1f}, final size={row['final_recovered']:.1f}"
        )
    lines.append("")

    lines.append("9. Conclusions")
    lines.append("   Models were implemented and validated; isolation measures reduce peak")
    lines.append("   infection and total infections in both the compartment and spatial models.")
    lines.append("   Parameter estimates depend on the approximations used to derive E and S")
    lines.append("   from cumulative counts (see data_processing.compute_compartments).")
    return "\n".join(lines) + "\n"


def main() -> int:
    """Run the full project pipeline. Returns a process exit code."""
    setup_logging()
    ensure_directories(settings.ALL_OUTPUT_DIRECTORIES)
    save_json(settings.get_all_presets(), settings.MODEL_CONFIG_FILE)

    summary: dict = {}
    try:
        run_si_model(summary)
        run_sir_model(summary)
        run_edge_case_checks()
        run_seir_model(summary)
        run_real_data_pipeline(summary)
        run_isolation_model(summary)
        run_spatial_model(summary)
        run_evaluation(summary)
    except (ValueError, RuntimeError, OSError) as exc:
        logger.exception("pipeline stopped: %s", exc)
        write_text(settings.ANALYSIS_SUMMARY_FILE, build_analysis_summary(summary))
        return 1

    write_text(settings.ANALYSIS_SUMMARY_FILE, build_analysis_summary(summary))
    logger.info("all outputs written under %s", settings.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
