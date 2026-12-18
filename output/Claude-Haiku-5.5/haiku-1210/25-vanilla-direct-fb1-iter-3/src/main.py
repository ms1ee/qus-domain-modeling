"""Main entry point: runs every model, the real-data pipeline, evaluation and reporting.

Usage (from the project root):
    python src/main.py [--config config/model_config.json] [--skip-data] [--skip-spatial]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

import config as project_config
import model_evaluation
import parameter_estimation
import plotting
import report
import validation
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger("main")


def _write_lines(path: Path, lines: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Classic models
# ---------------------------------------------------------------------------
def run_si(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    result = SIModel(cfg["si"]).run_simulation()
    plotting.plot_si_result(result, project_config.IMAGES_DIR / "SI_model_result.png")
    logger.info("SI model: final infectious count %.1f", result["I"][-1])


def run_sir(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    plotting.plot_sir_result(result, project_config.IMAGES_DIR / "SIR_model_result.png",
                             R0=model.basic_reproduction_number())
    logger.info("SIR model: R0 = %.3f", model.basic_reproduction_number())


def demonstrate_sir_validation(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    """Show that invalid SIR inputs are detected with clear messages."""
    bad_cases = {
        "negative beta": {"beta": -0.05},
        "gamma = 0": {"gamma": 0.0},
        "negative population": {"N": -10, "S0": -11},
        "zero days": {"days": 0},
        "abnormal initial conditions": {"S0": 5000},
        "dt above one day": {"dt": 2.0},
    }
    for label, overrides in bad_cases.items():
        candidate = dict(cfg["sir"])
        candidate.update(overrides)
        try:
            SIRModel(candidate)
            logger.error("validation did not reject case: %s", label)
        except ValueError as exc:
            logger.info("validation detected [%s]: %s", label, exc)


def write_seir_summary(result: Dict[str, Any], model: SEIRModel, path: Path) -> None:
    peak_i = float(np.max(result["I"]))
    peak_day = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        "==================",
        f"Population N: {model.N}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious count: {peak_i:.2f} on day {peak_day}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]
    _write_lines(path, lines)


def run_seir(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    plotting.plot_seir_result(result, project_config.IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(result, model, project_config.PROCESSED_DATA_DIR / "seir_summary.txt")


# ---------------------------------------------------------------------------
# Real data pipeline
# ---------------------------------------------------------------------------
def run_data_pipeline(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    processor = DataProcessor()
    if not processor.load_raw_data(project_config.RAW_DATA_FILE):
        context["warnings"].append(f"raw data could not be loaded from {project_config.RAW_DATA_FILE}")
        logger.error("skipping real-data pipeline")
        return
    context["warnings"].extend(processor.match_log)
    context["warnings"].append(f"column mapping accuracy: {100.0 * processor.mapping_accuracy:.0f}%")
    population = cfg["data"]["population"]
    processor.preprocess(population=population, latent_days=cfg["data"]["latent_days"])
    processor.write_compartment_files(project_config.PROCESSED_DATA_DIR)
    data = processor.get_series()

    sir_fit = parameter_estimation.fit_sir(data, population)
    seir_fit = parameter_estimation.fit_seir(data, population)
    parameter_estimation.write_estimation_report(
        [sir_fit, seir_fit], project_config.RESULTS_DIR / "parameter_estimation.txt",
        population, source=str(project_config.RAW_DATA_FILE.name))

    comparison = model_evaluation.compare_model_predictions(data, sir_fit, seir_fit)
    conclusion = model_evaluation.write_model_comparison(
        comparison, project_config.RESULTS_DIR / "model_comparison.txt")
    context["estimates"] = [sir_fit, seir_fit]
    context["comparison_df"] = comparison
    context["comparison_conclusion"] = conclusion


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def run_sensitivity(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    df = model_evaluation.run_sensitivity_analysis(cfg["sir"], cfg["seir"])
    lines = model_evaluation.write_sensitivity_outputs(
        df, project_config.RESULTS_DIR / "sensitivity_analysis.csv",
        project_config.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    context["sensitivity_lines"] = lines


def run_latent(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    df = model_evaluation.run_latent_period_comparison(
        cfg["seir"], cfg["estimation"]["latent_infectious_factor"])
    lines = model_evaluation.write_latent_period_comparison(
        df, project_config.RESULTS_DIR / "latent_period_comparison.txt")
    context["latent_lines"] = lines


def run_isolation(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    base = project_config.resolve_config("isolation_seir", cfg["isolation_seir"])
    population = float(base["N"])
    baseline = IsolationSEIRModel(dict(base, q=0.0))
    baseline.solve_ode()
    isolated = IsolationSEIRModel(base)
    isolated.solve_ode()
    names = ("time", "S", "E", "I", "Sq", "Eq", "H", "R")
    base_arrays = {k: getattr(baseline, k) for k in names}
    iso_arrays = {k: getattr(isolated, k) for k in names}
    plotting.plot_isolation_comparison(base_arrays, iso_arrays, population,
                                       project_config.IMAGES_DIR / "isolation_comparison.png")
    peak_base = float(np.max(baseline.I))
    peak_iso = float(np.max(isolated.I))
    cum_base = float(population - baseline.S[-1] - baseline.Sq[-1])
    cum_iso = float(population - isolated.S[-1] - isolated.Sq[-1])
    reduction_peak = (1.0 - peak_iso / peak_base) * 100.0 if peak_base > 0 else float("nan")
    reduction_cum = (1.0 - cum_iso / cum_base) * 100.0 if cum_base > 0 else float("nan")
    context["isolation_summary"] = (
        f"Peak infectious count falls from {peak_base:.4g} to {peak_iso:.4g} "
        f"({reduction_peak:.2f}% reduction). Cumulative infections fall from "
        f"{cum_base:.4g} to {cum_iso:.4g} ({reduction_cum:.2f}% reduction).")


def run_spatial(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    spatial_cfg = project_config.resolve_config("spatial", cfg["spatial"])
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(frame_interval=5)
    plotting.plot_spatial_timeseries(result, project_config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    plotting.save_spatial_frames(result["frames"], project_config.SPATIAL_FRAMES_DIR,
                                 spatial_cfg["grid_size"])
    isolation_df = model_evaluation.run_spatial_isolation_analysis(spatial_cfg)
    isolation_df.to_csv(project_config.RESULTS_DIR / "spatial_isolation_analysis.csv",
                        index=False, float_format="%.6g")
    peak_i = float(np.max(result["I"]))
    total = float(result["E"][-1] + result["I"][-1] + result["R"][-1])
    lines = [f"Peak infectious count {peak_i:.1f}; total ever infected {total:.1f} "
             f"of {spatial_cfg['num_individuals']} individuals."]
    for _, row in isolation_df.iterrows():
        lines.append(f"  {row['strategy']}: total infected {row['total_infected']:.1f}, "
                     f"peak I {row['peak_I']:.1f}, inhibition {row.get('inhibition_pct', float('nan')):.2f}%")
    context["spatial_summary"] = "\n".join(lines)


def run_report(cfg: Dict[str, Any], context: Dict[str, Any]) -> None:
    report.write_analysis_summary(context, project_config.REPORTS_DIR / "analysis_summary.txt")


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic models")
    parser.add_argument("--config", default=str(project_config.CONFIG_FILE),
                        help="path to the JSON configuration file")
    parser.add_argument("--skip-data", action="store_true", help="skip the real-data pipeline")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    project_config.ensure_output_dirs()
    cfg = project_config.load_config(args.config)
    try:
        project_config.save_config(cfg, args.config)
    except OSError as exc:
        logger.warning("could not write configuration file: %s", exc)

    context: Dict[str, Any] = {"warnings": []}
    steps: List[tuple] = [
        ("SI model", run_si),
        ("SIR model", run_sir),
        ("SIR parameter validation", demonstrate_sir_validation),
        ("SEIR model", run_seir),
    ]
    if not args.skip_data:
        steps.append(("Real data pipeline and estimation", run_data_pipeline))
    steps += [
        ("Sensitivity analysis", run_sensitivity),
        ("Latent period comparison", run_latent),
        ("Isolation SEIR model", run_isolation),
    ]
    if not args.skip_spatial:
        steps.append(("Spatial Brownian model", run_spatial))
    steps.append(("Analysis report", run_report))

    status: List[str] = []
    for name, func in steps:
        logger.info("=== %s ===", name)
        try:
            func(cfg, context)
            status.append(f"{name}: OK")
        except Exception as exc:  # noqa: BLE001 - keep going so other outputs are produced
            logger.error("%s failed: %s", name, exc, exc_info=True)
            status.append(f"{name}: FAILED ({exc})")
    for line in status:
        logger.info(line)
    return 0 if all(s.endswith("OK") for s in status) else 1


if __name__ == "__main__":
    sys.exit(main())
