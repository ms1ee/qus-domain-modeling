"""Program entry point: runs every model, data analysis and report step.

Usage:
    python src/main.py
"""

import logging
import os
import sys

import numpy as np

import report
from config import (
    DEFAULT_ISOLATION_CONFIG,
    DEFAULT_SI_CONFIG,
    DEFAULT_SIR_CONFIG,
    DEFAULT_SPATIAL_CONFIG,
    FRAMES_DIR,
    HUBEI_POPULATION,
    IMAGES_DIR,
    ISOLATION_STRATEGIES,
    LOG_PATH,
    OUTPUT_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_PATH,
    RESULTS_DIR,
    REPORTS_DIR,
    all_default_configs,
    ensure_output_dirs,
    merge_config,
    save_config_json,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_si, fit_sir
from visualization import (
    plot_isolation_comparison,
    plot_model_fit,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def setup_logging():
    """Create output directories and configure console and file logging."""
    ensure_output_dirs()
    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_PATH, mode="w", encoding="utf-8"),
    ]
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def run_basic_models(context):
    """Run the SI, SIR and SEIR models and save their figures."""
    si_result = SIModel(DEFAULT_SI_CONFIG).run_simulation()
    plot_si(si_result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    logger.info("SI model: final infectious count %.1f", si_result["I"][-1])

    sir_model = SIRModel(DEFAULT_SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    logger.info("SIR model: R0 = beta/gamma = %.4f", sir_model.basic_reproduction_number)

    edge_cases = (
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
    )
    for label, overrides in edge_cases:
        try:
            SIRModel(merge_config(DEFAULT_SIR_CONFIG, overrides)).run_simulation()
        except ValueError as exc:
            logger.warning("Unusual SIR parameters (%s) rejected safely: %s", label, exc)

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    report.write_seir_summary(
        os.path.join(PROCESSED_DATA_DIR, "seir_summary.txt"),
        seir_result,
        seir_model.N,
    )
    context["seir_result"] = seir_result


def run_real_data(context):
    """Preprocess the Hubei data, estimate parameters and compare model predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("Real data unavailable; skipping data-based analysis")
        return
    daily = processor.compute_daily_series(population=HUBEI_POPULATION)
    processor.export_text(PROCESSED_DATA_DIR)
    consistent = processor.check_consistency(HUBEI_POPULATION)

    data = {
        "N": HUBEI_POPULATION,
        "I": daily["I"].to_numpy(dtype=float),
        "R": daily["R"].to_numpy(dtype=float),
        "E": daily["E"].to_numpy(dtype=float),
    }
    fits = {"SI": fit_si(data), "SIR": fit_sir(data), "SEIR": fit_seir(data)}
    observed = data["I"]
    predictions = {name: fit["fitted_series"]["I"] for name, fit in fits.items()}
    rows = compare_models(observed, predictions)

    data_info = (
        f"{RAW_DATA_PATH} ({len(observed)} days, N = {HUBEI_POPULATION}); "
        "observed I = active cases, R = deaths + recovered"
    )
    report.write_parameter_estimation(
        os.path.join(RESULTS_DIR, "parameter_estimation.txt"), fits, data_info
    )
    report.write_model_comparison(os.path.join(RESULTS_DIR, "model_comparison.txt"), rows)
    plot_model_fit(
        np.arange(len(observed)),
        observed,
        predictions,
        os.path.join(IMAGES_DIR, "model_fit_comparison.png"),
    )
    context.update(
        {
            "data_mapping": processor.column_mapping,
            "data_consistent": consistent,
            "fits": fits,
            "model_rows": rows,
        }
    )


def _isolation_arrays(model):
    """Collect the isolation model's trajectories into a dictionary."""
    return {
        "time": model.time,
        "S": model.S,
        "E": model.E,
        "I": model.I,
        "Sq": model.Sq,
        "Eq": model.Eq,
        "H": model.H,
        "R": model.R,
    }


def run_isolation(context):
    """Compare the seven-state isolation model with and without isolation."""
    baseline_model = IsolationSEIRModel(merge_config(DEFAULT_ISOLATION_CONFIG, {"q": 0.0}))
    baseline_model.solve_ode()
    isolated_model = IsolationSEIRModel(DEFAULT_ISOLATION_CONFIG)
    isolated_model.solve_ode()
    baseline = _isolation_arrays(baseline_model)
    isolated = _isolation_arrays(isolated_model)
    plot_isolation_comparison(
        baseline, isolated, os.path.join(IMAGES_DIR, "isolation_comparison.png")
    )
    peak_no = float(np.max(baseline["I"]))
    peak_iso = float(np.max(isolated["I"]))
    reduction = 100.0 * (1.0 - peak_iso / peak_no) if peak_no > 0 else 0.0
    context["isolation"] = {
        "peak_I_no_isolation": peak_no,
        "peak_I_isolation": peak_iso,
        "peak_reduction_percent": reduction,
    }
    logger.info("Isolation model: peak infectious reduced by %.2f%%", reduction)


def run_spatial(context):
    """Run the spatial Brownian model for each isolation strategy."""
    outcomes = {}
    main_result = None
    for name, strategy in ISOLATION_STRATEGIES.items():
        model = SpatialBrownianModel(merge_config(DEFAULT_SPATIAL_CONFIG, strategy))
        result = model.run_simulation()
        outcomes[name] = {
            "v1": strategy["v1"],
            "v2": strategy["v2"],
            "peak_I": float(np.max(result["I"])),
            "peak_day": int(result["time"][int(np.argmax(result["I"]))]),
            "total_infected": float(model.num_individuals - result["S"][-1]),
            "final_R": float(result["R"][-1]),
        }
        if name == "combined_isolation":
            main_result = result
    baseline_total = outcomes["no_isolation"]["total_infected"]
    for values in outcomes.values():
        if baseline_total > 0:
            values["reduction_percent"] = 100.0 * (
                1.0 - values["total_infected"] / baseline_total
            )
        else:
            values["reduction_percent"] = 0.0

    if main_result is not None:
        plot_spatial_timeseries(
            main_result, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png")
        )
        frames = save_spatial_frames(
            main_result["snapshots"], DEFAULT_SPATIAL_CONFIG["grid_size"], FRAMES_DIR
        )
        logger.info("Wrote %d spatial animation frames to %s", frames, FRAMES_DIR)
    report.write_spatial_strategies(
        os.path.join(RESULTS_DIR, "spatial_isolation_strategies.txt"), outcomes
    )
    context["spatial"] = outcomes


def run_sensitivity(context):
    """Run the SEIR parameter sensitivity analysis and save its results."""
    table, indices = sensitivity_analysis()
    table.to_csv(
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        index=False,
        float_format="%.6g",
    )
    report.write_sensitivity_summary(
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"), table, indices
    )
    context["sensitivity"] = indices


def run_latent(context):
    """Compare SEIR models with and without infectiousness in the incubation period."""
    table = latent_period_comparison()
    report.write_latent_comparison(
        os.path.join(RESULTS_DIR, "latent_period_comparison.txt"), table
    )
    context["latent"] = table


def write_report(context):
    """Write output/reports/analysis_summary.txt."""
    report.write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"), context)


def main():
    """Run all steps. A failing step is logged and the remaining steps still run.

    Returns:
        process exit code (0).
    """
    setup_logging()
    save_config_json(
        os.path.join(PROCESSED_DATA_DIR, "model_config.json"), all_default_configs()
    )
    context = {}
    steps = (
        ("basic models", run_basic_models),
        ("real data", run_real_data),
        ("isolation model", run_isolation),
        ("spatial model", run_spatial),
        ("sensitivity analysis", run_sensitivity),
        ("latent period comparison", run_latent),
        ("report", write_report),
    )
    for label, step in steps:
        try:
            step(context)
        except (ValueError, OSError, RuntimeError) as exc:
            logger.error("Step '%s' failed: %s", label, exc)
        except Exception:  # keep the pipeline running for unexpected errors
            logger.exception("Step '%s' failed unexpectedly", label)
    logger.info("Run complete. Outputs are written under %s", OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
