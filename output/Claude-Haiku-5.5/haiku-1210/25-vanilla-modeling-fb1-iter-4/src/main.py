"""Main entry point.

Runs the classic SI/SIR/SEIR models, the Hubei data pipeline (preprocessing,
parameter estimation, model comparison), the isolation SEIR model, the spatial
Brownian-motion model, sensitivity and latent-period analyses, and writes every
output file of the PRD plus the analysis summary.

Usage:
    python src/main.py [--data PATH] [--output DIR] [--skip-spatial] [--seed N]
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Callable, Dict, List

import numpy as np

import analysis
import config as cfg_mod
import data_processing as dp
import parameter_estimation as pe
import plotting
import reporting
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401  (documented model)
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import STANDARD_STRATEGIES

logger = logging.getLogger("main")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Markov chain epidemic models and Brownian motion spread simulation")
    parser.add_argument("--data", default=str(cfg_mod.DEFAULT_DATA_FILE), help="Hubei COVID-19 Excel file")
    parser.add_argument("--output", default=str(cfg_mod.DEFAULT_OUTPUT_DIR), help="output directory")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial Brownian simulation")
    parser.add_argument("--seed", type=int, default=None, help="random seed for the spatial model")
    return parser.parse_args(argv)


def stage_classic_models(config: Dict, paths: Dict, sections: Dict) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(config["si"]).run_simulation()
    plotting.plot_si_result(si_result, paths["images"] / "SI_model_result.png")
    sections["Classic models"] = [f"SI: final infectious = {si_result['I'][-1]:.1f}"]

    sir_model = SIRModel(config["sir"])
    sir_result = sir_model.run_simulation()
    plotting.plot_sir_result(sir_result, paths["images"] / "SIR_model_result.png",
                             sir_model.basic_reproduction_number)
    sections["Classic models"].append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
        f"final recovered = {sir_result['R'][-1]:.1f}"
    )

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    plotting.plot_seir_result(seir_result, paths["images"] / "SEIR_model_result.png")
    reporting.write_seir_summary(paths["data"] / "seir_summary.txt", seir_result, seir_model)
    sections["Classic models"].append(
        f"SEIR: R0 = {seir_result['R0_basic']:.3f}, peak infectious = {np.max(seir_result['I']):.1f}"
    )


def stage_data_pipeline(config: Dict, paths: Dict, sections: Dict, data_file: str) -> None:
    """Load Hubei data, derive S/E/I/R, estimate parameters and compare model predictions."""
    lines: List[str] = []
    sections["Data processing"] = lines
    processor = dp.DataProcessor()
    if not processor.load_raw_data(data_file):
        lines.append(f"Data file could not be loaded: {data_file}")
        lines.append("Parameter estimation and data-based model comparison were skipped.")
        return
    lines.append(f"Column mapping accuracy: {processor.mapping_accuracy() * 100:.0f}%")
    lines.extend(f"mapping: {entry}" for entry in processor.match_log)
    issues = processor.check_integrity()
    lines.append(f"Integrity issues: {len(issues)}")
    lines.extend(f"  {issue}" for issue in issues)

    population = float(config["data"]["population"])
    frame = processor.compute_compartments(
        latent_days=int(config["data"]["latent_days"]), population=population
    )
    processor.save_standard_files(frame, paths["data"])
    lines.append(f"Standard files written to {paths['data']}")

    estimator = pe.ParameterEstimator(frame, population)
    best = estimator.fit_all()
    reporting.write_parameter_estimation(paths["results"] / "parameter_estimation.txt",
                                         estimator.fits, best, population)
    sections["Parameter estimation"] = [
        f"{name}: " + ", ".join(f"{k}={v:.5f}" for k, v in fit.parameters.items())
        + f" (method {fit.method}, RMSE {fit.rmse:.1f})"
        for name, fit in best.items()
    ]

    predictions = {}
    for name in best:
        predictions[name] = estimator.predict(name, best[name].parameters)
    errors, comparison = analysis.compare_prediction_errors(
        frame["I"].to_numpy(float), frame["R"].to_numpy(float), predictions
    )
    reporting.write_model_comparison(paths["results"] / "model_comparison.txt", errors, comparison, best)
    sections["Model comparison"] = [comparison.conclusion]
    sections["Prediction accuracy"] = [
        f"{e.modelName}: MSE(I)={e.mse:.4e}, MAE(I)={e.mae:.4e}" for e in errors
    ]


def stage_latent_and_sensitivity(config: Dict, paths: Dict, sections: Dict) -> None:
    """Latent-period comparison and one-at-a-time sensitivity analysis."""
    latent = analysis.compare_latent_infectiousness(config["seir"])
    reporting.write_latent_comparison(paths["results"] / "latent_period_comparison.txt", latent)
    sections["Latent-period infectiousness"] = [
        f"infectious in latency = {r.withInfectiousness}: peak = {r.peakInfectious:.1f}, "
        f"total infected = {r.totalInfected:.1f}" for r in latent
    ]

    perturbation = float(config["data"]["sensitivity_perturbation"])
    rows = analysis.run_sensitivity_analysis(config["seir"], perturbation)
    reporting.write_sensitivity_csv(paths["results"] / "sensitivity_analysis.csv", rows)
    reporting.write_sensitivity_summary(paths["results"] / "sensitivity_analysis_summary.txt", rows)
    peak_rows = [r for r in rows if r.outputMetric == "peak_infectious"]
    impacts = {}
    for r in peak_rows:
        impacts.setdefault(r.parameterName, []).append(abs(r.impact))
    ranking = sorted(impacts.items(), key=lambda kv: -float(np.mean(kv[1])))
    sections["Sensitivity analysis"] = [
        f"{name}: mean |impact| on peak = {np.mean(vals):.3f}" for name, vals in ranking
    ]


def stage_isolation(config: Dict, paths: Dict, sections: Dict) -> None:
    """Seven-state isolation model comparison before and after isolation."""
    curves = analysis.run_isolation_scenarios(config["isolation_seir"], config["isolation_scenarios"])
    plotting.plot_isolation_comparison(curves, paths["images"] / "isolation_comparison.png")
    lines = []
    for label, data in curves.items():
        metrics = analysis.isolation_metrics(data)
        lines.append(
            f"{label}: peak infectious = {metrics['peak_infectious']:.1f} (day {metrics['peak_day']:.0f}), "
            f"peak hospitalised = {metrics['peak_hospitalised']:.1f}, final recovered = {metrics['final_recovered']:.1f}"
        )
    baseline = analysis.isolation_metrics(curves["no_isolation"])["peak_infectious"]
    for label in curves:
        if label == "no_isolation" or baseline <= 0:
            continue
        peak = analysis.isolation_metrics(curves[label])["peak_infectious"]
        lines.append(f"{label}: peak infectious reduction vs no isolation = {(1 - peak / baseline) * 100:.2f}%")
    sections["Isolation mechanism"] = lines


def stage_spatial(config: Dict, paths: Dict, sections: Dict) -> None:
    """Spatial Brownian-motion model: strategy comparison, frames and time series."""
    runs = analysis.run_spatial_strategies(config["spatial"], STANDARD_STRATEGIES, snapshot_interval=10)
    main_name = "full_isolation"
    main_run = runs[main_name]["result"]
    plotting.plot_spatial_timeseries(main_run, paths["images"] / "spatial_brownian_timeseries.png")
    plotting.save_spatial_frames(main_run["snapshots"], paths["frames"], config["spatial"]["grid_size"])
    lines = []
    for name, run in runs.items():
        m = run["metrics"]
        lines.append(
            f"{name}: peak infectious = {m['peak_infectious']:.0f} (day {m['peak_day']:.0f}), "
            f"total infected = {m['total_infected']:.0f}, max isolated = {m['max_isolated']:.0f}"
        )
    base_peak = runs["no_isolation"]["metrics"]["peak_infectious"]
    if base_peak > 0:
        full_peak = runs[main_name]["metrics"]["peak_infectious"]
        lines.append(f"Inhibition by full isolation on the peak: {(1 - full_peak / base_peak) * 100:.1f}%")
    sections["Spatial Brownian model"] = lines


def run_pipeline(args: argparse.Namespace) -> int:
    """Execute all stages. Each stage failure is logged and does not stop the others."""
    paths = cfg_mod.build_output_paths(Path(args.output))
    config = cfg_mod.get_default_configuration()
    if args.seed is not None:
        config["spatial"]["seed"] = args.seed
    cfg_mod.save_configuration(paths["config_file"], config)

    sections: Dict[str, List[str]] = {}
    stages: List[tuple] = [
        ("classic models", lambda: stage_classic_models(config, paths, sections)),
        ("data pipeline", lambda: stage_data_pipeline(config, paths, sections, args.data)),
        ("latent period and sensitivity", lambda: stage_latent_and_sensitivity(config, paths, sections)),
        ("isolation model", lambda: stage_isolation(config, paths, sections)),
    ]
    if not args.skip_spatial:
        stages.append(("spatial model", lambda: stage_spatial(config, paths, sections)))

    failures = []
    for label, stage in stages:
        logger.info("Running stage: %s", label)
        try:
            stage()
        except Exception as exc:  # report and continue with the remaining stages
            logger.exception("Stage '%s' failed", label)
            failures.append(f"{label}: {exc}")

    if failures:
        sections["Errors"] = failures
    reporting.write_analysis_summary(paths["reports"] / "analysis_summary.txt", sections)
    logger.info("Outputs written to %s", paths["root"])
    return 1 if failures else 0


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    return run_pipeline(args)


if __name__ == "__main__":
    sys.exit(main())
