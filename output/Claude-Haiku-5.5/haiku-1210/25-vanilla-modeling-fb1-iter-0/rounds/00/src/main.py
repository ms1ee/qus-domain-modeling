"""Main entry point: runs all models, data pipelines, evaluations and reports.

Usage:
    python src/main.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Callable, Dict, List

import numpy as np

from config import CONFIG_PATH, PROJECT_ROOT, load_config, save_config
from data_processing import DataProcessor
from model_evaluation import (
    compare_isolation,
    compare_latent_period,
    compare_models,
    run_sensitivity,
    spatial_inhibition,
    summarize_epidemic,
    summarize_spatial,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_files,
)
from models.isolation_seir_model import baseline_without_isolation  # noqa: F401
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from report import build_analysis_report
from visualization import (
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401

logger = logging.getLogger("epidemic")

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
RAW_DATA_PATH = PROJECT_ROOT / "data" / "epidemic_data.xlsx"


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def ensure_output_dirs() -> None:
    for directory in (IMAGES_DIR, FRAMES_DIR, DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


# ----------------------------------------------------------------- model steps
def step_si(cfg: dict, state: dict) -> None:
    model = SIModel(cfg["si"])
    result = model.run_simulation()
    plot_si(result, IMAGES_DIR / "SI_model_result.png")
    state["si"] = summarize_epidemic(result["I"], result["S"], model.N)
    logger.info("SI model finished: %s", state["si"])


def step_sir(cfg: dict, state: dict) -> None:
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    plot_sir(result, IMAGES_DIR / "SIR_model_result.png")
    info = summarize_epidemic(result["I"], result["S"], model.N)
    info["R0"] = model.basic_reproduction_number
    state["sir"] = info
    logger.info("SIR model finished: R0=%.3f", model.basic_reproduction_number)


def step_seir(cfg: dict, state: dict) -> None:
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    plot_seir(result, IMAGES_DIR / "SEIR_model_result.png")
    info = summarize_epidemic(result["I"], result["S"], model.N)
    info["R0"] = result["R0_basic"]
    state["seir"] = info

    lines = [
        "SEIR model summary",
        f"N = {model.N}, beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}, "
        f"r = {model.r}, days = {model.days}",
        f"Basic reproduction number R0 = beta*r/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious: {info['peak_infected']:.2f} on day {info['peak_day']}",
        f"Final epidemic size: {info['final_size']:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]
    (DATA_DIR / "seir_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ----------------------------------------------------------------- data steps
def step_data(cfg: dict, state: dict) -> None:
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("real data could not be loaded from %s; data-based steps skipped", RAW_DATA_PATH)
        processor.write_match_log(RESULTS_DIR / "column_mapping_log.txt")
        return
    processor.write_match_log(RESULTS_DIR / "column_mapping_log.txt")
    population = cfg["data"]["population"]
    processor.preprocess(population, cfg["data"]["latency_days"])
    processor.save_processed(DATA_DIR)
    state["observed"] = processor.get_observed_series()
    state["population"] = population
    logger.info("processed %d days of data", len(state["observed"]["I"]))


def _require_observed(state: dict) -> Dict[str, np.ndarray]:
    observed = state.get("observed")
    if observed is None:
        raise RuntimeError("observed data are not available")
    return observed


def step_estimation(cfg: dict, state: dict) -> None:
    observed = _require_observed(state)
    N = state["population"]
    est_cfg = cfg["estimation"]
    estimator = ParameterEstimator(est_cfg["algorithm"], est_cfg["tolerance"])
    fits: List[dict] = []
    for name in ("SI", "SIR", "SEIR"):
        try:
            fits.append(estimator.fit(name, observed, N))
        except ValueError as exc:
            logger.error("parameter estimation for %s failed: %s", name, exc)
    write_estimation_report(fits, RESULTS_DIR / "parameter_estimation.txt")
    state["fits"] = fits


def step_comparison(cfg: dict, state: dict) -> None:
    observed = _require_observed(state)
    estimator = ParameterEstimator(cfg["estimation"]["algorithm"], cfg["estimation"]["tolerance"])
    comparison = compare_models(
        observed, state["population"], estimator, cfg["estimation"]["train_fraction"]
    )
    write_model_comparison(comparison, RESULTS_DIR / "model_comparison.txt")
    state["comparison"] = comparison


def step_latent(cfg: dict, state: dict) -> None:
    rows = compare_latent_period(cfg["seir"], cfg["latent_period"]["infectiousness_factor"])
    write_latent_comparison(rows, RESULTS_DIR / "latent_period_comparison.txt")
    state["latent"] = rows


def step_sensitivity(cfg: dict, state: dict) -> None:
    df, summary = run_sensitivity(cfg["seir"], cfg["sensitivity"]["perturbations"])
    write_sensitivity_files(
        df,
        summary,
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    state["sensitivity"] = summary


# ------------------------------------------------------------- isolation step
def step_isolation(cfg: dict, state: dict) -> None:
    result = compare_isolation(cfg["isolation"])
    plot_isolation_comparison(result["baseline"], result["isolation"], IMAGES_DIR / "isolation_comparison.png")
    state["isolation"] = result


# ------------------------------------------------------------- spatial step
def step_spatial(cfg: dict, state: dict) -> None:
    spatial_cfg = cfg["spatial"]
    population = int(spatial_cfg["num_individuals"])

    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation()
    save_spatial_frames(result["frames"], spatial_cfg["grid_size"], FRAMES_DIR)
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")

    no_iso_cfg = dict(spatial_cfg)
    no_iso_cfg["v1"] = 0.0
    no_iso_cfg["v2"] = 0.0
    baseline = SpatialBrownianModel(no_iso_cfg).run_simulation()

    with_metrics = summarize_spatial(result, population)
    without_metrics = summarize_spatial(baseline, population)
    state["spatial"] = {
        "with_isolation": with_metrics,
        "without_isolation": without_metrics,
        "inhibition": spatial_inhibition(with_metrics, without_metrics),
    }


# ------------------------------------------------------------------ report
def step_report(cfg: dict, state: dict) -> None:
    build_analysis_report(state, REPORTS_DIR / "analysis_summary.txt")


def load_or_create_config() -> dict:
    if not CONFIG_PATH.exists():
        save_config(load_config(CONFIG_PATH), CONFIG_PATH)
        logger.info("default configuration written to %s", CONFIG_PATH)
    return load_config(CONFIG_PATH)


def main() -> int:
    setup_logging()
    ensure_output_dirs()
    cfg = load_or_create_config()
    state: dict = {}

    steps: List[tuple] = [
        ("SI model", step_si),
        ("SIR model", step_sir),
        ("SEIR model", step_seir),
        ("real data pipeline", step_data),
        ("parameter estimation", step_estimation),
        ("model comparison", step_comparison),
        ("latent period comparison", step_latent),
        ("sensitivity analysis", step_sensitivity),
        ("isolation SEIR model", step_isolation),
        ("spatial Brownian model", step_spatial),
        ("analysis report", step_report),
    ]

    failures: List[str] = []
    for label, step in steps:
        logger.info("=== %s ===", label)
        try:
            step(cfg, state)
        except Exception as exc:  # keep going so that other outputs are still produced
            logger.exception("step '%s' failed: %s", label, exc)
            failures.append(label)

    if failures:
        logger.error("completed with failures: %s", ", ".join(failures))
        return 1
    logger.info("all steps completed; outputs written to %s", OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
