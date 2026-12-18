"""Main entry point: runs every module and writes the project output structure.

Usage (from the project root)::

    python src/main.py [--root PROJECT_ROOT] [--log-level INFO]
"""

import argparse
import logging
import sys
import traceback

import numpy as np

from config import (DEFAULT_RUN_SETTINGS, build_paths, ensure_directories,
                    load_json_config, save_json, setup_logging)
from data_processing import DataProcessor, backup_raw_file
from model_evaluation import (check_result_consistency, compare_model_predictions,
                              latent_period_comparison, run_sensitivity_analysis,
                              run_spatial_strategy_analysis, write_latent_comparison,
                              write_model_comparison, write_sensitivity_csv,
                              write_sensitivity_summary)
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir, write_estimation_report
from report import build_analysis_sections, write_analysis_summary, write_seir_summary
from visualization import (plot_isolation_comparison, plot_seir_result,
                           plot_si_result, plot_sir_result, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("epidemic")


def run_si_model(paths, settings):
    """Run the SI model with PRD parameters and plot it."""
    model = SIModel()
    result = model.run_simulation()
    plot_si_result(result, paths["images"] / "SI_model_result.png")
    logger.info("SI model finished: final infected %.1f", result["I"][-1])
    return result


def run_sir_model(paths, settings):
    """Run the SIR model, plot it and demonstrate rejection of invalid parameters."""
    model = SIRModel()
    result = model.run_simulation()
    plot_sir_result(result, paths["images"] / "SIR_model_result.png")
    r0_value = model.basic_reproduction_number()
    logger.info("SIR model finished: R0 = %.3f, peak I = %.1f",
                r0_value, float(np.max(result["I"])))

    unusual_cases = [("zero recovery rate", {"gamma": 0.0}),
                     ("negative transmission rate", {"beta": -0.05})]
    for label, overrides in unusual_cases:
        try:
            cfg = dict(model.config)
            cfg.update(overrides)
            SIRModel(cfg).run_simulation()
            logger.warning("Unusual parameter case '%s' was accepted", label)
        except ValueError as exc:
            logger.info("Handled %s: %s", label, exc)
    return {"result": result, "R0": r0_value}


def run_seir_model(paths, settings):
    """Run the SEIR model, plot it and write the SEIR summary file."""
    model = SEIRModel()
    result = model.run_simulation()
    plot_seir_result(result, paths["images"] / "SEIR_model_result.png", result["R0_basic"])
    write_seir_summary(result, model.N, paths["processed"] / "seir_summary.txt")
    logger.info("SEIR model finished: R0 = %.3f", result["R0_basic"])
    return result


def run_data_pipeline(paths, settings):
    """Load real data, derive S/E/I/R, estimate parameters and compare predictions."""
    processor = DataProcessor()
    raw_path = paths["raw_data"]
    if not processor.load_raw_data(raw_path):
        logger.warning("Real-data modelling skipped: could not load %s", raw_path)
        return None
    backup_raw_file(raw_path, paths["backup"])
    for line in processor.match_log:
        logger.info("Column matching: %s", line)

    population = settings["population"]
    series = processor.compute_seir_series(population, settings["latent_days"])
    processor.write_standard_files(series, paths["processed"])

    e_obs = series["E"].to_numpy(dtype=float)
    i_obs = series["I"].to_numpy(dtype=float)
    r_obs = series["R"].to_numpy(dtype=float)

    sir_fit = fit_sir(i_obs, r_obs, population)
    seir_fit = fit_seir(e_obs, i_obs, r_obs, population)
    notes = [f"Population N = {population}",
             f"Exposed E = confirmed cases within the next {settings['latent_days']} days",
             "Initial conditions are taken from the first observed day."]
    write_estimation_report([sir_fit, seir_fit],
                            paths["results"] / "parameter_estimation.txt", notes)

    predictions = {
        "SIR (fitted)": {"I": sir_fit["predicted"]["I"], "R": sir_fit["predicted"]["R"]},
        "SEIR (fitted)": {"I": seir_fit["predicted"]["I"], "R": seir_fit["predicted"]["R"]},
        "Naive persistence": {"I": np.r_[i_obs[0], i_obs[:-1]],
                              "R": np.r_[r_obs[0], r_obs[:-1]]},
    }
    observed = {"I": i_obs, "R": r_obs}
    rows = compare_model_predictions(observed, predictions)
    best = write_model_comparison(rows, paths["results"] / "model_comparison.txt", notes)
    return {"match_log": processor.match_log, "issues": processor.validation_issues,
            "series": series, "sir": sir_fit, "seir": seir_fit,
            "rows": rows, "best": best, "population": population}


def run_isolation_comparison(paths, settings):
    """Compare the seven-state isolation model with and without isolation (q = 0)."""
    isolated_cfg = dict(ISOLATION_DEFAULTS)
    baseline_cfg = dict(ISOLATION_DEFAULTS, q=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(isolated_cfg)
    isolated.solve_ode()
    plot_isolation_comparison(baseline.results, isolated.results,
                              paths["images"] / "isolation_comparison.png")
    logger.info("Isolation comparison: peak I %.1f (none) vs %.1f (isolation)",
                float(np.max(baseline.I)), float(np.max(isolated.I)))
    return {"baseline": baseline.results, "isolated": isolated.results}


def run_spatial_analysis(paths, settings):
    """Run the spatial Brownian model, save figures and frames, analyse strategies."""
    model = SpatialBrownianModel({"seed": 2024})
    history = model.run_simulation()
    plot_spatial_timeseries(history, paths["images"] / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(model.snapshots, paths["frames"],
                                 interval=settings["frame_interval"],
                                 grid_size=model.grid_size)
    issues = check_result_consistency(history, model.num_individuals,
                                      ("S", "E", "I", "R"))
    strategies = run_spatial_strategy_analysis(dict(SPATIAL_DEFAULTS),
                                               tuple(settings["spatial_seeds"]))
    logger.info("Spatial model: %d frames written, final infected %d",
                len(frames), model.num_individuals - int(history["S"][-1]))
    return {"result": history, "frames": len(frames), "issues": issues,
            "strategies": strategies}


def run_sensitivity(paths, settings):
    """Run the SEIR sensitivity analysis and write CSV and summary files."""
    base = SEIRModel().config
    rows = run_sensitivity_analysis(base, tuple(settings["sensitivity_changes"]))
    write_sensitivity_csv(rows, paths["results"] / "sensitivity_analysis.csv")
    base_model = SEIRModel(base)
    base_result = base_model.run_simulation()
    base_outcomes = {"peak_infected": float(np.max(base_result["I"])),
                     "final_recovered": float(base_result["R"][-1]),
                     "R0_basic": float(base_result["R0_basic"])}
    write_sensitivity_summary(rows, base_outcomes,
                              paths["results"] / "sensitivity_analysis_summary.txt")
    return {"rows": rows, "base": base_outcomes}


def run_latent_comparison(paths, settings):
    """Compare SEIR with and without infectiousness during the latent period."""
    results = latent_period_comparison(SEIRModel().config)
    write_latent_comparison(results, paths["results"] / "latent_period_comparison.txt")
    return results


def _run_step(label, func, paths, settings):
    """Run one pipeline step; log failures and return None instead of crashing."""
    try:
        logger.info("=== %s ===", label)
        return func(paths, settings)
    except Exception:  # keep the remaining steps running
        logger.error("Step '%s' failed:\n%s", label, traceback.format_exc())
        return None


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Markov chain and Brownian motion infectious disease models.")
    parser.add_argument("--root", default=None,
                        help="project root directory (default: parent of src/)")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the complete pipeline and return the process exit code."""
    args = parse_args(argv)
    paths = build_paths(args.root)
    ensure_directories(paths)
    setup_logging(paths["output"] / "run.log",
                  getattr(logging, str(args.log_level).upper(), logging.INFO))

    settings = load_json_config(paths["root"] / "config" / "run_settings.json",
                                DEFAULT_RUN_SETTINGS)
    save_json({"run_settings": settings,
               "models": {"SI": SIModel().config, "SIR": SIRModel().config,
                          "SEIR": SEIRModel().config,
                          "isolation_SEIR": dict(ISOLATION_DEFAULTS),
                          "spatial": dict(SPATIAL_DEFAULTS)}},
              paths["output"] / "config_used.json")

    summary = {}
    steps = [
        ("si", "SI model", run_si_model),
        ("sir", "SIR model", run_sir_model),
        ("seir", "SEIR model", run_seir_model),
        ("data", "Real data modelling", run_data_pipeline),
        ("isolation", "Isolation SEIR model", run_isolation_comparison),
        ("spatial", "Spatial Brownian model", run_spatial_analysis),
        ("sensitivity", "Sensitivity analysis", run_sensitivity),
        ("latent", "Latent-period comparison", run_latent_comparison),
    ]
    for key, label, func in steps:
        summary[key] = _run_step(label, func, paths, settings)

    if summary.get("sir"):
        summary["sir"]["result"] = summary["sir"]["result"]
    try:
        sections = build_analysis_sections(summary)
        write_analysis_summary(paths["reports"] / "analysis_summary.txt", sections)
        logger.info("Analysis summary written to %s",
                    paths["reports"] / "analysis_summary.txt")
    except Exception:
        logger.error("Analysis summary failed:\n%s", traceback.format_exc())

    completed = [key for key, _, _ in steps if summary.get(key) is not None]
    logger.info("Completed steps: %s", ", ".join(completed) if completed else "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
