"""Main entry point.

Runs the classic SI/SIR/SEIR models, the real-data pipeline and parameter
estimation, the isolation SEIR model, the spatial Brownian model, the model
evaluation studies, and writes every output file described in the PRD.

Usage (from the project root):
    python src/main.py [--skip-spatial] [--skip-data] [--frame-interval N]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

import config as project
from data_management import (
    check_result_consistency,
    load_or_create_config,
    save_csv,
    write_text_lines,
)
from data_processing import DataProcessor
from model_evaluation import (
    ISOLATION_STRATEGIES,
    compare_isolation_measures,
    compare_predictions,
    latent_period_comparison,
    persistence_predictions,
    run_sensitivity_analysis,
    run_spatial_strategies,
    seir_predictions,
    sir_predictions,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.si_model import SIModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from report import assess_fit, write_analysis_summary
from visualization import (
    plot_isolation_comparison,
    plot_model_fit,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

logger = logging.getLogger("epidemic")


def setup_logging(verbose: bool) -> None:
    """Configure console logging."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def run_classic_models(summary: Dict[str, List[str]]) -> None:
    """Run SI, SIR and SEIR models and write their figures and summaries."""
    prd = project.PRD_PARAMETERS

    si = SIModel(prd["si"])
    si_result = si.run_simulation()
    plot_si_model(si_result, project.IMAGES_DIR / "SI_model_result.png")
    summary["Classic models"] = [f"SI model: final infectious = {si_result['I'][-1]:.2f} after {si.days} days"]

    sir = SIRModel(prd["sir"])
    sir_result = sir.run_simulation()
    plot_sir_model(sir_result, project.IMAGES_DIR / "SIR_model_result.png")
    summary["Classic models"].append(
        f"SIR model: R0 = beta/gamma = {sir.basic_reproduction_number:.3f}; "
        f"final infectious = {sir_result['I'][-1]:.4f}; final recovered = {sir_result['R'][-1]:.2f}"
    )
    issues = check_result_consistency(sir_result, sir.N, ("S", "I", "R"))
    summary["Classic models"].append(f"SIR consistency issues: {issues or 'none'}")

    seir = SEIRModel(prd["seir"])
    seir_result = seir.run_simulation()
    plot_seir_model(seir_result, project.IMAGES_DIR / "SEIR_model_result.png")
    peak_day = int(np.argmax(seir_result["I"]))
    lines = [
        f"population N: {seir.N}",
        f"beta = {seir.beta}, sigma = {seir.sigma}, gamma = {seir.gamma}, r = {seir.r}",
        f"basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"peak infectious: {seir_result['I'].max():.2f} on day {peak_day}",
        f"final recovered: {seir_result['R'][-1]:.2f}",
        f"final attack size: {seir_result['R'][-1] / seir.N:.4f}",
        f"consistency issues: {check_result_consistency(seir_result, seir.N, ('S', 'E', 'I', 'R')) or 'none'}",
    ]
    write_text_lines(lines, project.PROCESSED_DATA_DIR / "seir_summary.txt")
    summary["Classic models"].append(f"SEIR model: R0 = {seir_result['R0_basic']:.3f}, peak I = {seir_result['I'].max():.2f}")


def demonstrate_sir_validation() -> None:
    """Show the SIR validation and edge-case handling; results go to the reports folder."""
    cases = {
        "negative beta": {"beta": -0.05},
        "gamma = 0 (SIR reduces to SI)": {"gamma": 0.0},
        "abnormal initial conditions": {"S0": 5000},
        "incorrect time step": {"dt": 2.0},
        "abnormal population": {"N": 0},
    }
    log_lines = ["SIR parameter validation log", ""]
    for label, override in cases.items():
        try:
            model = SIRModel(override)
            result = model.run_simulation()
            log_lines.append(f"[{label}] accepted; R0 = {model.basic_reproduction_number}; "
                             f"final I = {result['I'][-1]:.4f}")
        except ValueError as exc:
            log_lines.append(f"[{label}] rejected: {exc}")
    write_text_lines(log_lines, project.REPORTS_DIR / "sir_validation_log.txt")


def run_isolation(summary: Dict[str, List[str]]) -> None:
    """Run the isolation SEIR comparison and write isolation_comparison.png."""
    comparison = compare_isolation_measures(project.PRD_PARAMETERS["isolation_seir"])
    plot_isolation_comparison(comparison["baseline"], comparison["isolated"],
                              project.IMAGES_DIR / "isolation_comparison.png")
    s = comparison["summary"]
    summary["Isolation measures"] = [
        f"peak infectious without isolation: {s['peak_infectious_baseline']:.2f} (day {s['peak_day_baseline']})",
        f"peak infectious with isolation:    {s['peak_infectious_isolated']:.2f} (day {s['peak_day_isolated']})",
        f"peak reduction: {s['peak_reduction_percent']:.2f}%",
        f"cumulative infected without / with isolation: "
        f"{s['cumulative_infected_baseline']:.1f} / {s['cumulative_infected_isolated']:.1f}",
    ]


def run_spatial(frame_interval: int, summary: Dict[str, List[str]]) -> None:
    """Run the spatial Brownian model, its figures, and the isolation strategy study."""
    spatial_cfg = project.PRD_PARAMETERS["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(frame_interval=frame_interval)
    plot_spatial_timeseries(result, project.IMAGES_DIR / "spatial_brownian_timeseries.png")
    plot_spatial_frames(model.frames, project.SPATIAL_FRAMES_DIR, float(model.grid_size))
    peak = float(result["I"].max())
    total = float(model.num_individuals - result["S"][-1])
    lines = [
        f"individuals: {model.num_individuals} on a {model.grid_size}x{model.grid_size} grid",
        f"sigma = {model.sigma}, beta = {model.beta}, distance threshold = {model.transmission_distance}",
        f"frames saved: {len(model.frames)} (every {frame_interval} days)",
        f"peak infectious: {peak:.1f} on day {int(np.argmax(result['I']))}",
        f"total ever infected: {total:.0f}",
        f"runtime: {model.runtime_seconds:.2f} s",
    ]
    summary["Spatial Brownian model"] = lines
    strategies = run_spatial_strategies(spatial_cfg, ISOLATION_STRATEGIES)
    summary["Spatial Brownian model"].append("isolation strategy comparison:")
    for name, values in strategies.items():
        summary["Spatial Brownian model"].append(
            f"  {name:<26} peak I = {values['peak_infectious']:.1f}, "
            f"total infected = {values['total_infected']:.0f}, max isolated = {values['max_isolated']:.0f}"
        )


def run_data_pipeline(summary: Dict[str, List[str]]):
    """Load the Hubei data, produce processed files, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(project.RAW_DATA_FILE):
        logger.error("data file could not be loaded; data-driven steps are skipped")
        summary["Data and estimation"] = ["data file could not be loaded"]
        return None
    processor.export_raw_csv(project.PROCESSED_DATA_DIR / "raw_data.csv")
    processor.write_mapping_log(project.PROCESSED_DATA_DIR / "column_mapping_log.txt")

    est_cfg = project.PRD_PARAMETERS["estimation"]
    population = float(est_cfg["population"])
    compartments = processor.build_compartments(population, int(est_cfg["incubation_days"]))
    processor.export_text_series(project.PROCESSED_DATA_DIR)

    estimator = ParameterEstimator(est_cfg["algorithm"], int(est_cfg["max_iterations"]))
    results = estimator.estimate_all(compartments, population)
    write_estimation_report(
        project.RESULTS_DIR / "parameter_estimation.txt", results, population,
        processor.source_path or str(project.RAW_DATA_FILE), len(compartments),
        float(project.PRD_PARAMETERS["seir"]["r"]),
    )

    first = compartments.iloc[0]
    s0, e0, i0, r0 = float(first["S"]), float(first["E"]), float(first["I"]), float(first["R"])
    observed = compartments["I"].to_numpy(dtype=float)
    n_points = len(observed)
    predictions = {
        "SIR (fitted)": sir_predictions(results["SIR"], population, (s0, i0, r0), n_points),
        "SEIR (fitted)": seir_predictions(results["SEIR"], population, (s0, e0, i0, r0), n_points),
        "persistence baseline": persistence_predictions(observed),
    }
    comparisons = compare_predictions(observed, predictions)
    write_model_comparison(project.RESULTS_DIR / "model_comparison.txt", comparisons, population,
                           n_points, processor.source_path or str(project.RAW_DATA_FILE))
    plot_model_fit(np.arange(n_points), observed, predictions, project.IMAGES_DIR / "model_fit.png")

    scale = max(float(np.max(observed)), 1.0)
    summary["Data and estimation"] = [
        f"mapping accuracy: {processor.mapping_accuracy:.0%}; rows: {len(compartments)}",
        f"integrity issues: {processor.integrity_issues or 'none'}",
    ]
    for name, res in results.items():
        nrmse_i = res.rmse_infectious / scale
        summary["Data and estimation"].append(
            f"{name}: beta = {res.fitted_beta:.5f}, gamma = {res.fitted_gamma:.5f}"
            + (f", sigma = {res.fitted_sigma:.5f}" if name == "SEIR" else "")
            + f"; normalized RMSE = {res.estimation_error:.4f}; fit: {assess_fit(res.estimation_error)}; "
              f"RMSE(I)/max(I) = {nrmse_i:.4f}"
        )
    summary["Prediction accuracy"] = [
        f"{e.model:<22} MSE = {e.mse:.4f}  MAE = {e.mae:.4f}" for e in comparisons
    ]
    summary["Model comparison conclusions"] = [
        f"most accurate model by MSE: {comparisons[0].model}" if comparisons else "no comparison",
    ]
    return compartments


def run_sensitivity_and_latent(summary: Dict[str, List[str]]) -> None:
    """Sensitivity analysis and latent-period infectiousness comparison."""
    table = run_sensitivity_analysis(project.PRD_PARAMETERS["seir"])
    save_csv(table, project.RESULTS_DIR / "sensitivity_analysis.csv")
    write_sensitivity_summary(project.RESULTS_DIR / "sensitivity_analysis_summary.txt", table)
    summary["Sensitivity analysis"] = [
        f"rows written: {len(table)}; see results/sensitivity_analysis_summary.txt"
    ]
    perturbed = table[table["parameter"] != "baseline"]
    if not perturbed.empty:
        ranked = perturbed.assign(a=perturbed["normalized_sensitivity_peak"].abs()) \
            .groupby("parameter")["a"].mean().sort_values(ascending=False)
        summary["Sensitivity analysis"].append(
            "ranking by |normalized sensitivity| of peak infectiousness: "
            + ", ".join(f"{k} ({v:.3f})" for k, v in ranked.items())
        )

    latent = latent_period_comparison(project.PRD_PARAMETERS["seir"])
    write_latent_period_comparison(project.RESULTS_DIR / "latent_period_comparison.txt", latent)
    summary["Latent period"] = [
        f"peak infectious without latent infectiousness: {latent.peak_infectious_without_latent:.2f}",
        f"peak infectious with latent infectiousness:    {latent.peak_infectious_with_latent:.2f}",
    ]


def write_report(summary: Dict[str, List[str]]) -> None:
    """Write output/reports/analysis_summary.txt."""
    sections = list(summary.items())
    write_analysis_summary(
        project.REPORTS_DIR / "analysis_summary.txt",
        "Analysis summary: Markov chain and Brownian motion infectious disease models",
        sections,
    )


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the epidemic modelling pipeline.")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial Brownian model")
    parser.add_argument("--skip-data", action="store_true", help="skip the real-data pipeline")
    parser.add_argument("--frame-interval", type=int, default=10,
                        help="days between saved spatial animation frames (default 10)")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    setup_logging(args.verbose)
    project.ensure_output_dirs()
    load_or_create_config(project.CONFIG_FILE, project.PRD_PARAMETERS)
    summary: Dict[str, List[str]] = {}

    steps: List[Tuple[str, callable]] = [
        ("classic models", lambda: run_classic_models(summary)),
        ("SIR validation demonstration", demonstrate_sir_validation),
        ("isolation SEIR", lambda: run_isolation(summary)),
        ("sensitivity and latent period", lambda: run_sensitivity_and_latent(summary)),
    ]
    if not args.skip_data:
        steps.append(("data pipeline", lambda: run_data_pipeline(summary)))
    if not args.skip_spatial:
        steps.append(("spatial model", lambda: run_spatial(args.frame_interval, summary)))

    failures = []
    for name, step in steps:
        try:
            logger.info("running %s", name)
            step()
        except Exception as exc:  # keep going so that other outputs are still produced
            logger.exception("step '%s' failed: %s", name, exc)
            failures.append(f"{name}: {exc}")

    summary["Run status"] = failures or ["all steps completed"]
    write_report(summary)
    logger.info("outputs written to %s", project.OUTPUT_DIR)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
