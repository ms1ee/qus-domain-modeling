"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py [--verbose]
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

import config as cfg
from analysis import (
    compare_isolation,
    compare_latent_infectiousness,
    compare_models_on_data,
    compare_spatial_strategies,
    run_sensitivity_analysis,
    spatial_stats,
    write_isolation_comparison,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
    write_spatial_inhibition,
)
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401 (documented API)
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import run_estimation, write_parameter_estimation
from plotting import (
    plot_fit,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)
from report import write_analysis_summary, write_lines

logger = logging.getLogger("main")


def setup_logging(verbose: bool) -> None:
    """Configure console logging."""
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic study")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def _attempt(name: str, notes: list, func):
    """Run one pipeline step; record failures instead of crashing."""
    try:
        return func()
    except Exception as exc:  # keep the other modules running
        logger.exception("%s failed", name)
        notes.append(f"{name} failed: {exc}")
        return None


def _load_configs() -> dict:
    """Load configuration from JSON (creating the file with defaults if missing)."""
    if not cfg.MODEL_CONFIG_FILE.exists():
        cfg.save_config_json(cfg.MODEL_CONFIG_FILE, cfg.all_default_configs())
    return cfg.load_config_json(cfg.MODEL_CONFIG_FILE)


# ----------------------------------------------------------------- classic models
def run_si(conf: dict):
    model = SIModel(conf)
    res = model.run_simulation()
    t = np.arange(len(res["S"]), dtype=float)
    plot_si(t, res["S"], res["I"], cfg.IMAGES_DIR / "SI_model_result.png")
    return res


def run_sir(conf: dict):
    model = SIRModel(conf)
    res = model.run_simulation()
    t = np.arange(len(res["S"]), dtype=float)
    plot_sir(res["S"], res["I"], res["R"], t, cfg.IMAGES_DIR / "SIR_model_result.png")
    logger.info("SIR basic reproduction number R0 = %.4f", model.basic_reproduction_number)
    return model, res


def run_seir(conf: dict):
    model = SEIRModel(conf)
    res = model.run_simulation()
    plot_seir(res["time"], res["S"], res["E"], res["I"], res["R"],
              cfg.IMAGES_DIR / "SEIR_model_result.png")
    lines = [
        "SEIR model summary",
        f"population N = {model.N}",
        f"peak infected = {res['I'].max():.2f} at day {int(np.argmax(res['I']))}",
        f"final size (N - S(T)) = {model.N - res['S'][-1]:.2f}",
        f"basic reproduction number R0 = {res['R0_basic']:.4f}",
    ]
    write_lines(cfg.DATA_OUT_DIR / "seir_summary.txt", lines)
    return model, res


# ----------------------------------------------------------------- real data
def run_data_pipeline(configs: dict, notes: list):
    """Load data, derive S/E/I/R, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(cfg.EPIDEMIC_DATA_FILE):
        notes.append(f"epidemic data could not be loaded from {cfg.EPIDEMIC_DATA_FILE}; "
                     "data-driven steps were skipped")
        return None
    processor.save_raw_csv(cfg.DATA_OUT_DIR / "raw_epidemic_data.csv")
    processor.write_matching_log(cfg.DATA_OUT_DIR / "column_matching_log.txt")
    daily = processor.compute_daily_states(cfg.HUBEI_POPULATION, cfg.INCUBATION_WINDOW_DAYS)
    if daily is None:
        notes.append("daily S/E/I/R states could not be computed")
        return None
    processor.save_standardized_files(daily, cfg.DATA_OUT_DIR)
    notes.extend(processor.quality_issues)

    estimates = run_estimation(daily, cfg.HUBEI_POPULATION, r=configs["SEIR"]["r"])
    write_parameter_estimation(cfg.RESULTS_DIR / "parameter_estimation.txt", estimates,
                               cfg.HUBEI_POPULATION, str(cfg.EPIDEMIC_DATA_FILE))
    metrics = compare_models_on_data(estimates)
    write_model_comparison(cfg.RESULTS_DIR / "model_comparison.txt", metrics)

    first = estimates["SIR"]
    t = first["t"]
    observed = {"I": first["observed"]["I"], "R": first["observed"]["R"]}
    plot_fit(t, observed, {k: v["predicted"] for k, v in estimates.items()},
             cfg.IMAGES_DIR / "data_fit.png")
    return {"estimates": estimates, "metrics": metrics,
            "mapping_accuracy": processor.mapping_accuracy}


# ----------------------------------------------------------------- analyses
def run_latent(notes: list):
    results = compare_latent_infectiousness()
    write_latent_comparison(cfg.RESULTS_DIR / "latent_period_comparison.txt", results)
    return results


def run_sensitivity(notes: list):
    df = run_sensitivity_analysis(perturbation_percent=10.0)
    write_sensitivity_outputs(df, cfg.RESULTS_DIR / "sensitivity_analysis.csv",
                              cfg.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    from analysis import sensitivity_summary_lines
    return sensitivity_summary_lines(df)


def run_isolation(conf: dict):
    comparison = compare_isolation(conf)
    plot_isolation_comparison(comparison["time"], comparison["baseline"],
                              comparison["isolation"],
                              cfg.IMAGES_DIR / "isolation_comparison.png")
    write_isolation_comparison(cfg.RESULTS_DIR / "isolation_comparison.txt", comparison)
    return comparison


def run_spatial(conf: dict, notes: list):
    """Run spatial strategies; render the full-isolation baseline as animation frames."""
    results = compare_spatial_strategies(base_config=conf)
    write_spatial_inhibition(cfg.RESULTS_DIR / "spatial_isolation_inhibition.txt", results)

    main_name = "full_isolation"
    main_entry = results[main_name]
    res = main_entry["result"]
    grid = int(conf["grid_size"])
    plot_spatial_timeseries(res["time"], res, cfg.IMAGES_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(res["snapshots"], cfg.SPATIAL_FRAMES_DIR, grid)
    summary = {name: spatial_stats(entry["result"], entry["population"])
               for name, entry in results.items()}
    return summary


# ----------------------------------------------------------------- driver
def run_all() -> int:
    cfg.ensure_output_dirs()
    configs = _load_configs()
    np.random.seed(cfg.RANDOM_SEED)
    notes: list = []
    ctx: dict = {"notes": notes}

    _attempt("SI model", notes, lambda: run_si(configs["SI"]))
    sir = _attempt("SIR model", notes, lambda: run_sir(configs["SIR"]))
    if sir is not None:
        ctx["sir_r0"] = sir[0].basic_reproduction_number
    seir = _attempt("SEIR model", notes, lambda: run_seir(configs["SEIR"]))
    if seir is not None:
        ctx["seir_r0"] = seir[1]["R0_basic"]

    data_ctx = _attempt("data pipeline", notes, lambda: run_data_pipeline(configs, notes))
    if data_ctx:
        ctx.update(data_ctx)

    ctx["latent"] = _attempt("latent period comparison", notes, lambda: run_latent(notes))
    ctx["sensitivity_lines"] = _attempt("sensitivity analysis", notes,
                                        lambda: run_sensitivity(notes))
    ctx["isolation"] = _attempt("isolation SEIR", notes,
                                lambda: run_isolation(configs["ISOLATION_SEIR"]))
    ctx["spatial"] = _attempt("spatial model", notes,
                              lambda: run_spatial(configs["SPATIAL"], notes))

    write_analysis_summary(cfg.REPORTS_DIR / "analysis_summary.txt", ctx)
    failures = [n for n in notes if "failed" in n]
    logger.info("pipeline finished; outputs in %s", cfg.OUTPUT_DIR)
    return 1 if failures else 0


def main(argv=None) -> int:
    args = parse_args(argv)
    setup_logging(args.verbose)
    try:
        return run_all()
    except KeyboardInterrupt:
        logger.error("interrupted by user")
        return 130


if __name__ == "__main__":
    sys.exit(main())
