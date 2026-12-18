"""Main entry point: runs the classic models, the real-data pipeline, the isolation
model, the spatial simulation and the model analyses, then writes all outputs.

Usage:  python src/main.py [--config path/to/parameters.json]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import List, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    FRAMES_DIR,
    IMAGES_DIR,
    PARAMETER_FILE,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_dirs,
    load_parameters,
    save_parameters,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    evaluate_models,
    latent_period_comparison,
    sensitivity_analysis,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from models.isolation import default_strategies  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    ParameterEstimator,
    write_estimation_report,
)
from reporting import write_lines, write_report  # noqa: E402
from validators import (  # noqa: E402
    check_consistency,
    check_parameter_values,
    check_raw_table,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frames,
)

LOGGER = logging.getLogger("epidemic")


def write_seir_summary(model: SEIRModel, result: dict, path: Path) -> Path:
    """Write a short numerical summary of the SEIR run."""
    peak_index = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        f"Population N: {model.N}",
        f"beta: {model.beta}",
        f"sigma: {model.sigma}",
        f"gamma: {model.gamma}",
        f"basic reproduction number (beta/gamma): {result['R0_basic']:.4f}",
        f"peak infectious: {result['I'][peak_index]:.2f} on day {peak_index}",
        f"final recovered: {result['R'][-1]:.2f}",
        f"final susceptible: {result['S'][-1]:.2f}",
    ]
    return write_lines(path, lines)


def run_classic_models(params: dict) -> List[str]:
    """Run and plot the SI, SIR and SEIR models (PRD section 2.1)."""
    lines: List[str] = []

    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    plot_si_model(si_result, IMAGES_DIR / "SI_model_result.png")
    lines.append(
        f"SI: final infectious = {si_result['I'][-1]:.2f} of N = {si_model.N}"
    )

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, IMAGES_DIR / "SIR_model_result.png")
    sir_peak = int(np.argmax(sir_result["I"]))
    lines.append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
        f"peak infectious = {sir_result['I'][sir_peak]:.2f} on day {sir_peak}; "
        f"final recovered = {sir_result['R'][-1]:.2f}"
    )

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_model, seir_result, PROCESSED_DATA_DIR / "seir_summary.txt")
    lines.append(
        f"SEIR: R0 = {seir_result['R0_basic']:.3f}; "
        f"final recovered = {seir_result['R'][-1]:.2f}"
    )
    return lines


def run_real_data_pipeline(params: dict) -> List[str]:
    """Load, validate and preprocess the Hubei data, then fit SIR and SEIR."""
    lines: List[str] = []
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        lines.append(f"Could not load {RAW_DATA_FILE}; real-data analysis skipped.")
        return lines

    for check in check_raw_table(processor.raw_data):
        status = "PASS" if check.passed else "FAIL"
        lines.append(f"input check {check.check_type}: {status} ({check.message})")
    for issue in processor.issues:
        lines.append(f"data issue: {issue}")

    population = float(params["data"]["population"])
    incubation = int(params["data"]["incubation_days"])
    compartments = processor.compute_compartments(population, incubation)
    consistency = check_consistency(compartments, population)
    lines.append(
        f"consistency {consistency.check_type}: "
        f"{'PASS' if consistency.passed else 'FAIL'} ({consistency.message})"
    )
    paths = processor.save_compartments(PROCESSED_DATA_DIR)
    lines.append("Processed files: " + ", ".join(str(p) for p in paths.values()))

    obs_i = compartments["I"].to_numpy(dtype=float)
    obs_r = compartments["R"].to_numpy(dtype=float)

    est = params["estimation"]
    estimator = ParameterEstimator(
        est["method"], est["max_iterations"], est["tolerance"]
    )
    sir_fit = estimator.fit_sir(obs_i, obs_r, population)
    seir_fit = estimator.fit_seir(obs_i, obs_r, population)
    write_estimation_report(
        RESULTS_DIR / "parameter_estimation.txt",
        [sir_fit, seir_fit],
        population,
        est["method"],
        est["max_iterations"],
        est["tolerance"],
    )

    for fit in (sir_fit, seir_fit):
        values = {e.parameter_name: e.fitted_value for e in fit.estimates}
        bounds = {"beta": (1e-6, 5.0)}
        if "gamma" in values:
            bounds["gamma"] = (1e-4, 2.0)
        if "sigma" in values:
            bounds["sigma"] = (1e-3, 2.0)
        for check in check_parameter_values(values, bounds):
            lines.append(
                f"{fit.model_name} {check.check_type}: "
                f"{'PASS' if check.passed else 'FAIL'} ({check.message})"
            )
        summary = ", ".join(f"{k}={v:.6g}" for k, v in values.items())
        lines.append(
            f"{fit.model_name} fit: {summary}; normalized RMSE = "
            f"{fit.normalized_rmse:.6f}; converged = {fit.converged}"
        )

    naive = np.concatenate([[obs_i[0]], obs_i[:-1]])
    evaluations = evaluate_models(
        obs_i,
        {
            "SIR": sir_fit.predicted_I,
            "SEIR": seir_fit.predicted_I,
            "persistence_baseline": naive,
        },
    )
    notes = [
        "Conclusion: the model with the lowest MSE gives the best prediction of",
        "active cases; the persistence baseline is a reference only.",
    ]
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", evaluations, notes)
    for item in evaluations:
        lines.append(
            f"prediction {item.model_name}: MSE = {item.mean_squared_error:.4f}, "
            f"MAE = {item.mean_absolute_error:.4f}"
        )

    plot_real_data_fit(
        np.arange(obs_i.size),
        obs_i,
        {
            "SIR fit": sir_fit.predicted_I,
            "SEIR fit": seir_fit.predicted_I,
        },
        IMAGES_DIR / "real_data_fit.png",
    )
    return lines


def run_isolation_models(params: dict) -> List[str]:
    """Compare the isolation SEIR model with and without isolation measures."""
    iso_cfg = dict(params["isolation"])
    baseline_cfg = dict(iso_cfg, q=0.0, alpha=0.0, lambda_val=0.0, deltaH=0.0)

    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()

    base = baseline.to_dict()
    iso = isolated.to_dict()
    plot_isolation_comparison(base, iso, IMAGES_DIR / "isolation_comparison.png")

    base_peak = float(np.max(base["I"]))
    iso_peak = float(np.max(iso["I"]))
    population = float(isolated.N)
    base_ever = population - float(base["S"][-1]) - float(base["Sq"][-1])
    iso_ever = population - float(iso["S"][-1]) - float(iso["Sq"][-1])
    reduction = (1.0 - iso_peak / max(base_peak, 1e-12)) * 100.0
    return [
        f"Without isolation: peak infectious = {base_peak:.2f}, "
        f"cumulative infected = {base_ever:.2f}",
        f"With isolation: peak infectious = {iso_peak:.2f}, "
        f"cumulative infected = {iso_ever:.2f}",
        f"Peak reduction due to isolation: {reduction:.2f}%",
    ]


def run_spatial_models(params: dict) -> List[str]:
    """Run the spatial Brownian model, save frames and compare isolation strategies."""
    cfg = params["spatial"]
    model = SpatialBrownianModel(cfg)
    history = model.run_simulation()
    plot_spatial_timeseries(history, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frame_paths = save_spatial_frames(model.snapshots, model.grid_size, FRAMES_DIR)

    peak = float(np.max(history["I"]))
    cumulative = float(model.num_individuals - history["S"][-1])
    lines = [
        f"Individuals: {model.num_individuals} on a {model.grid_size}x{model.grid_size} grid",
        f"Frames written: {len(frame_paths)} to {FRAMES_DIR}",
        f"Configured isolation: peak infectious = {peak:.2f}, "
        f"cumulative infected = {cumulative:.2f}",
        "Isolation strategy comparison:",
    ]
    for strategy in default_strategies():
        strategy_cfg = dict(cfg)
        strategy_cfg.update(
            {
                "v1": strategy.exposed_isolation_rate,
                "v2": strategy.infectious_isolation_rate,
                "isolation_duration": strategy.duration_days,
                "frame_interval": 0,
            }
        )
        result = SpatialBrownianModel(strategy_cfg).run_simulation()
        strategy_peak = float(np.max(result["I"]))
        strategy_cumulative = float(model.num_individuals - result["S"][-1])
        lines.append(
            f"  {strategy.name:<22s} peak I = {strategy_peak:8.1f}  "
            f"cumulative infected = {strategy_cumulative:8.1f}"
        )
    return lines


def run_evaluation(params: dict) -> List[str]:
    """Sensitivity analysis and latent-period infectiousness comparison."""
    seir_cfg = params["seir"]
    analysis = params["analysis"]
    table = sensitivity_analysis(
        seir_cfg, ("beta", "sigma", "gamma"), float(analysis["sensitivity_perturbation"])
    )
    write_sensitivity_csv(table, RESULTS_DIR / "sensitivity_analysis.csv")
    write_sensitivity_summary(table, RESULTS_DIR / "sensitivity_analysis_summary.txt")

    latent_with = float(analysis["latent_infectiousness_with"])
    comparison = latent_period_comparison(seir_cfg, latent_with)
    write_latent_period_comparison(
        comparison, RESULTS_DIR / "latent_period_comparison.txt", latent_with
    )
    without, with_latent = comparison
    return [
        f"Sensitivity rows: {len(table)} written to sensitivity_analysis.csv",
        f"Peak infectious without latent infectiousness: {without.peak_infectious:.2f}",
        f"Peak infectious with latent infectiousness ({latent_with}): "
        f"{with_latent.peak_infectious:.2f}",
    ]


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Epidemic model analysis pipeline")
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="JSON parameter file (default: config/model_parameters.json)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run all stages, write the analysis summary and return an exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    ensure_output_dirs()

    config_path = Path(args.config) if args.config else PARAMETER_FILE
    try:
        params = load_parameters(config_path)
    except ValueError as exc:
        LOGGER.error("%s", exc)
        return 1
    if config_path == PARAMETER_FILE and not PARAMETER_FILE.exists():
        save_parameters(params, PARAMETER_FILE)

    stages = [
        ("Classic SI/SIR/SEIR models", run_classic_models),
        ("Real data modelling and verification", run_real_data_pipeline),
        ("Isolation SEIR model", run_isolation_models),
        ("Spatial Brownian model", run_spatial_models),
        ("Sensitivity and latent-period analysis", run_evaluation),
    ]

    sections = []
    failures = 0
    for title, stage in stages:
        start = time.perf_counter()
        try:
            body = stage(params)
            LOGGER.info("%s finished", title)
        except Exception as exc:  # keep going so one failing stage does not hide others
            LOGGER.exception("Stage '%s' failed", title)
            body = [f"ERROR: {exc}"]
            failures += 1
        elapsed = time.perf_counter() - start
        body.append(f"Runtime: {elapsed:.2f} s")
        sections.append((title, body))

    write_report(REPORTS_DIR / "analysis_summary.txt", "Analysis summary", sections)
    LOGGER.info("Analysis summary written to %s", REPORTS_DIR / "analysis_summary.txt")
    return 0 if failures == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
