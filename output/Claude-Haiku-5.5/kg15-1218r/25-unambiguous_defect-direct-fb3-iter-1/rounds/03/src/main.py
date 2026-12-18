"""Main entry point: runs every model, the real-data pipeline and the evaluation studies.

Usage (from the project root):
    python src/main.py [--config config/default_config.json] [--no-frames]
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime

import numpy as np

from config import (
    DEFAULT_CONFIG,
    DEFAULT_CONFIG_PATH,
    FRAMES_DIR,
    IMAGES_DIR,
    OUT_DATA_DIR,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_directories,
    load_config,
    save_config,
)
from data_processing import DataProcessor
from evaluation import (
    compare_models,
    latent_period_comparison,
    run_sensitivity_analysis,
    spatial_isolation_strategies,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from validation import check_result_consistency
import visualization as viz

logger = logging.getLogger("epidemic")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic study")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--no-frames", action="store_true",
                        help="skip writing spatial animation frames")
    return parser.parse_args(argv)


def setup_logging(log_path):
    """Log to the console and to output/reports/run_log.txt."""
    handlers = [logging.StreamHandler(sys.stdout)]
    try:
        handlers.append(logging.FileHandler(log_path, mode="w", encoding="utf-8"))
    except OSError as exc:
        print(f"warning: cannot open log file {log_path}: {exc}")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def step_classic_models(cfg):
    """SI, SIR (with edge-case checks) and SEIR simulations."""
    lines = []

    si = SIModel(cfg["si"])
    res = si.run_simulation()
    viz.plot_si_result(res, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    check_result_consistency(res, ["S", "I"], si.N, "SI model")
    lines.append(f"SI: final infectious = {res['I'][-1]:.2f} of N = {si.N:.0f}")

    sir = SIRModel(cfg["sir"])
    res = sir.run_simulation()
    viz.plot_sir_result(res, os.path.join(IMAGES_DIR, "SIR_model_result.png"),
                        sir.basic_reproduction_number)
    check_result_consistency(res, ["S", "I", "R"], sir.N, "SIR model")
    lines.append(f"SIR: R0 = beta/gamma = {sir.basic_reproduction_number:.3f}, "
                 f"peak infectious = {np.max(res['I']):.2f}")

    edge_cases = (
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
    )
    for label, override in edge_cases:
        try:
            SIRModel({**cfg["sir"], **override}).run_simulation()
            lines.append(f"SIR edge case ({label}): accepted")
        except ValueError as exc:
            lines.append(f"SIR edge case ({label}): rejected with ValueError: {exc}")

    seir = SEIRModel(cfg["seir"])
    res = seir.run_simulation()
    viz.plot_seir_result(res, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    check_result_consistency(res, ["S", "E", "I", "R"], seir.N, "SEIR model")
    summary_path = os.path.join(OUT_DATA_DIR, "seir_summary.txt")
    os.makedirs(OUT_DATA_DIR, exist_ok=True)
    peak = int(np.argmax(res["I"]))
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write(f"N = {seir.N:.0f}\n")
        handle.write(f"R0_basic = {res['R0_basic']:.4f}\n")
        handle.write(f"peak infectious = {res['I'][peak]:.2f} on day {peak}\n")
        handle.write(f"final recovered = {res['R'][-1]:.2f}\n")
    lines.append(f"SEIR: R0 = {res['R0_basic']:.3f}, peak infectious = {res['I'][peak]:.2f} "
                 f"on day {peak}; summary in {summary_path}")
    return lines


def step_real_data(cfg):
    """Load the Hubei data, derive S/E/I/R, estimate parameters and compare models."""
    est_cfg = cfg["estimation"]
    population = float(est_cfg["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        return [f"Raw data could not be loaded from {RAW_DATA_PATH}; real-data steps skipped."]
    processor.write_match_log(os.path.join(REPORTS_DIR, "data_matching_log.txt"))
    daily = processor.compute_daily_states(population, est_cfg["latent_days"])
    processor.save_daily_files(daily, OUT_DATA_DIR)

    I = np.asarray(daily["I"], dtype=float)
    R = np.asarray(daily["R"], dtype=float)
    E = np.asarray(daily["E"], dtype=float)
    t = np.arange(I.size, dtype=float)

    estimator = ParameterEstimator(population)
    si_fit = estimator.fit_si(t, I)
    sir_fit = estimator.fit_sir(t, I, R)
    seir_fit = estimator.fit_seir(t, I, R, E)
    write_estimation_report(
        [si_fit, sir_fit, seir_fit],
        os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
        population,
    )
    rows = compare_models(
        daily, population, est_cfg["train_fraction"],
        os.path.join(RESULTS_DIR, "model_comparison.txt"),
    )
    lines = [
        f"Data rows: {I.size}; column mapping: {processor.column_mapping}",
        f"SIR fit: beta = {sir_fit['params']['beta']:.4g}, gamma = {sir_fit['params']['gamma']:.4g}, "
        f"R0 = {sir_fit['derived']['R0']:.3f}, RMSE(scaled) = {sir_fit['rmse_scaled']:.4g}",
        f"SEIR fit: beta = {seir_fit['params']['beta']:.4g}, sigma = {seir_fit['params']['sigma']:.4g}, "
        f"gamma = {seir_fit['params']['gamma']:.4g}, RMSE(scaled) = {seir_fit['rmse_scaled']:.4g}",
        f"SI fit: beta = {si_fit['params']['beta']:.4g}, RMSE(scaled) = {si_fit['rmse_scaled']:.4g}",
    ]
    best = min(rows, key=lambda r: r["I_test_mse"] if np.isfinite(r["I_test_mse"]) else np.inf)
    lines.append(f"Best model on held-out infectious series: {best['model']}")
    return lines


def step_isolation(cfg):
    """Seven-compartment isolation model with and without isolation measures."""
    iso_cfg = cfg["isolation_seir"]
    model = IsolationSEIRModel(iso_cfg)
    model.solve_ode()
    baseline = IsolationSEIRModel({**iso_cfg, "q": 0.0, "lambda_val": 0.0})
    baseline.solve_ode()
    viz.plot_isolation_comparison(baseline, model,
                                  os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    total = float(model.N)
    check_result_consistency(
        {k: getattr(model, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")},
        ["S", "E", "I", "Sq", "Eq", "H", "R"], total, "isolation SEIR",
    )
    base_peak = float(np.max(baseline.I))
    iso_peak = float(np.max(model.I))
    reduction = (base_peak - iso_peak) / max(base_peak, 1e-12) * 100.0
    return [
        f"Peak infectious without isolation: {base_peak:.2f}",
        f"Peak infectious with isolation: {iso_peak:.2f} (reduction {reduction:.2f}%)",
        f"Final recovered without isolation: {baseline.R[-1]:.2f}; with isolation: {model.R[-1]:.2f}",
        f"Peak hospitalised with isolation: {float(np.max(model.H)):.2f}",
    ]


def step_spatial(cfg, frames):
    """Spatial Brownian-motion model, time series, animation frames and isolation strategies."""
    sp_cfg = cfg["spatial"]
    model = SpatialBrownianModel(sp_cfg)
    res = model.run_simulation(record_snapshots=frames)
    viz.plot_spatial_timeseries(res, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    peak = int(np.argmax(res["I"]))
    lines = [
        f"Individuals: {model.num_individuals} on a {model.grid_size}x{model.grid_size} grid",
        f"Peak infectious = {res['I'][peak]:.0f} on day {peak}; "
        f"final recovered = {res['R'][-1]:.0f}; max isolated = {int(np.max(res['isolated']))}",
    ]
    if frames:
        paths = viz.save_spatial_frames(model.snapshots, model.grid_size, FRAMES_DIR)
        lines.append(f"Saved {len(paths)} spatial animation frames to {FRAMES_DIR}")
    outcomes = spatial_isolation_strategies(sp_cfg)
    lines.append("Isolation strategies (common seed):")
    for name, out in outcomes.items():
        lines.append(f"  {name}: peak infectious = {out['peak_infected']:.0f} on day "
                     f"{out['peak_day']}, final recovered = {out['final_recovered']:.0f}, "
                     f"max isolated = {out['max_isolated']:.0f}")
    return lines


def step_sensitivity(cfg):
    """Parameter sensitivity of the SEIR model."""
    df = run_sensitivity_analysis(
        cfg["seir"], cfg["sensitivity"]["factors"],
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )
    lines = [f"Sensitivity cases evaluated: {len(df)}"]
    if not df.empty:
        top = df.assign(abs_el=df["elasticity_peak"].abs()).groupby("parameter")["abs_el"].mean()
        lines.append("Mean |elasticity| of peak infected: " +
                     ", ".join(f"{k}={v:.3f}" for k, v in top.sort_values(ascending=False).items()))
    return lines


def step_latent(cfg):
    """Infectiousness during the latent period."""
    levels = cfg["latent_period"]["infectivity_levels"]
    results = latent_period_comparison(
        cfg["seir"], levels, os.path.join(RESULTS_DIR, "latent_period_comparison.txt"),
    )
    return [f"latent_infectivity={lvl}: peak infected = {m['peak_infected']:.2f}, "
            f"final size = {m['final_size_fraction']:.4f}" for lvl, m in results]


def write_analysis_summary(sections):
    """Write output/reports/analysis_summary.txt from the collected section texts."""
    lines = [
        "Analysis summary",
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    path = os.path.join(REPORTS_DIR, "analysis_summary.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path


def run_step(title, func, sections):
    """Run one pipeline step; failures are recorded and do not stop the program."""
    try:
        body = func()
    except Exception as exc:  # keep the remaining steps running
        logger.exception("step '%s' failed", title)
        body = [f"FAILED: {exc}"]
    sections.append((title, body))


def main(argv=None):
    args = parse_args(argv)
    ensure_directories()
    setup_logging(os.path.join(REPORTS_DIR, "run_log.txt"))
    if not os.path.exists(DEFAULT_CONFIG_PATH):
        save_config(DEFAULT_CONFIG_PATH, DEFAULT_CONFIG)
    cfg = load_config(args.config)

    sections = []
    run_step("1. Classic models (SI, SIR, SEIR)", lambda: step_classic_models(cfg), sections)
    run_step("2. Real data modelling and verification", lambda: step_real_data(cfg), sections)
    run_step("3. Isolation SEIR model", lambda: step_isolation(cfg), sections)
    run_step("4. Spatial Brownian-motion model",
             lambda: step_spatial(cfg, frames=not args.no_frames), sections)
    run_step("5. Sensitivity analysis", lambda: step_sensitivity(cfg), sections)
    run_step("6. Latent-period infectiousness", lambda: step_latent(cfg), sections)

    path = write_analysis_summary(sections)
    logger.info("analysis summary written to %s", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
