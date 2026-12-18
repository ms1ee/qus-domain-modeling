"""Main entry point: runs every model, the data pipeline, evaluation and writes all outputs.

Usage (from the project root):
    python src/main.py [--config config/model_config.json]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    CONFIG_FILE,
    IMAGES_DIR,
    PROCESSED_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    load_config,
    save_config,
)
from data_processing import REQUIRED_FIELDS, DataProcessor  # noqa: E402
from file_utils import write_text  # noqa: E402
from model_evaluation import (  # noqa: E402
    evaluate_models,
    latent_period_comparison,
    sensitivity_analysis,
    summarize_seir,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from plotting import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_frames,
    plot_spatial_timeseries,
)
from validation import check_dataframe_integrity, check_result_consistency  # noqa: E402

logger = logging.getLogger("epidemic")


def setup_logging(level: int = logging.INFO) -> None:
    """Configure console logging."""
    logging.basicConfig(level=level, format="%(asctime)s [%(levelname)s] %(message)s")


def ensure_output_dirs() -> None:
    """Create the output directory tree."""
    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def _log_issues(label: str, issues: List[str]) -> None:
    for issue in issues:
        logger.warning("%s consistency check: %s", label, issue)
    if not issues:
        logger.info("%s consistency check passed", label)


def run_basic_models(cfg: Dict[str, Any], report: Dict[str, List[str]]) -> None:
    """SI, SIR and SEIR simulations with plots and the SEIR summary file."""
    lines: List[str] = []

    si = SIModel(cfg["si"])
    si_res = si.run_simulation()
    _log_issues("SI", check_result_consistency(si_res, ("S", "I"), si.N, si.days + 1))
    plot_si(si_res, IMAGES_DIR / "SI_model_result.png")
    lines.append(f"SI: final infectious = {si_res['I'][-1]:.4f}, final susceptible = {si_res['S'][-1]:.4f}")

    sir = SIRModel(cfg["sir"])
    sir_res = sir.run_simulation()
    _log_issues("SIR", check_result_consistency(sir_res, ("S", "I", "R"), sir.N, sir.days + 1))
    plot_sir(sir_res, IMAGES_DIR / "SIR_model_result.png", r0=sir.basic_reproduction_number)
    lines.append(
        f"SIR: R0 = beta/gamma = {sir.basic_reproduction_number:.4f}, "
        f"peak infectious = {sir_res['I'].max():.4f}, final recovered = {sir_res['R'][-1]:.4f}"
    )

    seir = SEIRModel(cfg["seir"])
    seir_res = seir.run_simulation()
    _log_issues("SEIR", check_result_consistency(seir_res, ("S", "E", "I", "R"), seir.N, seir.days + 1))
    plot_seir(seir_res, IMAGES_DIR / "SEIR_model_result.png")
    summary = summarize_seir(seir_res)
    write_text(
        PROCESSED_DIR / "seir_summary.txt",
        [
            "SEIR model summary",
            f"Population N: {seir.N:.0f}",
            f"Simulation days: {seir.days}",
            f"Basic reproduction number R0 = beta*contact_rate/gamma: {seir_res['R0_basic']:.4f}",
            f"Peak infectious: {summary['peak_infected']:.4f} at day {summary['peak_day']:.0f}",
            f"Maximum exposed: {summary['max_exposed']:.4f}",
            f"Final recovered (epidemic size): {summary['final_size']:.4f}",
        ],
    )
    lines.append(
        f"SEIR: R0 = {seir_res['R0_basic']:.4f}, peak infectious = {summary['peak_infected']:.4f} "
        f"at day {summary['peak_day']:.0f}, final size = {summary['final_size']:.4f}"
    )
    report["basic"] = lines


def run_data_pipeline(cfg: Dict[str, Any], report: Dict[str, List[str]]) -> None:
    """Load real data, write S/E/I/R files, fit models and compare predictions."""
    est_cfg = cfg["estimation"]
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        message = f"Raw data could not be loaded from {RAW_DATA_FILE}; data-driven analysis skipped."
        logger.error(message)
        report["errors"] = report.get("errors", []) + [message]
        return

    population = float(est_cfg["hubei_population"])
    _log_issues("Raw data", check_dataframe_integrity(processor.raw_data, REQUIRED_FIELDS))
    logger.info("Data quality report: %s", processor.quality_report)
    compartments = processor.compute_compartments(population, int(est_cfg["latent_window_days"]))
    processor.save_processed(compartments, PROCESSED_DIR)

    i_obs = compartments["I"].to_numpy(dtype=float)
    r_obs = compartments["R"].to_numpy(dtype=float)
    e_obs = compartments["E"].to_numpy(dtype=float)

    estimator = ParameterEstimator(est_cfg["algorithm"], float(est_cfg["convergence_tolerance"]))
    si_fit = estimator.fit_si(i_obs, population)
    sir_fit = estimator.fit_sir(i_obs, r_obs, population)
    seir_fit = estimator.fit_seir(e_obs, i_obs, r_obs, population)
    fits = [si_fit, sir_fit, seir_fit]
    write_estimation_report(fits, RESULTS_DIR / "parameter_estimation.txt", est_cfg["algorithm"],
                            float(est_cfg["convergence_tolerance"]))

    predictions = {
        "SI": si_fit.predictions["I"],
        "SIR": sir_fit.predictions["I"],
        "SEIR": seir_fit.predictions["I"],
    }
    evaluations = evaluate_models(i_obs, predictions)
    write_model_comparison(evaluations, "active infectious cases I (Hubei)", i_obs.size,
                           RESULTS_DIR / "model_comparison.txt")

    report["fit"] = [
        f"{fit.model_name}: RMSE = {fit.rmse:.6g}, converged = {fit.converged}, observations = {fit.observations}"
        for fit in fits
    ]
    report["parameters"] = [
        f"{fit.model_name}: " + ", ".join(
            f"{est.parameter_name} = {est.fitted_value:.6g} (error {est.estimation_error:.3g})"
            for est in fit.estimates
        )
        for fit in fits
    ]
    report["accuracy"] = [
        f"{ev.model_name}: MSE = {ev.mean_squared_error:.6g}, MAE = {ev.mean_absolute_error:.6g}"
        for ev in evaluations
    ]
    report["comparison"] = [f"Best prediction of active infectious cases by MSE: {evaluations[0].model_name}"]


def run_isolation_model(cfg: Dict[str, Any], report: Dict[str, List[str]]) -> None:
    """Seven-compartment isolation model with and without isolation measures."""
    iso_cfg = cfg["isolation_seir"]
    isolation = IsolationSEIRModel(iso_cfg)
    isolation.solve_ode()
    iso_arrays = {k: getattr(isolation, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    _log_issues("Isolation SEIR", check_result_consistency(iso_arrays, tuple(iso_arrays), isolation.N,
                                                          isolation.days + 1))

    baseline_cfg = dict(iso_cfg)
    baseline_cfg.update({"q": 0.0, "alpha": 0.0})
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    plot_isolation_comparison(
        isolation.time,
        {"I": baseline.I, "H": baseline.H},
        {"I": isolation.I, "Sq": isolation.Sq, "Eq": isolation.Eq, "H": isolation.H},
        IMAGES_DIR / "isolation_comparison.png",
    )
    peak_base = float(np.max(baseline.I))
    peak_iso = float(np.max(isolation.I))
    reduction = 100.0 * (peak_base - peak_iso) / max(peak_base, 1e-12)
    ever_base = float(baseline.N - baseline.S[-1])
    ever_iso = float(isolation.N - isolation.S[-1] - isolation.Sq[-1])
    report["isolation"] = [
        f"Peak infectious without isolation: {peak_base:.4f}",
        f"Peak infectious with isolation: {peak_iso:.4f}",
        f"Peak reduction due to isolation: {reduction:.2f}%",
        f"Ever-infected without isolation: {ever_base:.4f}",
        f"Ever-infected with isolation: {ever_iso:.4f}",
        f"Maximum hospitalised with isolation: {float(np.max(isolation.H)):.4f}",
    ]


def run_spatial_model(cfg: Dict[str, Any], report: Dict[str, List[str]]) -> None:
    """Spatial Brownian SEIR runs for each isolation strategy."""
    base = dict(cfg["spatial"])
    strategies = cfg["spatial_strategies"]
    main_name = cfg.get("spatial_main_strategy", "prd_strategy")
    if main_name not in strategies:
        raise ValueError(f"spatial_main_strategy {main_name!r} is not defined in spatial_strategies")

    outcomes: Dict[str, Dict[str, float]] = {}
    main_series = None
    main_snapshots: List[Dict[str, Any]] = []
    main_grid = int(base["grid_size"])
    for name, strategy in strategies.items():
        model = SpatialBrownianModel({**base, **strategy})
        series = model.run_simulation()
        peak_idx = int(np.argmax(series["I"]))
        outcomes[name] = {
            "peak": float(series["I"][peak_idx]),
            "peak_day": float(series["time"][peak_idx]),
            "ever_infected": float(model.N - series["S"][-1]),
            "final_recovered": float(series["R"][-1]),
            "max_isolated": float(np.max(series["isolated"])),
        }
        if name == main_name:
            main_series = series
            main_snapshots = model.snapshots
            main_grid = model.grid_size

    plot_spatial_timeseries(main_series, IMAGES_DIR / "spatial_brownian_timeseries.png")
    plot_spatial_frames(main_snapshots, main_grid, SPATIAL_FRAMES_DIR)

    baseline = outcomes.get("no_isolation")
    lines = ["Spatial isolation strategy comparison", ""]
    for name, out in outcomes.items():
        line = (
            f"{name}: peak infectious = {out['peak']:.1f} (day {out['peak_day']:.0f}), "
            f"ever infected = {out['ever_infected']:.1f}, final recovered = {out['final_recovered']:.1f}, "
            f"max isolated = {out['max_isolated']:.0f}"
        )
        if baseline is not None and name != "no_isolation":
            red = 100.0 * (baseline["peak"] - out["peak"]) / max(baseline["peak"], 1e-12)
            line += f", peak reduction vs no isolation = {red:.2f}%"
        lines.append(line)
    write_text(RESULTS_DIR / "spatial_isolation_comparison.txt", lines)
    report["spatial"] = lines[2:]


def run_model_evaluation(cfg: Dict[str, Any], report: Dict[str, List[str]]) -> None:
    """Sensitivity analysis and latent-period comparison (SEIR)."""
    seir_cfg = cfg["seir"]
    sens = sensitivity_analysis(
        seir_cfg,
        float(cfg["sensitivity"]["perturbation"]),
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    ranking = sens.groupby("parameter")["impact_score"].mean().sort_values(ascending=False)
    report["sensitivity"] = [f"{param}: mean impact score = {score:.4f}" for param, score in ranking.items()]

    latent = latent_period_comparison(
        seir_cfg,
        float(cfg["latent_period"]["infectivity_with_latent"]),
        RESULTS_DIR / "latent_period_comparison.txt",
    )
    without = latent["without_latent"]
    with_latent = latent["with_latent"]
    report["latent"] = [
        f"Without latent infectiousness: peak = {without['peak_infected']:.4f}, final size = {without['final_size']:.4f}",
        f"With latent infectiousness: peak = {with_latent['peak_infected']:.4f}, final size = {with_latent['final_size']:.4f}",
    ]


def write_analysis_summary(report: Dict[str, List[str]]) -> Path:
    """Write the consolidated analysis report to output/reports/analysis_summary.txt."""
    sections = [
        ("Model fit assessment", report.get("fit", [])),
        ("Parameter estimation results", report.get("parameters", [])),
        ("Prediction accuracy analysis", report.get("accuracy", [])),
        ("Model comparison conclusions", report.get("comparison", [])),
        ("Sensitivity analysis results", report.get("sensitivity", [])),
        ("Basic model results", report.get("basic", [])),
        ("Isolation mechanism results", report.get("isolation", [])),
        ("Spatial transmission results", report.get("spatial", [])),
        ("Latent-period infectiousness", report.get("latent", [])),
        ("Errors and warnings", report.get("errors", [])),
    ]
    lines = ["Analysis summary: infectious disease dynamics (Markov chains and Brownian motion)", ""]
    for title, items in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(items if items else ["(no results)"])
        lines.append("")
    return write_text(REPORTS_DIR / "analysis_summary.txt", lines)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the full program. Returns 0 on success, 1 if any stage failed."""
    parser = argparse.ArgumentParser(description="Infectious disease model suite")
    parser.add_argument("--config", type=Path, default=CONFIG_FILE, help="JSON configuration file")
    args = parser.parse_args(argv)

    setup_logging()
    ensure_output_dirs()
    cfg = load_config(args.config)
    if not Path(args.config).exists():
        save_config(cfg, args.config)
        logger.info("Default configuration written to %s", args.config)

    stages: List[tuple] = [
        ("basic models", run_basic_models),
        ("data pipeline", run_data_pipeline),
        ("isolation model", run_isolation_model),
        ("spatial model", run_spatial_model),
        ("model evaluation", run_model_evaluation),
    ]
    report: Dict[str, List[str]] = {}
    failures = 0
    for name, stage in stages:
        start = time.perf_counter()
        try:
            stage(cfg, report)
            logger.info("Stage '%s' finished in %.2f s", name, time.perf_counter() - start)
        except Exception as exc:  # keep running remaining stages; report the failure
            failures += 1
            logger.exception("Stage '%s' failed: %s", name, exc)
            report.setdefault("errors", []).append(f"{name} failed: {exc}")

    summary_path = write_analysis_summary(report)
    logger.info("Analysis summary written to %s", summary_path)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
