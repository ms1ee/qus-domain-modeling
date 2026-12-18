"""Main entry point: runs all models, the real-data pipeline, the spatial
simulation and the analysis, and writes every output file.

Usage:  python src/main.py [--config path/to/config.json]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
PROJECT_ROOT = os.path.dirname(SRC_DIR)

import numpy as np  # noqa: E402

from analysis import (  # noqa: E402
    compare_latent_infectiousness,
    compare_models,
    run_sensitivity,
    write_analysis_summary,
)
from config import load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.common import merge_config  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (  # noqa: E402
    SpatialBrownianModel,
    compare_isolation_strategies,
    set_random_seed,
)
from parameter_estimation import estimate_all, write_estimation_report  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def build_output_dirs() -> dict:
    """Create the output directory tree described in the PRD and return its paths."""
    output = os.path.join(PROJECT_ROOT, "output")
    dirs = {
        "output": output,
        "images": os.path.join(output, "images"),
        "frames": os.path.join(output, "images", "spatial_spread_frames"),
        "data": os.path.join(output, "data"),
        "results": os.path.join(output, "results"),
        "reports": os.path.join(output, "reports"),
        "config": os.path.join(PROJECT_ROOT, "config"),
    }
    for path in dirs.values():
        os.makedirs(path, exist_ok=True)
    return dirs


def _to_dict(model, keys):
    return {k: np.asarray(getattr(model, k)) for k in keys}


def run_classic_models(cfg: dict, dirs: dict) -> dict:
    """SI, SIR and SEIR models with plots and edge-case demonstrations."""
    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si(si_result, os.path.join(dirs["images"], "SI_model_result.png"))
    logger.info("SI model: final infected = %.2f", si_result["I"][-1])

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, os.path.join(dirs["images"], "SIR_model_result.png"))
    logger.info("SIR model: R0 = %.3f", sir_model.basic_reproduction_number)

    # Edge-case handling: gamma = 0 is valid, negative beta is rejected cleanly.
    for label, override in (("gamma=0", {"gamma": 0.0}), ("negative beta", {"beta": -0.05})):
        try:
            demo = SIRModel(merge_config(cfg["sir"], override)).run_simulation()
            logger.info("Edge case '%s' handled: final I = %.2f", label, demo["I"][-1])
        except ValueError as exc:
            logger.warning("Edge case '%s' rejected: %s", label, exc)

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, os.path.join(dirs["images"], "SEIR_model_result.png"))
    with open(os.path.join(dirs["data"], "seir_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("SEIR model summary\n")
        fh.write(f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}\n")
        fh.write(f"Peak infected = {seir_result['I'].max():.4f} "
                 f"on day {int(np.argmax(seir_result['I']))}\n")
        fh.write(f"Final recovered = {seir_result['R'][-1]:.4f}\n")
    return {"sir_r0": sir_model.basic_reproduction_number, "seir": seir_result}


def run_real_data(cfg: dict, dirs: dict):
    """Load Hubei data, write processed files, and estimate parameters.

    Returns (estimates, daily DataFrame) or (None, None) if data cannot be used.
    """
    proc = DataProcessor()
    raw_path = os.path.join(PROJECT_ROOT, cfg["data"]["raw_path"])
    if not proc.load_raw_data(raw_path):
        logger.error("Real-data modelling skipped: could not load '%s'", raw_path)
        return None, None
    logger.info("Column mapping accuracy: %.0f%%", proc.mapping_accuracy * 100)
    for issue in proc.integrity_issues:
        logger.warning("Data integrity: %s", issue)

    proc.save_raw_csv(os.path.join(dirs["data"], "raw_epidemic_data.csv"))
    population = cfg["data"]["population"]
    daily = proc.compute_daily_series(population)
    proc.write_processed_files(dirs["data"], daily)

    S = daily["S"].to_numpy(dtype=float)
    E = daily["E"].to_numpy(dtype=float)
    I = daily["I"].to_numpy(dtype=float)
    R = daily["R"].to_numpy(dtype=float)
    estimates = estimate_all(S, E, I, R, population)
    write_estimation_report(
        os.path.join(dirs["results"], "parameter_estimation.txt"),
        estimates, population, len(I),
    )
    return estimates, daily


def run_isolation(cfg: dict, dirs: dict) -> list:
    """Isolation SEIR model with and without isolation measures."""
    after = IsolationSEIRModel(cfg["isolation"])
    after.solve_ode()
    before_cfg = merge_config(cfg["isolation"], {
        "q": 0.0, "alpha": 0.0, "lambda_val": 0.0, "deltaH": 0.0,
    })
    before = IsolationSEIRModel(before_cfg)
    before.solve_ode()

    keys = ("time", "S", "E", "I", "R", "Sq", "Eq", "H")
    before_d = _to_dict(before, keys)
    after_d = _to_dict(after, keys)
    plot_isolation_comparison(before_d, after_d, os.path.join(dirs["images"], "isolation_comparison.png"))
    lines = [
        f"Peak infected without isolation: {before_d['I'].max():.2f}",
        f"Peak infected with isolation: {after_d['I'].max():.2f}",
        f"Final recovered without isolation: {before_d['R'][-1]:.2f}",
        f"Final recovered with isolation: {after_d['R'][-1]:.2f}",
    ]
    return lines


def run_spatial(cfg: dict, dirs: dict) -> list:
    """Spatial Brownian model: time series, animation frames and strategy comparison."""
    set_random_seed(cfg.get("seed", 42))
    model = SpatialBrownianModel(cfg["spatial"])
    history = model.run_simulation()
    plot_spatial_timeseries(history, os.path.join(dirs["images"], "spatial_brownian_timeseries.png"))
    frames = save_spatial_frames(model.snapshots, model.grid_size,
                                 model.distance_threshold, dirs["frames"])
    logger.info("Saved %d spatial frames", len(frames))

    strategies = {
        "no_isolation": {"v1": 0.0, "v2": 0.0},
        "exposed_isolation_only": {"v2": 0.0},
        "infectious_isolation_only": {"v1": 0.0},
        "full_isolation": {},
    }
    set_random_seed(cfg.get("seed", 42))
    results = compare_isolation_strategies(cfg["spatial"], strategies)
    lines = ["Spatial isolation strategy comparison", ""]
    n_total = cfg["spatial"]["num_individuals"]
    for name, hist in results.items():
        peak = float(hist["I"].max())
        ever = float(n_total - hist["S"][-1])
        lines.append(f"{name}: peak infected = {peak:.1f}, "
                     f"total ever infected = {ever:.1f}, "
                     f"final isolated = {hist['isolated'][-1]:.0f}")
    base = results["no_isolation"]["I"].max()
    full = results["full_isolation"]["I"].max()
    if base > 0:
        lines.append(f"Peak reduction by full isolation: {100 * (1 - full / base):.1f}%")
    with open(os.path.join(dirs["results"], "spatial_isolation_strategies.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--config", default=None, help="optional JSON configuration file")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    dirs = build_output_dirs()
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as exc:
        logger.error("Configuration error: %s", exc)
        return 1
    save_config(cfg, os.path.join(dirs["config"], "model_config.json"))

    report_sections = []
    try:
        classic = run_classic_models(cfg, dirs)
        report_sections.append(("Classic models", [
            f"SIR basic reproduction number R0 = {classic['sir_r0']:.4f}",
            f"SEIR basic reproduction number R0 = {classic['seir']['R0_basic']:.4f}",
        ]))
    except ValueError as exc:
        logger.error("Classic model run failed: %s", exc)
        return 1

    estimates, daily = None, None
    try:
        estimates, daily = run_real_data(cfg, dirs)
    except (ValueError, KeyError) as exc:
        logger.error("Real-data pipeline failed: %s", exc)
    if estimates is not None:
        est_lines = []
        for name, est in estimates.items():
            params = ", ".join(f"{k}={v:.4f}" for k, v in est["parameters"].items())
            est_lines.append(f"{name}: {params} (converged={est['success']})")
        report_sections.append(("Parameter estimation", est_lines))

    try:
        report_sections.append(("Isolation mechanism", run_isolation(cfg, dirs)))
    except ValueError as exc:
        logger.error("Isolation model failed: %s", exc)

    try:
        report_sections.append(("Spatial Brownian model", run_spatial(cfg, dirs)))
    except ValueError as exc:
        logger.error("Spatial model failed: %s", exc)

    try:
        _, elasticities = run_sensitivity(
            cfg["seir"], cfg["sensitivity"]["factors"],
            os.path.join(dirs["results"], "sensitivity_analysis.csv"),
            os.path.join(dirs["results"], "sensitivity_analysis_summary.txt"),
        )
        sens_lines = [f"{p}: elasticity(peak_infected) = {e['peak_infected']:.4f}"
                      for p, e in elasticities.items()]
        report_sections.append(("Sensitivity analysis", sens_lines))
    except ValueError as exc:
        logger.error("Sensitivity analysis failed: %s", exc)

    if estimates is not None and daily is not None:
        comparison = compare_models(
            estimates,
            daily["I"].to_numpy(dtype=float),
            daily["R"].to_numpy(dtype=float),
            os.path.join(dirs["results"], "model_comparison.txt"),
        )
        pred_lines = [f"{name}: MSE_I = {m['MSE_I']:.4f}, MAE_I = {m['MAE_I']:.4f}"
                      for name, m in comparison["metrics"].items()]
        report_sections.append(("Prediction accuracy", pred_lines))
        report_sections.append(("Model comparison conclusions", [
            f"Best model on infected counts: {comparison['best_model']}",
        ]))
    else:
        report_sections.append(("Prediction accuracy", [
            "Real data unavailable; model comparison skipped.",
        ]))

    try:
        latent = compare_latent_infectiousness(
            cfg["seir"], os.path.join(dirs["results"], "latent_period_comparison.txt"))
        report_sections.append(("Latent-period infectiousness", [
            f"{k}: final recovered = {v['final_recovered']:.2f}" for k, v in latent.items()
        ]))
    except ValueError as exc:
        logger.error("Latent period comparison failed: %s", exc)

    write_analysis_summary(os.path.join(dirs["reports"], "analysis_summary.txt"), report_sections)
    logger.info("All outputs written to %s", dirs["output"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
