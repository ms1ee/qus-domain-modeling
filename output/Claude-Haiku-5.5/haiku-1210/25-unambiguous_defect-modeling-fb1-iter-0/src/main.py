"""Main entry point: runs every model, data analysis, evaluation and the summary report.

Usage (from the project root):
    python src/main.py
"""

import logging
import os
import shutil
import sys
import time

import numpy as np

from config import (CONFIG_FILE, DATA_DIR, FRAMES_DIR, IMAGES_DIR, OUTPUT_DATA_DIR,
                    RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, ensure_directories, load_config,
                    save_config)
from data_processing import DataProcessor
from model_evaluation import (compare_isolation_strategies, compare_latent_period,
                              compare_models, run_sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import PRESET_STRATEGIES, SpatialBrownianModel
from parameter_estimation import (best_result, estimate_seir, estimate_sir,
                                  write_estimation_file)
from report import write_analysis_summary
from validation import check_arrays_valid, check_mass_conservation
from visualization import (plot_isolation_comparison, plot_seir, plot_si, plot_sir,
                           plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("epidemic")

SNAPSHOT_INTERVAL = 5


def safe(label, func, *args, **kwargs):
    """Run ``func`` and log any exception; returns None on failure so the program continues."""
    start = time.perf_counter()
    try:
        result = func(*args, **kwargs)
    except Exception as exc:  # the program must not crash on a single failed step
        logger.error("%s failed: %s", label, exc)
        logger.debug("Traceback", exc_info=True)
        return None
    logger.info("%s finished in %.2f s", label, time.perf_counter() - start)
    return result


def run_si(config):
    """Run the SI model and save SI_model_result.png."""
    result = SIModel(config).run_simulation()
    check_arrays_valid(result)
    plot_si(result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    return result


def demonstrate_invalid_sir_parameters():
    """Show that unusual SIR parameters are rejected with ValueError and not a crash."""
    for bad in ({"gamma": 0.0}, {"beta": -0.05}):
        try:
            SIRModel(bad)
        except ValueError as exc:
            logger.warning("Rejected invalid SIR parameters %s: %s", bad, exc)
        else:
            logger.info("SIR parameters %s accepted", bad)


def run_sir(config):
    """Run the SIR model and save SIR_model_result.png. Returns (result, R0)."""
    demonstrate_invalid_sir_parameters()
    model = SIRModel(config)
    result = model.run_simulation()
    check_arrays_valid(result)
    plot_sir(result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = beta/gamma = %.4f",
                model.basic_reproduction_number)
    return result, model.basic_reproduction_number


def run_seir(config):
    """Run the SEIR model, save SEIR_model_result.png and seir_summary.txt."""
    model = SEIRModel(config)
    result = model.run_simulation()
    check_arrays_valid(result)
    check_mass_conservation(result, model.N)
    plot_seir(result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    peak_index = int(np.argmax(result["I"]))
    summary = {
        "R0_basic": result["R0_basic"],
        "peak_infected": float(result["I"][peak_index]),
        "peak_day": peak_index,
        "final_size_fraction": float(result["R"][-1] / model.N),
    }
    path = os.path.join(OUTPUT_DATA_DIR, "seir_summary.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write(f"basic reproduction number beta*r/gamma: {summary['R0_basic']:.4f}\n")
        handle.write(f"peak infected: {summary['peak_infected']:.2f} on day {summary['peak_day']}\n")
        handle.write(f"final recovered fraction: {summary['final_size_fraction']:.6f}\n")
    return result, summary


def run_isolation(config):
    """Run the isolation SEIR model with and without isolation and save the comparison plot."""
    baseline_cfg = dict(config)
    baseline_cfg.update({"q": 0.0, "lambda_val": 0.0})
    baseline = IsolationSEIRModel(baseline_cfg).to_dict()
    isolated = IsolationSEIRModel(config).to_dict()
    check_arrays_valid(isolated)
    plot_isolation_comparison(baseline, isolated,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    peak_without = float(np.max(baseline["I"]))
    peak_with = float(np.max(isolated["I"]))
    reduction = (1.0 - peak_with / peak_without) * 100.0 if peak_without > 0 else 0.0
    return {"baseline": baseline, "isolated": isolated, "peak_without": peak_without,
            "peak_with": peak_with, "reduction_percent": reduction}


def run_spatial(config):
    """Run the spatial Brownian model, save frames and the time series plot."""
    snapshots = []

    def collect(day, snapshot):
        if day % SNAPSHOT_INTERVAL == 0:
            snapshots.append(snapshot)

    model = SpatialBrownianModel(config)
    result = model.run_simulation(snapshot_callback=collect)
    check_arrays_valid(result)
    save_spatial_frames(snapshots, str(FRAMES_DIR), config["grid_size"])
    plot_spatial_timeseries(result, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    return result


def run_data_pipeline(data_config):
    """Load, match, clean and preprocess the Hubei data; export S, E, I, R text files."""
    processor = DataProcessor(population=data_config["population"],
                              incubation_days=data_config["incubation_days"])
    if not processor.load_raw_data(str(RAW_DATA_FILE)):
        logger.warning("Real data unavailable; skipping data-driven analyses")
        return None
    states = processor.compute_daily_states()
    issues = processor.check_integrity()
    files = processor.save_processed(str(DATA_DIR))
    os.makedirs(OUTPUT_DATA_DIR, exist_ok=True)
    for entry in files:
        shutil.copy(entry["path"], os.path.join(OUTPUT_DATA_DIR, entry["fileName"]))
    return {
        "states": states,
        "issues": issues,
        "match_logs": processor.match_logs,
        "rows": len(processor.raw_data),
        "columns": processor.source_shape[1] if processor.source_shape else None,
        "files": files,
    }


def run_estimation(states, est_config, population, seed):
    """Fit SIR and SEIR parameters with every configured algorithm."""
    i_obs = states["I"].to_numpy(dtype=float)
    r_obs = states["R"].to_numpy(dtype=float)
    e_obs = states["E"].to_numpy(dtype=float)
    algorithms = list(est_config["algorithms"])
    max_it = int(est_config["max_iterations"])
    tol = float(est_config["tolerance"])
    sir_results = estimate_sir(i_obs, r_obs, population, algorithms, max_it, tol, seed)
    seir_results = estimate_seir(e_obs, i_obs, r_obs, population, algorithms, max_it, tol, seed)
    best = {"SIR": best_result(sir_results), "SEIR": best_result(seir_results)}
    write_estimation_file(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                          {"SIR": sir_results, "SEIR": seir_results}, best,
                          len(i_obs), population)
    return {"SIR": best["SIR"], "SEIR": best["SEIR"]}


def _estimate_to_dict(result):
    """Convert an EstimationResult into a plain dict used by the report."""
    if result is None:
        return None
    return {"algorithm": result.algorithm, "cost": result.cost,
            "values": {n: (v, e) for n, v, e in zip(result.parameter_names,
                                                    result.fitted_values, result.errors)}}


def main():
    """Run the complete project pipeline and return an exit status."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    ensure_directories()
    config = load_config(CONFIG_FILE)
    save_config(config, CONFIG_FILE)
    seed = int(config.get("seed", 42))
    np.random.seed(seed)
    checks = []

    safe("SI model", run_si, config["si"])
    sir_output = safe("SIR model", run_sir, config["sir"])
    seir_output = safe("SEIR model", run_seir, config["seir"])
    isolation = safe("Isolation SEIR model", run_isolation, config["isolation"])
    spatial_cfg = dict(config["spatial"], seed=seed)
    spatial = safe("Spatial Brownian model", run_spatial, spatial_cfg)

    data_info = safe("Data pipeline", run_data_pipeline, config["data"])
    population = float(config["data"]["population"])
    estimates = None
    if data_info is not None:
        estimates = safe("Parameter estimation", run_estimation, data_info["states"],
                         config["estimation"], population, seed)

    sensitivity = safe("Sensitivity analysis", run_sensitivity_analysis, config["sir"],
                       config["seir"], config["sensitivity"]["variation_percent"],
                       os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
                       os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))

    comparison = None
    if data_info is not None and estimates is not None and estimates["SIR"] and \
            estimates["SEIR"]:
        states = data_info["states"]
        comparison = safe("Model comparison", compare_models,
                          states["E"].to_numpy(dtype=float), states["I"].to_numpy(dtype=float),
                          states["R"].to_numpy(dtype=float), population,
                          estimates["SIR"].as_dict(), estimates["SEIR"].as_dict(),
                          os.path.join(RESULTS_DIR, "model_comparison.txt"))
    latent = safe("Latent period comparison", compare_latent_period, config["seir"],
                  os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    strategies = safe("Isolation strategy comparison", compare_isolation_strategies,
                      spatial_cfg, PRESET_STRATEGIES,
                      os.path.join(RESULTS_DIR, "spatial_isolation_strategies.txt"))

    if sir_output is not None:
        sir_result, _ = sir_output
        checks.append(f"SIR total population drift: "
                      f"{check_mass_conservation(sir_result, config['sir']['N']):.2e}")
    if seir_output is not None:
        checks.append("SEIR compartment sums were checked against N")
    if spatial is not None:
        checks.append(f"Spatial model population fixed at {config['spatial']['num_individuals']}")

    context = {
        "data": None if data_info is None else {
            "loaded": True, "rows": data_info["rows"], "columns": data_info["columns"],
            "issues": data_info["issues"], "match_logs": data_info["match_logs"]},
        "fit": comparison,
        "estimates": None if estimates is None else {
            "SIR": _estimate_to_dict(estimates["SIR"]),
            "SEIR": _estimate_to_dict(estimates["SEIR"])},
        "sensitivity": sensitivity,
        "latent": latent,
        "isolation": None if isolation is None else {
            "peak_without": isolation["peak_without"], "peak_with": isolation["peak_with"],
            "reduction_percent": isolation["reduction_percent"]},
        "spatial": strategies,
        "seir": None if seir_output is None else seir_output[1],
        "sir": None if sir_output is None else {"R0": sir_output[1]},
        "checks": checks,
    }
    safe("Analysis report", write_analysis_summary,
         os.path.join(REPORTS_DIR, "analysis_summary.txt"), context)
    logger.info("Pipeline finished. Outputs are in %s", REPORTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
