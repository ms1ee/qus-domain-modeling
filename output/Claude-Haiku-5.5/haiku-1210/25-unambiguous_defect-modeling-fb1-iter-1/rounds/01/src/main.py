"""Main entry point: runs all models, the data pipeline, spatial simulation and evaluation.

Usage:
    python src/main.py [--config config/model_parameters.json] [--log-level INFO]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    CONFIG_PATH, DEFAULT_CONFIG, FRAMES_DIR, IMAGES_DIR, PROCESSED_DIR, RAW_DATA_PATH,
    REPORTS_DIR, RESULTS_DIR, ensure_output_dirs, load_config, save_config,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_model_predictions, run_latent_period_comparison, run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import (  # noqa: E402
    ISOLATION_STRATEGIES, SpatialBrownianModel,
)
from parameter_estimation import (  # noqa: E402
    fit_seir, fit_sir, simulate_seir_series, simulate_sir_series,
    write_parameter_estimation,
)
from plotting import (  # noqa: E402
    plot_isolation_comparison, plot_seir, plot_si, plot_sir, plot_spatial_frame,
    plot_spatial_timeseries,
)
from reporting import write_analysis_summary  # noqa: E402
from validation import check_result_consistency  # noqa: E402

LOGGER = logging.getLogger("main")


def _ode_to_dict(model):
    """Collect the arrays of a solved IsolationSEIRModel into a dictionary."""
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}


def _path(directory, name):
    return os.path.join(directory, name)


def stage_si(cfg):
    """Run the SI model and plot it (PRD 2.1)."""
    result = SIModel(cfg["si"]).run_simulation()
    plot_si(result, _path(IMAGES_DIR, "SI_model_result.png"))
    return [f"final infectious = {result['I'][-1]:.2f}",
            f"peak infectious = {np.max(result['I']):.2f}",
            "output: images/SI_model_result.png"]


def stage_sir(cfg):
    """Run the SIR model, plot it, and demonstrate handling of unusual parameters."""
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    plot_sir(result, _path(IMAGES_DIR, "SIR_model_result.png"))
    lines = [f"basic reproduction number R0 = beta/gamma = "
             f"{model.basic_reproduction_number:.4f}",
             f"peak infectious = {np.max(result['I']):.2f}",
             "output: images/SIR_model_result.png"]
    for label, override in (("zero recovery rate", {"gamma": 0.0}),
                            ("negative transmission rate", {"beta": -0.05})):
        try:
            alt = SIRModel({**cfg["sir"], **override})
            alt.run_simulation()
            lines.append(f"{label}: accepted, R0 = {alt.basic_reproduction_number}")
        except ValueError as exc:
            lines.append(f"{label}: rejected with ValueError ({exc})")
    return lines


def stage_seir(cfg):
    """Run the SEIR model, plot it and write the summary file (PRD 2.1)."""
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    plot_seir(result, _path(IMAGES_DIR, "SEIR_model_result.png"))
    issues = check_result_consistency(result, population=model.N)
    peak_idx = int(np.argmax(result["I"]))
    summary_lines = [
        "SEIR model summary",
        f"R0_basic: {result['R0_basic']:.4f}",
        f"peak infectious: {result['I'][peak_idx]:.2f} on day {int(result['time'][peak_idx])}",
        f"final recovered: {result['R'][-1]:.2f}",
        f"consistency issues: {issues if issues else 'none'}",
    ]
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    with open(_path(PROCESSED_DIR, "seir_summary.txt"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(summary_lines) + "\n")
    return summary_lines[1:4] + ["output: images/SEIR_model_result.png"]


def stage_data(cfg):
    """Load real data, derive S/E/I/R, estimate parameters and compare predictions."""
    data_cfg = cfg["data"]
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        return (["data file could not be loaded; data-based modelling skipped"]
                + processor.match_log)
    population = float(data_cfg["population"])
    compartments = processor.compute_compartments(population, data_cfg["latent_days"])
    files = processor.save_standard_files(PROCESSED_DIR)
    issues = check_result_consistency(
        {k: compartments[k].to_numpy() for k in ("S", "E", "I", "R")}, population)
    observed_i = compartments["I"].to_numpy(dtype=float)
    observed_r = compartments["R"].to_numpy(dtype=float)
    method = data_cfg.get("estimation_method", "least_squares")
    sir_fit = fit_sir(observed_i, observed_r, population, method)
    seir_fit = fit_seir(observed_i, observed_r, population, method)
    notes = processor.match_log + [f"consistency issues: {issues if issues else 'none'}"]
    write_parameter_estimation(_path(RESULTS_DIR, "parameter_estimation.txt"),
                               [sir_fit, seir_fit], notes)

    n_pts = len(observed_i)
    sir_pred = simulate_sir_series(sir_fit["params"]["beta"], sir_fit["params"]["gamma"],
                                   population, max(observed_i[0], 1.0),
                                   max(observed_r[0], 0.0), n_pts)
    seir_pred = simulate_seir_series(seir_fit["params"]["beta"],
                                     seir_fit["params"]["sigma"],
                                     seir_fit["params"]["gamma"], population, 0.0,
                                     max(observed_i[0], 1.0), max(observed_r[0], 0.0),
                                     n_pts)
    persistence = np.concatenate([[observed_i[0]], observed_i[:-1]])
    predictions = {"persistence": persistence}
    if sir_pred is not None:
        predictions["SIR"] = sir_pred["I"]
    if seir_pred is not None:
        predictions["SEIR"] = seir_pred["I"]
    rows = compare_model_predictions(observed_i, predictions,
                                     _path(RESULTS_DIR, "model_comparison.txt"))

    lines = [f"rows: {len(compartments)}, dates "
             f"{compartments['date'].min():%Y-%m-%d} to {compartments['date'].max():%Y-%m-%d}",
             f"standard files: {', '.join(os.path.basename(p) for p in files.values())}"]
    for fit in (sir_fit, seir_fit):
        params = ", ".join(f"{k}={v:.5g}" for k, v in fit["params"].items())
        lines.append(f"{fit['model']} fit: {params}; RMSE(I) = {fit['rmse_I']:.2f}; "
                     f"R0 = {fit['basic_reproduction_number']:.4f}")
    lines.extend(f"prediction {r['model']}: MSE = {r['mse']:.2f}, MAE = {r['mae']:.2f}"
                 for r in rows)
    lines.append(f"best prediction model: {rows[0]['model'] if rows else 'n/a'}")
    lines.append("log: " + "; ".join(processor.match_log[:4]) + " ...")
    return lines


def stage_isolation(cfg):
    """Run the seven-state isolation model with and without isolation (PRD 2.3)."""
    iso_cfg = cfg["isolation_seir"]
    baseline = IsolationSEIRModel({**iso_cfg, "q": 0.0, "lambda_val": 0.0, "deltaH": 0.0})
    baseline.solve_ode()
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()
    plot_isolation_comparison(_ode_to_dict(baseline), _ode_to_dict(isolated),
                              _path(IMAGES_DIR, "isolation_comparison.png"))
    peak_b, peak_i = float(np.max(baseline.I)), float(np.max(isolated.I))
    final_b, final_i = float(baseline.R[-1]), float(isolated.R[-1])
    reduction = (peak_b - peak_i) / peak_b * 100.0 if peak_b > 0 else float("nan")
    return [f"peak infectious: {peak_b:.2f} (no isolation) vs {peak_i:.2f} (isolation)",
            f"peak reduction: {reduction:.2f}%",
            f"final recovered: {final_b:.2f} vs {final_i:.2f}",
            f"mass conservation issues: "
            f"{check_result_consistency(_ode_to_dict(isolated), iso_cfg['N']) or 'none'}",
            "output: images/isolation_comparison.png"]


def stage_spatial(cfg):
    """Run the spatial Brownian model with and without isolation (PRD 2.4)."""
    sp_cfg = dict(cfg["spatial"])
    baseline = SpatialBrownianModel(dict(sp_cfg, v1=0.0, v2=0.0)).run_simulation()
    model = SpatialBrownianModel(sp_cfg)
    model.apply_strategy(ISOLATION_STRATEGIES["standard"])
    result = model.run_simulation()
    os.makedirs(FRAMES_DIR, exist_ok=True)
    for idx, snap in enumerate(result["snapshots"]):
        plot_spatial_frame(snap, sp_cfg["grid_size"], _path(FRAMES_DIR, f"frame_{idx}.png"),
                           title=f"day {snap['time']:.0f}")
    plot_spatial_timeseries(result, _path(IMAGES_DIR, "spatial_brownian_timeseries.png"),
                            baseline=baseline)
    n_pop = sp_cfg["num_individuals"]
    ever_base = n_pop - baseline["S"][-1]
    ever_iso = n_pop - result["S"][-1]
    return [f"frames saved: {len(result['snapshots'])} in images/spatial_spread_frames/",
            f"peak infectious: {np.max(baseline['I']):.0f} (no isolation) vs "
            f"{np.max(result['I']):.0f} (standard isolation)",
            f"total ever infected: {ever_base:.0f} (no isolation) vs {ever_iso:.0f} "
            f"(standard isolation)",
            f"max isolated individuals: {np.max(result['isolated']):.0f}",
            "output: images/spatial_brownian_timeseries.png"]


def stage_evaluation(cfg):
    """Sensitivity analysis and latent-period comparison (PRD 2.5)."""
    variations = cfg["sensitivity"]["variations"]
    results = run_sensitivity_analysis(
        cfg["seir"], _path(RESULTS_DIR, "sensitivity_analysis.csv"),
        _path(RESULTS_DIR, "sensitivity_analysis_summary.txt"), variations)
    rows = run_latent_period_comparison(cfg["seir"],
                                        _path(RESULTS_DIR, "latent_period_comparison.txt"))
    top = max((r for r in results if np.isfinite(r.impact_metric)),
              key=lambda r: abs(r.impact_metric), default=None)
    lines = [f"sensitivity runs: {len(results)}"]
    if top is not None:
        lines.append(f"largest effect: {top.parameter_name} at {top.variation_percent:+.0f}% "
                     f"changes the peak by {top.impact_metric:.2f}%")
    for row in rows:
        lines.append(f"{row['label']}: peak {row['peak_infectious']:.1f}, "
                     f"R0 {row['r0_basic']:.3f}")
    return lines


STAGES = [
    ("Classic model: SI", stage_si),
    ("Classic model: SIR", stage_sir),
    ("Classic model: SEIR", stage_seir),
    ("Real data modelling and verification", stage_data),
    ("Isolation SEIR model", stage_isolation),
    ("Spatial Brownian model", stage_spatial),
    ("Sensitivity and latent period analysis", stage_evaluation),
]


def main(argv=None):
    """Run every stage, collecting per-stage results; returns a process exit code."""
    parser = argparse.ArgumentParser(description="Infectious disease model pipeline")
    parser.add_argument("--config", default=CONFIG_PATH, help="JSON configuration file")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    args = parser.parse_args(argv)
    logging.basicConfig(level=args.log_level.upper(),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        ensure_output_dirs()
        if not os.path.isfile(args.config):
            save_config(DEFAULT_CONFIG, args.config)
            LOGGER.info("Default configuration written to %s", args.config)
        cfg = load_config(args.config)
    except OSError as exc:
        LOGGER.error("Initialisation failed: %s", exc)
        return 1

    sections = []
    failures = 0
    for title, stage in STAGES:
        try:
            lines = stage(cfg)
        except Exception as exc:  # one failing stage must not stop the whole run
            failures += 1
            LOGGER.exception("Stage '%s' failed", title)
            lines = [f"FAILED: {exc}"]
        sections.append((title, lines))

    try:
        write_analysis_summary(_path(REPORTS_DIR, "analysis_summary.txt"), sections)
    except OSError as exc:
        LOGGER.error("Could not write analysis summary: %s", exc)
        return 1
    LOGGER.info("Pipeline finished with %d failed stage(s)", failures)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
