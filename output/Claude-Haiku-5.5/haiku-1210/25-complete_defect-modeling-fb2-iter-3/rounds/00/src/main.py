"""Command-line entry point: runs every model, data analysis and output step of the project."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from config import (FRAMES_DIR, IMAGES_DIR, PROCESSED_DIR, RAW_DATA_FILE,
                    REPORTS_DIR, RESULTS_DIR, ensure_directories, load_parameters)
from data_processing import DataProcessor
from model_evaluation import (build_fitted_predictions, compare_latent_infectiousness,
                              evaluate_predictions, write_model_comparison)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel
from parameter_estimation import (ParameterEstimator, build_seir_config,
                                  write_estimation_report)
from report import epidemic_metrics, write_analysis_summary, write_lines, write_seir_summary
from sensitivity import run_sensitivity_analysis
from visualization import (plot_fit_comparison, plot_isolation_comparison,
                           plot_si_result, plot_sir_result, plot_seir_result,
                           plot_spatial_frames, plot_spatial_timeseries)

logger = logging.getLogger("main")

Context = Dict[str, Any]


def _seir_base_config(params: Dict[str, Any], ctx: Context) -> Dict[str, Any]:
    """Use the SEIR parameters fitted to the real data when available, else the PRD values."""
    estimates = ctx.get("estimates") or {}
    observed = ctx.get("observed")
    if "SEIR" in estimates and observed is not None:
        return build_seir_config(estimates["SEIR"], params["data"]["population"],
                                 observed, params["seir"]["days"])
    logger.warning("no fitted SEIR parameters; using PRD values for the analyses")
    return dict(params["seir"])


def run_classic_models(params: Dict[str, Any], ctx: Context) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")

    seir_params = params["seir"]
    seir_model = SEIRModel(seir_params)
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, PROCESSED_DIR / "seir_summary.txt",
                       seir_params["beta"], seir_params["sigma"], seir_params["gamma"],
                       seir_model.N)

    sir_metrics = epidemic_metrics(sir_result["I"], sir_result["S"], sir_model.N)
    ctx["sections"].append(("Classic model simulations", [
        f"SI: final infectious = {si_result['I'][-1]:.2f} after {si_model.simulation_days} days",
        f"SIR: basic reproduction number R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}",
        f"SIR: peak infectious = {sir_metrics['peak_infectious']:.2f} "
        f"on day {sir_metrics['peak_day']:.0f}",
        f"SEIR: basic reproduction number R0 = {seir_result['R0_basic']:.3f}",
        f"SEIR: final recovered = {seir_result['R'][-1]:.2f}",
    ]))


def run_data_pipeline(params: Dict[str, Any], ctx: Context) -> None:
    """Load the Hubei data, derive S, E, I, R and store the standardised files."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        raise RuntimeError(f"could not load raw data from {RAW_DATA_FILE}")
    processor.compute_compartments(params["data"]["population"], params["data"]["latent_days"])
    processor.save_processed(PROCESSED_DIR)
    ctx["observed"] = processor.to_observed_arrays()
    ctx["data_rows"] = len(processor.raw_data)
    ctx["sections"].append(("Data preprocessing", [
        f"Rows loaded: {len(processor.raw_data)}",
        f"Integrity issues: {len(processor.issues)}",
        *[f"  - {issue}" for issue in processor.issues],
        f"Processed files written to {PROCESSED_DIR}",
    ]))


def run_parameter_estimation(params: Dict[str, Any], ctx: Context) -> None:
    """Fit SIR and SEIR parameters to the observed data."""
    observed = ctx.get("observed")
    if observed is None:
        logger.warning("parameter estimation skipped: no observed data")
        return
    estimator = ParameterEstimator(params["data"]["population"], observed)
    results = estimator.estimate_all()
    write_estimation_report(results, RESULTS_DIR / "parameter_estimation.txt")
    ctx["estimates"] = results
    body = []
    for name, result in results.items():
        values = ", ".join(f"{e.parameter_name}={e.value:.4f}+/-{e.error:.4f}"
                           for e in result.estimates)
        body.append(f"{name}: {values}; R0={result.basic_reproduction_number:.3f}; "
                    f"RMSE(I)={result.rmse:.1f}; converged={result.converged}")
    ctx["sections"].append(("Parameter estimation", body))


def run_model_comparison(params: Dict[str, Any], ctx: Context) -> None:
    """Compare prediction accuracy of the fitted models against the observed data."""
    observed = ctx.get("observed")
    estimates = ctx.get("estimates")
    if observed is None or not estimates:
        logger.warning("model comparison skipped: no fitted models")
        return
    population = params["data"]["population"]
    predictions = build_fitted_predictions(estimates, observed, population)
    evaluations = evaluate_predictions(observed, predictions)
    write_model_comparison(evaluations, RESULTS_DIR / "model_comparison.txt")
    plot_fit_comparison(observed, predictions, IMAGES_DIR / "model_fit_comparison.png")
    body = [f"{e.model_name:<22s} {e.target}: MSE={e.mse:.2f} MAE={e.mae:.2f}" for e in evaluations]
    ctx["sections"].append(("Prediction accuracy and model comparison", body))


def run_latent_comparison(params: Dict[str, Any], ctx: Context) -> None:
    """Compare SEIR models with and without infectiousness during incubation."""
    base = _seir_base_config(params, ctx)
    outcomes = compare_latent_infectiousness(base, RESULTS_DIR / "latent_period_comparison.txt")
    body = []
    for label, values in outcomes.items():
        body.append(f"{label}: peak I={values['peak_infectious']:.1f}, "
                    f"total infected={values['total_infected']:.1f}")
    ctx["sections"].append(("Latent period (incubation) infectiousness", body))


def _isolation_arrays(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
    """Collect the seven state arrays and the day axis of a solved isolation model."""
    return {"S": model.S, "E": model.E, "I": model.I, "Sq": model.Sq, "Eq": model.Eq,
            "H": model.H, "R": model.R, "time": model.time}


def run_isolation_model(params: Dict[str, Any], ctx: Context) -> None:
    """Seven-state isolation SEIR model with and without isolation."""
    config = dict(params["isolation_seir"])
    with_model = IsolationSEIRModel(config)
    with_model.solve_ode()

    no_iso_config = dict(config)
    no_iso_config.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    without_model = IsolationSEIRModel(no_iso_config)
    without_model.solve_ode()

    with_arrays = _isolation_arrays(with_model)
    without_arrays = _isolation_arrays(without_model)
    plot_isolation_comparison(without_arrays, with_arrays, IMAGES_DIR / "isolation_comparison.png")

    population = with_model.N
    with_metrics = epidemic_metrics(with_arrays["I"],
                                    with_arrays["S"] + with_arrays["Sq"], population)
    without_metrics = epidemic_metrics(without_arrays["I"],
                                       without_arrays["S"] + without_arrays["Sq"], population)
    ctx["sections"].append(("Isolation mechanism (seven-state model)", [
        f"Active transitions: {with_model.transition_count}",
        f"Without isolation: peak I={without_metrics['peak_infectious']:.1f}, "
        f"total infected={without_metrics['total_infected']:.1f}",
        f"With isolation:    peak I={with_metrics['peak_infectious']:.1f}, "
        f"total infected={with_metrics['total_infected']:.1f}",
        f"Peak reduction: {without_metrics['peak_infectious'] - with_metrics['peak_infectious']:.1f}",
    ]))


def run_spatial_model(params: Dict[str, Any], ctx: Context) -> None:
    """Spatial Brownian simulation for several isolation strategies."""
    strategies = [
        IsolationStrategy("no isolation", 0.0, 0.0, 14),
        IsolationStrategy("PRD default", 0.2, 1.0 / 3.0, 14),
        IsolationStrategy("strict isolation", 0.5, 1.0, 14),
    ]
    outcomes = {}
    for strategy in strategies:
        config = dict(params["spatial"])
        config.update(strategy.to_config())
        model = SpatialBrownianModel(config)
        outcomes[strategy.name] = (model, model.run_simulation())

    default_model, default_result = outcomes["PRD default"]
    plot_spatial_timeseries(default_result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = plot_spatial_frames(default_model.snapshots, default_model.grid_size, FRAMES_DIR)

    lines = ["Spatial isolation strategy comparison", "=" * 60]
    body = []
    for name, (model, result) in outcomes.items():
        metrics = epidemic_metrics(result["I"], result["S"], model.num_individuals)
        line = (f"{name:<18s} peak infectious={metrics['peak_infectious']:.0f} "
                f"(day {metrics['peak_day']:.0f}), total infected={metrics['total_infected']:.0f}, "
                f"final recovered={result['R'][-1]:.0f}, max isolated={result['isolated'].max():.0f}")
        lines.append(line)
        body.append(line)
    lines.append("")
    lines.append(f"Frames written: {len(frames)} files in {FRAMES_DIR}")
    write_lines(RESULTS_DIR / "spatial_isolation_strategies.txt", lines)
    ctx["sections"].append(("Spatial Brownian transmission and isolation", body +
                            [f"Animation frames: {len(frames)}"]))


def run_sensitivity(params: Dict[str, Any], ctx: Context) -> None:
    """One-at-a-time sensitivity analysis of the SEIR model."""
    base = _seir_base_config(params, ctx)
    table = run_sensitivity_analysis(base, params["sensitivity"]["change_percent"],
                                     RESULTS_DIR / "sensitivity_analysis.csv",
                                     RESULTS_DIR / "sensitivity_analysis_summary.txt")
    body = [f"{row.parameter} {row.change_percent:+.0f}%: peak impact "
            f"{row.peak_impact_percent:+.2f}%" for row in table.itertuples()
            if row.change_percent != 0.0]
    ctx["sections"].append(("Sensitivity analysis", body))


STEPS = [
    ("classic models", run_classic_models),
    ("data pipeline", run_data_pipeline),
    ("parameter estimation", run_parameter_estimation),
    ("model comparison", run_model_comparison),
    ("latent period comparison", run_latent_comparison),
    ("isolation model", run_isolation_model),
    ("spatial model", run_spatial_model),
    ("sensitivity analysis", run_sensitivity),
]


def main(argv: Optional[List[str]] = None) -> int:
    """Run the full project pipeline and return a process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic study")
    parser.add_argument("--config", type=Path, default=None,
                        help="optional JSON file overriding the default parameters")
    parser.add_argument("--log-level", default="INFO", help="logging level (default INFO)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_directories()
    try:
        params = load_parameters(args.config)
    except (OSError, ValueError) as exc:
        logger.error("configuration error: %s", exc)
        return 2

    ctx: Context = {"sections": [], "observed": None, "estimates": {}}
    failures: List[str] = []
    for name, step in STEPS:
        started = time.perf_counter()
        try:
            step(params, ctx)
        except Exception:  # keep going so that the remaining outputs are produced
            logger.exception("step '%s' failed", name)
            failures.append(name)
        else:
            logger.info("step '%s' finished in %.2f s", name, time.perf_counter() - started)

    status = ["All steps completed." if not failures
              else "Failed steps: " + ", ".join(failures)]
    ctx["sections"].append(("Run status", status))
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", ctx["sections"])
    logger.info("analysis summary written to %s", REPORTS_DIR / "analysis_summary.txt")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
