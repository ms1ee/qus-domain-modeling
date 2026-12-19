"""Main entry point: runs every model, data analysis, evaluation and report step.

Usage:
    python src/main.py [--config path/to/config.json] [--seed 42]
                       [--frame-interval 1] [--skip-spatial]
                       [--raw-data path/to/epidemic_data.xlsx]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import numpy as np

from data_processing import DataProcessor
from model_evaluation import (compare_models, holdout_evaluation,
                              isolation_strategy_comparison, latent_period_comparison,
                              save_sensitivity_csv, sensitivity_analysis,
                              summarize_isolation_effect)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_all
from reporting import (build_summary_sections, write_analysis_summary,
                       write_latent_period_comparison, write_model_comparison,
                       write_parameter_estimation, write_sensitivity_summary)
from settings import (DATA_OUT_DIR, DEFAULT_SEED, IMAGES_DIR, OUTPUT_DIR,
                      RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, SPATIAL_FRAMES_DIR,
                      ensure_output_dirs, get_default_config, load_config,
                      save_config, setup_logging)
from visualization import (plot_isolation_comparison, plot_seir_result,
                           plot_si_result, plot_sir_result,
                           plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("main")


def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Markov/Brownian infectious disease modelling pipeline")
    parser.add_argument("--config", type=Path, default=None,
                        help="JSON file overriding default parameters")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed")
    parser.add_argument("--frame-interval", type=int, default=1,
                        help="days between spatial animation frames")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulations")
    parser.add_argument("--raw-data", type=Path, default=RAW_DATA_FILE,
                        help="Excel file with Hubei COVID-19 data")
    return parser.parse_args(argv)


def run_step(name: str, func: Callable[..., Any], status: Dict[str, str], *args: Any) -> Any:
    """Run one pipeline step, recording success or failure without stopping the pipeline."""
    try:
        value = func(*args)
        status[name] = "ok"
        return value
    except Exception as exc:  # keep going so that later steps still produce output
        logger.error("step '%s' failed: %s", name, exc)
        logger.debug("traceback for %s", name, exc_info=True)
        status[name] = f"failed: {exc}"
        return None


def step_basic_models(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Run SI, SIR and SEIR models and save their figures."""
    si_model = SIModel(cfg["si"])
    si_res = si_model.run_simulation()
    plot_si_result(si_res, IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(cfg["sir"])
    sir_res = sir_model.run_simulation()
    plot_sir_result(sir_res, IMAGES_DIR / "SIR_model_result.png",
                    title=f"SIR model (R0 = {sir_model.basic_reproduction_number:.3f})")

    seir_model = SEIRModel(cfg["seir"])
    seir_res = seir_model.run_simulation()
    plot_seir_result(seir_res, IMAGES_DIR / "SEIR_model_result.png",
                     title=f"SEIR model (R0 = {seir_res['R0_basic']:.3f})")
    return {
        "R0_sir": float(sir_model.basic_reproduction_number),
        "R0_seir": float(seir_res["R0_basic"]),
    }


def step_data_pipeline(cfg: Dict[str, Any], raw_path: Path) -> Dict[str, Any]:
    """Load real data, derive compartments, estimate parameters and evaluate predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(raw_path):
        raise RuntimeError(f"cannot load data file {raw_path}")
    est = cfg["estimation"]
    population = float(est["population"])
    compartments = processor.compute_compartments(population, int(est["incubation_days"]))
    processor.save_compartments(DATA_OUT_DIR)
    observed = {k: compartments[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")}

    fits = estimate_all(observed, population)
    if not fits:
        raise RuntimeError("no model could be fitted to the data")
    write_parameter_estimation(fits, RESULTS_DIR / "parameter_estimation.txt")

    in_sample = compare_models(observed, population, fits)
    holdout = holdout_evaluation(observed, population, float(est["train_fraction"]))
    write_model_comparison(in_sample, holdout, RESULTS_DIR / "model_comparison.txt")
    return {"estimates": fits, "comparison": in_sample, "holdout": holdout}


def step_isolation(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Run the isolation SEIR model with and without isolation and plot the comparison."""
    baseline_cfg = dict(cfg["isolation_seir"])
    baseline_cfg["q"] = 0.0
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    treated = IsolationSEIRModel(cfg["isolation_seir"])
    treated.solve_ode()
    base_arrays = {"S": baseline.S, "I": baseline.I}
    treated_arrays = {"S": treated.S, "I": treated.I, "Sq": treated.Sq,
                      "Eq": treated.Eq, "H": treated.H, "R": treated.R}
    plot_isolation_comparison(treated.time, base_arrays, treated_arrays, treated.N,
                              IMAGES_DIR / "isolation_comparison.png")
    return {"isolation_effect": summarize_isolation_effect(base_arrays, treated_arrays, treated.N)}


def step_spatial(cfg: Dict[str, Any], frame_interval: int) -> Dict[str, Any]:
    """Run the spatial Brownian model and write the time series and animation frames."""
    spatial_cfg = cfg["spatial"]
    np.random.seed(DEFAULT_SEED)
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(frame_interval=frame_interval)
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(model.snapshots, SPATIAL_FRAMES_DIR,
                                 spatial_cfg["grid_size"])
    logger.info("saved %d spatial frames", len(frames))
    return {"spatial_peak_I": float(np.max(result["I"]))}


def step_spatial_strategies(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Compare isolation strategies in the spatial model over several seeds."""
    seeds = cfg["evaluation"]["isolation_seeds"]
    rows = isolation_strategy_comparison(cfg["spatial"], seeds)
    return {"isolation_strategies": rows}


def step_evaluation(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Run sensitivity and latent-period analyses and write their outputs."""
    eval_cfg = cfg["evaluation"]
    rows, elasticities = sensitivity_analysis(
        cfg["seir"], eval_cfg["sensitivity_perturbations"])
    save_sensitivity_csv(rows, str(RESULTS_DIR / "sensitivity_analysis.csv"))
    write_sensitivity_summary(rows, elasticities,
                              RESULTS_DIR / "sensitivity_analysis_summary.txt")

    latent = latent_period_comparison(cfg["seir"], eval_cfg["latent_infectious_factors"])
    write_latent_period_comparison(latent, RESULTS_DIR / "latent_period_comparison.txt")
    return {"elasticities": elasticities, "latent": latent}


def step_report(ctx: Dict[str, Any], status: Dict[str, str]) -> Path:
    """Write the analysis summary report."""
    sections = build_summary_sections(ctx, status)
    return write_analysis_summary(sections, REPORTS_DIR / "analysis_summary.txt")


def main(argv: Optional[list] = None) -> int:
    """Run the full pipeline and return a process exit code (0 when all steps succeed)."""
    args = parse_args(argv)
    setup_logging()
    if args.frame_interval < 1:
        logger.error("--frame-interval must be a positive integer")
        return 2
    try:
        cfg = load_config(args.config) if args.config else get_default_config()
    except ValueError as exc:
        logger.error("invalid configuration: %s", exc)
        return 2

    ensure_output_dirs()
    np.random.seed(args.seed)
    try:
        save_config(cfg, OUTPUT_DIR / "run_config.json")
    except ValueError as exc:
        logger.warning("could not save run configuration: %s", exc)

    status: Dict[str, str] = {}
    ctx: Dict[str, Any] = {}

    basic = run_step("basic_models", step_basic_models, status, cfg)
    if basic:
        ctx["basic"] = basic

    data = run_step("data_pipeline", step_data_pipeline, status, cfg, args.raw_data)
    if data:
        ctx.update(data)

    iso = run_step("isolation_seir", step_isolation, status, cfg)
    if iso:
        ctx.update(iso)

    if args.skip_spatial:
        status["spatial_brownian"] = "skipped"
    else:
        run_step("spatial_brownian", step_spatial, status, cfg, args.frame_interval)
        strategies = run_step("spatial_strategies", step_spatial_strategies, status, cfg)
        if strategies:
            ctx.update(strategies)

    evaluation = run_step("evaluation", step_evaluation, status, cfg)
    if evaluation:
        ctx.update(evaluation)

    run_step("report", step_report, status, ctx, status)

    failures = [name for name, state in status.items() if state.startswith("failed")]
    if failures:
        logger.error("pipeline finished with failures: %s", ", ".join(failures))
        return 1
    logger.info("pipeline finished successfully; outputs in %s", OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
