"""Main entry point: runs the classic models, the real-data pipeline, the isolation
model, the spatial Brownian model, the sensitivity analysis and the report."""

import logging
import os
import sys

import numpy as np

from config import (
    CONFIG_DIR,
    FRAMES_DIR,
    HUBEI_POPULATION,
    IMAGES_DIR,
    INCUBATION_DAYS,
    ISOLATION_CONFIG,
    PROCESSED_DIR,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SEIR_CONFIG,
    SI_CONFIG,
    SIR_CONFIG,
    SPATIAL_CONFIG,
    default_configuration,
    ensure_directories,
    save_json,
)
from data_processing import DataProcessor
from data_validation import check_raw_integrity, check_result_consistency
from model_evaluation import (
    compare_models,
    latent_period_comparison,
    outcome_metrics,
    sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_seir, estimate_sir, write_parameter_estimation
from plotting import (
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_frame,
    plot_spatial_timeseries,
)
from report_generator import write_analysis_summary

logger = logging.getLogger("epidemic_project")


def _write_text(path, lines):
    """Write lines to a text file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def run_basic_models():
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(SI_CONFIG).run_simulation()
    plot_si_result(si_result, os.path.join(IMAGES_DIR, "SI_model_result.png"))

    sir_model = SIRModel(SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %.3f",
                sir_model.basic_reproduction_number())

    seir_model = SEIRModel()  # PRD parameters
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    seir_summary = _seir_summary(seir_result, seir_model.N)
    _write_text(os.path.join(PROCESSED_DIR, "seir_summary.txt"), [
        "SEIR model summary (PRD parameters)",
        f"N = {seir_model.N:.0f}",
        f"R0 (basic) = {seir_summary['R0']:.4f}",
        f"Peak infectious = {seir_summary['peak_I']:.4f} on day {seir_summary['peak_day']}",
        f"Final epidemic size = {seir_summary['final_size']:.4f}",
    ])

    latent_table = latent_period_comparison(
        {"PRD SEIR parameters": dict(SEIR_CONFIG)},
        os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    return {"seir_summary": seir_summary, "latent_table": latent_table}


def _seir_summary(result, population):
    """Summary values of an SEIR run used in the report."""
    metrics = outcome_metrics(result, population)
    return {
        "R0": result["R0_basic"],
        "peak_I": metrics["peak_I"],
        "peak_day": metrics["peak_day"],
        "final_size": metrics["final_size"],
    }


def run_data_stage():
    """Real-data pipeline: load, clean, compute S/E/I/R, estimate, compare."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("real-data stages skipped: cannot load %s", RAW_DATA_PATH)
        return None

    issues = check_raw_integrity(processor.raw_data)
    for issue in issues:
        logger.warning("data integrity: %s", issue)

    processor.clean_data()
    comps = processor.compute_compartments(HUBEI_POPULATION, INCUBATION_DAYS)
    consistency = check_result_consistency(
        {name: comps[name].to_numpy(dtype=float) for name in ("S", "E", "I", "R")},
        HUBEI_POPULATION)
    for issue in consistency:
        logger.warning("consistency: %s", issue)
    processor.save_compartment_files(PROCESSED_DIR, comps)

    I_obs = comps["I"].to_numpy(dtype=float)
    R_obs = comps["R"].to_numpy(dtype=float)
    sir_fit = estimate_sir(I_obs, R_obs, HUBEI_POPULATION)
    seir_fit = estimate_seir(I_obs, R_obs, HUBEI_POPULATION)
    write_parameter_estimation(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                               sir_fit, seir_fit)

    comparison = compare_models(
        I_obs, R_obs,
        {"SIR": sir_fit["predicted"], "SEIR": seir_fit["predicted"]},
        os.path.join(RESULTS_DIR, "model_comparison.txt"))

    fitted_seir = {
        "N": HUBEI_POPULATION,
        "beta": seir_fit["parameters"]["beta"],
        "sigma": seir_fit["parameters"]["sigma"],
        "gamma": seir_fit["parameters"]["gamma"],
        "S0": None,
        "E0": 0.0,
        "I0": seir_fit["initial"]["I0"],
        "R0": seir_fit["initial"]["R0"],
        "days": len(I_obs) - 1,
        "dt": 1.0,
        "latent_infectiousness": 0.0,
    }
    latent_table = latent_period_comparison(
        {"PRD SEIR parameters": dict(SEIR_CONFIG), "fitted Hubei SEIR": fitted_seir},
        os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))

    return {
        "issues": issues,
        "sir_fit": sir_fit,
        "seir_fit": seir_fit,
        "comparison": comparison,
        "latent_table": latent_table,
    }


def run_sensitivity_stage():
    """Parameter sensitivity analysis of the SIR and SEIR models."""
    _, indices = sensitivity_analysis(
        SIR_CONFIG, SEIR_CONFIG,
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    return {"indices": indices}


def run_isolation_stage():
    """Seven-state isolation model with and without isolation measures."""
    with_model = IsolationSEIRModel(ISOLATION_CONFIG)
    with_model.solve_ode()

    no_iso_cfg = dict(ISOLATION_CONFIG)
    for key in ("q", "alpha", "lambda_val", "deltaH"):
        no_iso_cfg[key] = 0.0
    without_model = IsolationSEIRModel(no_iso_cfg)
    without_model.solve_ode()

    plot_isolation_comparison(with_model, without_model,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))

    peak_with = float(np.max(with_model.I))
    peak_without = float(np.max(without_model.I))
    cum_with = float(with_model.N - with_model.S[-1])
    cum_without = float(without_model.N - without_model.S[-1])
    return {
        "peak_with": peak_with,
        "peak_without": peak_without,
        "peak_reduction_pct": 100.0 * (1.0 - peak_with / peak_without) if peak_without > 0 else 0.0,
        "cumulative_reduction_pct": 100.0 * (1.0 - cum_with / cum_without) if cum_without > 0 else 0.0,
    }


def run_spatial_stage():
    """Spatial Brownian motion SEIR model with isolation and animation frames."""
    model = SpatialBrownianModel(SPATIAL_CONFIG)
    history = model.run_simulation()
    grid = model.grid_size
    for snapshot in model.snapshots:
        plot_spatial_frame(snapshot, grid,
                           os.path.join(FRAMES_DIR, f"frame_{snapshot['day']}.png"))

    baseline_cfg = dict(SPATIAL_CONFIG)
    baseline_cfg["isolation_enabled"] = False
    baseline = SpatialBrownianModel(baseline_cfg).run_simulation()
    plot_spatial_timeseries(history, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"),
                            baseline=baseline)

    peak_with = float(np.max(history["I"]))
    peak_without = float(np.max(baseline["I"]))
    return {
        "peak_with": peak_with,
        "peak_without": peak_without,
        "peak_reduction_pct": 100.0 * (1.0 - peak_with / peak_without) if peak_without > 0 else 0.0,
        "frames": len(model.snapshots),
    }


def build_report(results):
    """Assemble the analysis summary from the stage results."""
    data = results.get("data") or {}
    basic = results.get("basic_models") or {}
    sensitivity = results.get("sensitivity") or {}
    write_analysis_summary(
        os.path.join(REPORTS_DIR, "analysis_summary.txt"),
        data_issues=data.get("issues"),
        sir_fit=data.get("sir_fit"),
        seir_fit=data.get("seir_fit"),
        comparison=data.get("comparison"),
        sensitivity_indices=sensitivity.get("indices"),
        latent_table=data.get("latent_table", basic.get("latent_table")),
        isolation_summary=results.get("isolation"),
        spatial_summary=results.get("spatial"),
        seir_summary=basic.get("seir_summary"),
    )


def _run_stage(name, func, results):
    """Run one stage; log and continue on failure so the other stages still run."""
    try:
        results[name] = func()
        logger.info("stage '%s' finished", name)
    except Exception as exc:  # keep running the remaining stages
        logger.exception("stage '%s' failed: %s", name, exc)
        results[name] = None


def main():
    """Run the whole project. Returns the process exit code."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_directories()
    save_json(os.path.join(CONFIG_DIR, "model_parameters.json"), default_configuration())

    results = {}
    _run_stage("basic_models", run_basic_models, results)
    _run_stage("data", run_data_stage, results)
    _run_stage("sensitivity", run_sensitivity_stage, results)
    _run_stage("isolation", run_isolation_stage, results)
    _run_stage("spatial", run_spatial_stage, results)
    _run_stage("report", lambda: build_report(results), results)

    failed = [name for name, value in results.items() if value is None]
    if failed:
        logger.warning("stages without results: %s", ", ".join(failed))
    else:
        logger.info("all stages completed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
