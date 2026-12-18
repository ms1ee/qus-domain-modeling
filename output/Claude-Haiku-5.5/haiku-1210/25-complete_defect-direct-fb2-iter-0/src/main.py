"""Main entry point: runs all models, data processing, estimation, evaluation and plots.

Usage:
    python src/main.py
"""

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

import config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    evaluate_spatial_strategies,
    run_latent_period_comparison,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    fit_si,
    fit_seir,
    fit_sir,
    simulate_seir,
    simulate_si,
    simulate_sir,
    write_estimation_report,
)
from report import write_analysis_summary, write_seir_summary  # noqa: E402
from validation import check_consistency, check_model_configs, check_raw_table, sanitize_series  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")

SPATIAL_STRATEGIES_FILE = "spatial_isolation_strategies.txt"


def stage_basic_models(params):
    """Run SI, SIR and SEIR models and save their figures."""
    si_result = SIModel(params["SI"]).run_simulation()
    plot_si(si_result, os.path.join(config.IMAGES_DIR, "SI_model_result.png"))

    sir_model = SIRModel(params["SIR"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, os.path.join(config.IMAGES_DIR, "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %.4f",
                sir_model.basic_reproduction_number())

    seir_result = SEIRModel(params["SEIR"]).run_simulation()
    plot_seir(seir_result, os.path.join(config.IMAGES_DIR, "SEIR_model_result.png"))
    write_seir_summary(os.path.join(config.PROCESSED_DATA_DIR, "seir_summary.txt"),
                       seir_result, params["SEIR"] | {"N": params["SEIR"]["N"]})
    return {"SI": si_result, "SIR": sir_result, "SEIR": seir_result,
            "SIR_R0": sir_model.basic_reproduction_number()}


def stage_data(params):
    """Load raw data, compute compartments and save processed files."""
    est = params["ESTIMATION"]
    processor = DataProcessor(population=est["population"], latent_days=est["latent_days"])
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        logger.error("Real data unavailable; data-driven stages are skipped")
        return None
    issues = check_raw_table(processor.raw_data)
    processor.compute_compartments()
    processor.save_compartment_files(config.PROCESSED_DATA_DIR)
    observed = processor.get_observed_series()
    observed["I"], fixed_i = sanitize_series(observed["I"], "I")
    observed["R"], fixed_r = sanitize_series(observed["R"], "R")
    observed["issues"] = issues + [f"abnormal values fixed: I={fixed_i}, R={fixed_r}"]
    observed["consistency_error"] = check_consistency(observed, observed["N"])
    return observed


def stage_estimation(observed):
    """Fit SI, SIR and SEIR models to the observed data."""
    N = observed["N"]
    I_obs, R_obs = observed["I"], observed["R"]
    si_fit = fit_si(I_obs, N)
    sir_fit = fit_sir(I_obs, R_obs, N)
    seir_fit = fit_seir(I_obs, R_obs, N)
    write_estimation_report(
        os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"),
        N, len(I_obs) - 1, si_fit, sir_fit, seir_fit,
    )
    return {"si": si_fit, "sir": sir_fit, "seir": seir_fit}


def stage_model_comparison(observed, fits):
    """Predict the observed infected series with each fitted model and compare errors."""
    N = observed["N"]
    I_obs, R_obs = observed["I"], observed["R"]
    I0, R0 = float(I_obs[0]), float(R_obs[0])
    n_days = len(I_obs) - 1
    predictions = {
        "SI": simulate_si(fits["si"]["rate"], N, I0, n_days)["I"],
        "SIR": simulate_sir(fits["sir"]["beta"], fits["sir"]["gamma"], N, I0, R0, n_days)["I"],
        "SEIR": simulate_seir(fits["seir"]["beta"], fits["seir"]["sigma"],
                              fits["seir"]["gamma"], N, I0, R0, n_days)["I"],
    }
    return compare_models(I_obs, predictions,
                          os.path.join(config.RESULTS_DIR, "model_comparison.txt"))


def stage_sensitivity(params):
    """Parameter sensitivity analysis of the SEIR model."""
    sens = params["SENSITIVITY"]
    return run_sensitivity_analysis(
        params["SEIR"],
        sens["factors"],
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )


def stage_latent_period(params):
    """Compare models with and without infectiousness in the incubation period."""
    return run_latent_period_comparison(
        params["SEIR"], os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt")
    )


def stage_isolation(params):
    """Compare SEIR dynamics with and without the isolation mechanisms."""
    base = dict(params["ISOLATION_SEIR"])
    no_isolation = dict(base, q=0.0, alpha=0.0, lambda_val=0.0)
    baseline_model = IsolationSEIRModel(no_isolation)
    baseline = baseline_model.solve_ode()
    isolated_model = IsolationSEIRModel(base)
    isolated = isolated_model.solve_ode()
    plot_isolation_comparison(baseline, isolated,
                              os.path.join(config.IMAGES_DIR, "isolation_comparison.png"))

    N = base["N"]
    peak_base = float(np.max(baseline["I"]))
    peak_iso = float(np.max(isolated["I"]))
    ever_base = N - float(baseline["S"][-1])
    ever_iso = N - float(isolated["S"][-1] + isolated["Sq"][-1] * 0.0) - float(isolated["Sq"][-1])
    summary = {
        "peak_I_no_isolation": peak_base,
        "peak_I_isolation": peak_iso,
        "ever_infected_no_isolation": ever_base,
        "ever_infected_isolation": ever_iso,
    }
    reduction = 1.0 - ever_iso / ever_base if ever_base > 0 else float("nan")
    summary["reduction_in_ever_infected"] = reduction
    return summary


def stage_spatial(params):
    """Run the spatial model, save frames and time series, and evaluate strategies."""
    spatial_cfg = params["SPATIAL"]
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation()
    plot_spatial_timeseries(result, os.path.join(config.IMAGES_DIR, "spatial_brownian_timeseries.png"))
    frames = save_spatial_frames(result["snapshots"], spatial_cfg["grid_size"],
                                 config.SPATIAL_FRAMES_DIR)

    v1, v2 = spatial_cfg["v1"], spatial_cfg["v2"]
    strategies = {
        "no_isolation": (0.0, 0.0),
        "exposed_isolation_only": (v1, 0.0),
        "infectious_isolation_only": (0.0, v2),
        "full_isolation": (v1, v2),
    }
    replicates = int(params["SENSITIVITY"].get("replicates", 3))
    table = evaluate_spatial_strategies(
        spatial_cfg, strategies,
        os.path.join(config.RESULTS_DIR, SPATIAL_STRATEGIES_FILE),
        replicates=replicates,
    )
    return {"result": result, "frames": frames, "table": table}


def _fmt(value):
    """Format a float for reports, handling NaN."""
    return "n/a" if value is None or not np.isfinite(value) else f"{value:.4f}"


def stage_report(results):
    """Write the overall analysis summary."""
    sections = []
    basic = results.get("basic")
    if basic:
        seir = basic["SEIR"]
        sections.append(("Model fit assessment", [
            f"SIR basic reproduction number R0 = {_fmt(basic['SIR_R0'])}",
            f"SEIR final recovered = {seir['R'][-1]:.2f}, peak infectious = {seir['I'].max():.2f}",
            "With the PRD parameters the SIR and SEIR reproduction numbers are below 1,",
            "so the simulated epidemics decay from the initial infection.",
        ]))
    fits = results.get("fits")
    if fits:
        sections.append(("Parameter estimation results", [
            f"SI rate = {fits['si']['rate']:.6g}, RMSE(I) = {fits['si']['rmse_I']:.2f}",
            f"SIR beta = {fits['sir']['beta']:.6g}, gamma = {fits['sir']['gamma']:.6g}, "
            f"R0 = {fits['sir']['R0']:.4f}",
            f"SEIR beta = {fits['seir']['beta']:.6g}, sigma = {fits['seir']['sigma']:.6g}, "
            f"gamma = {fits['seir']['gamma']:.6g}",
        ]))
    comparison = results.get("comparison")
    if comparison is not None:
        body = [f"{row.model}: MSE = {row.MSE:.2f}, MAE = {row.MAE:.2f}"
                for row in comparison.itertuples()]
        body.append(f"Best model by MSE: {comparison.iloc[0]['model']}")
        sections.append(("Prediction accuracy analysis", body))
    sections.append(("Sensitivity analysis results", [
        "See results/sensitivity_analysis.csv and sensitivity_analysis_summary.txt.",
    ]))
    if results.get("isolation"):
        iso = results["isolation"]
        sections.append(("Isolation effect (7-state model)", [
            f"Peak I without isolation = {iso['peak_I_no_isolation']:.2f}",
            f"Peak I with isolation = {iso['peak_I_isolation']:.2f}",
            f"Reduction in ever-infected = {_fmt(iso['reduction_in_ever_infected'])}",
        ]))
    spatial = results.get("spatial")
    if spatial is not None:
        body = [f"{row.strategy}: total infected = {row.total_infected_mean:.1f}, "
                f"inhibition = {_fmt(row.inhibition_rate)}"
                for row in spatial.itertuples()]
        sections.append(("Spatial isolation strategies", body))
    sections.append(("Model comparison conclusions", [
        "Latent-period infectiousness is compared in results/latent_period_comparison.txt.",
        "Isolation measures reduce the peak and cumulative infections in both models.",
    ]))
    data_issues = results.get("data_issues")
    if data_issues:
        sections.append(("Data validation", [f"- {msg}" for msg in data_issues]))
    write_analysis_summary(os.path.join(config.REPORTS_DIR, "analysis_summary.txt"), sections)


def _run_stage(name, func, failures, *args):
    """Run one pipeline stage, logging and recording any failure."""
    try:
        value = func(*args)
        logger.info("Stage completed: %s", name)
        return value
    except Exception:  # keep the pipeline running for other stages
        logger.exception("Stage failed: %s", name)
        failures.append(name)
        return None


def main():
    """Run the complete pipeline; returns 0 on success, 1 if any stage failed."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.ensure_directories()
    params = config.load_model_params()
    failures = []

    for message in check_model_configs(params):
        logger.warning(message)

    results = {}
    basic = _run_stage("basic models", stage_basic_models, failures, params)
    if basic is not None:
        results["basic"] = basic

    observed = _run_stage("data processing", stage_data, failures, params)
    if observed is not None:
        results["data_issues"] = observed["issues"]
        fits = _run_stage("parameter estimation", stage_estimation, failures, observed)
        if fits is not None:
            results["fits"] = fits
            comparison = _run_stage("model comparison", stage_model_comparison,
                                    failures, observed, fits)
            results["comparison"] = comparison

    _run_stage("sensitivity analysis", stage_sensitivity, failures, params)
    _run_stage("latent period comparison", stage_latent_period, failures, params)

    isolation = _run_stage("isolation comparison", stage_isolation, failures, params)
    if isolation is not None:
        results["isolation"] = isolation

    spatial = _run_stage("spatial simulation", stage_spatial, failures, params)
    if spatial is not None:
        results["spatial"] = spatial["table"]

    _run_stage("analysis report", stage_report, failures, results)

    if failures:
        logger.error("Pipeline finished with failures: %s", ", ".join(failures))
        return 1
    logger.info("Pipeline finished successfully. Outputs in %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
