"""Main entry point: runs all models, real-data analysis, evaluation and writes outputs."""

import logging
import os
import sys

import numpy as np

import config
import io_utils
import model_evaluation as evaluation
import parameter_estimation as estimation
import visualization as viz
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger("main")


def ensure_output_dirs():
    """Create the output directory tree described in the PRD."""
    for path in (config.IMAGES_DIR, config.SPATIAL_FRAMES_DIR, config.PROCESSED_DATA_DIR,
                 config.RESULTS_DIR, config.REPORTS_DIR, config.CONFIG_DIR):
        os.makedirs(path, exist_ok=True)


def guarded(name, func, summary, *args):
    """Run a step; on failure log the error and record it in the summary."""
    try:
        return func(summary, *args)
    except Exception as exc:  # keep the remaining steps running
        logger.exception("%s failed", name)
        summary.append(f"{name}: FAILED ({exc})")
        return None


def run_si(summary):
    model = SIModel(config.PARAMS["si"])
    result = model.run_simulation()
    time = np.arange(len(result["S"]))
    viz.plot_si(time, result["S"], result["I"],
                os.path.join(config.IMAGES_DIR, "SI_model_result.png"))
    summary.append(f"SI model: final infectious count {result['I'][-1]:.2f} "
                   f"after {model.days} days")
    return result


def run_sir(summary):
    model = SIRModel(config.PARAMS["sir"])
    result = model.run_simulation()
    viz.plot_sir(result, os.path.join(config.IMAGES_DIR, "SIR_model_result.png"))
    r0 = model.basic_reproduction_number()
    summary.append(f"SIR model: R0 = beta/gamma = {r0:.2f}; peak I = {result['I'].max():.2f}")
    return result


def run_seir(summary):
    model = SEIRModel(config.PARAMS["seir"])
    result = model.run_simulation()
    viz.plot_seir(result, os.path.join(config.IMAGES_DIR, "SEIR_model_result.png"))
    lines = [
        "SEIR model summary",
        f"R0_basic = {result['R0_basic']:.4f}",
        f"peak infectious = {result['I'].max():.4f} on day {int(np.argmax(result['I']))}",
        f"final S = {result['S'][-1]:.4f}",
        f"final E = {result['E'][-1]:.4f}",
        f"final I = {result['I'][-1]:.4f}",
        f"final R = {result['R'][-1]:.4f}",
    ]
    io_utils.write_lines(os.path.join(config.PROCESSED_DATA_DIR, "seir_summary.txt"), lines)
    summary.append(f"SEIR model: R0_basic = {result['R0_basic']:.2f}, "
                   f"peak I = {result['I'].max():.2f}")
    return result


def run_isolation(summary):
    cfg = dict(config.PARAMS["isolation_seir"])
    isolated = IsolationSEIRModel(cfg)
    isolated.solve_ode()
    baseline_cfg = dict(cfg, q=0.0, alpha=0.0, lambda_val=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    viz.plot_isolation_comparison(
        {"time": baseline.time, "E": baseline.E, "I": baseline.I},
        {"time": isolated.time, "E": isolated.E, "I": isolated.I},
        os.path.join(config.IMAGES_DIR, "isolation_comparison.png"),
    )
    peak_base = float(baseline.I.max())
    peak_iso = float(isolated.I.max())
    summary.append(f"Isolation SEIR: peak I without isolation {peak_base:.2f}, "
                   f"with isolation {peak_iso:.2f}")
    return baseline, isolated


def run_spatial(summary):
    iso_cfg = dict(config.PARAMS["spatial"])
    iso_model = SpatialBrownianModel(iso_cfg)
    iso_result = iso_model.run_simulation()
    base_model = SpatialBrownianModel(dict(iso_cfg, isolation_enabled=False))
    base_result = base_model.run_simulation()
    viz.plot_spatial_timeseries(
        iso_result, os.path.join(config.IMAGES_DIR, "spatial_brownian_timeseries.png"),
        baseline=base_result)
    n_frames = viz.save_spatial_frames(iso_model.history, config.SPATIAL_FRAMES_DIR,
                                       iso_cfg["grid_size"])
    total_iso = iso_model.individuals and iso_cfg["num_individuals"] - iso_result["S"][-1]
    total_base = base_model.individuals and iso_cfg["num_individuals"] - base_result["S"][-1]
    summary.append(f"Spatial model: total infected with isolation {total_iso:.0f}, "
                   f"without isolation {total_base:.0f}; frames written: {n_frames}")
    return iso_result, base_result


def run_sensitivity(summary):
    df = evaluation.sensitivity_analysis(config.PARAMS["seir"])
    evaluation.write_sensitivity_csv(df, os.path.join(config.RESULTS_DIR,
                                                      "sensitivity_analysis.csv"))
    elasticities = evaluation.summarize_sensitivity(df)
    evaluation.write_sensitivity_summary(
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"), df, elasticities)
    summary.append("Sensitivity analysis: elasticities of peak I: " +
                   ", ".join(f"{k}={v:.3f}" for k, v in elasticities.items()))
    return df


def run_latent(summary):
    df = evaluation.latent_period_comparison(config.PARAMS["seir"])
    evaluation.write_latent_period_comparison(
        os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt"), df)
    summary.append("Latent period comparison: peak I without latent infectiousness "
                   f"{df.iloc[0]['peak_I']:.2f}, with full infectiousness {df.iloc[-1]['peak_I']:.2f}")
    return df


def run_data_pipeline(summary):
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_PATH):
        summary.append("Real data: file could not be loaded; data-driven steps skipped")
        return None
    summary.append(f"Real data: column mapping accuracy {processor.mapping_accuracy:.0%}")
    issues = processor.check_integrity()
    summary.append(f"Real data: {len(issues)} integrity issue(s) detected")
    processor.clean_data()
    series = processor.compute_seir_series(config.HUBEI_POPULATION,
                                           config.INCUBATION_WINDOW_DAYS)
    processor.save_processed_files(config.PROCESSED_DATA_DIR, series)
    estimates = estimation.estimate_models(series, config.HUBEI_POPULATION)
    estimation.write_parameter_estimation(
        os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"),
        estimates, config.HUBEI_POPULATION)
    predictions = evaluation.compare_predictions(series, estimates, config.HUBEI_POPULATION)
    evaluation.write_model_comparison(
        os.path.join(config.RESULTS_DIR, "model_comparison.txt"), predictions)
    summary.append(f"Parameter estimation: {len(estimates)} model(s) processed")
    return {"series": series, "estimates": estimates, "predictions": predictions}


def write_analysis_summary(sections, sensitivity_df, latent_df):
    """Write the brief analysis report to output/reports/analysis_summary.txt."""
    lines = ["Analysis summary", "=" * 40, ""]
    for title, items in sections:
        lines.append(title)
        lines.extend(f"  - {item}" for item in items)
        lines.append("")
    if sensitivity_df is not None:
        base = sensitivity_df[sensitivity_df["parameter"] == "baseline"].iloc[0]
        lines.append("Model fit and baseline")
        lines.append(f"  - SEIR baseline R0 = {base['R0_basic']:.3f}, peak I = {base['peak_I']:.2f}")
    if latent_df is not None:
        lines.append("Latent period conclusion")
        lines.append(f"  - Infectiousness during incubation changes peak I from "
                     f"{latent_df.iloc[0]['peak_I']:.2f} to {latent_df.iloc[-1]['peak_I']:.2f}")
    return io_utils.write_lines(os.path.join(config.REPORTS_DIR, "analysis_summary.txt"), lines)


def main(argv=None):
    """Run the complete program. Returns a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    ensure_output_dirs()
    config.save_json_config(config.PARAMS, os.path.join(config.CONFIG_DIR, "model_parameters.json"))

    summary = []
    guarded("SI model", run_si, summary)
    guarded("SIR model", run_sir, summary)
    guarded("SEIR model", run_seir, summary)
    guarded("Isolation SEIR model", run_isolation, summary)
    data = guarded("Real data pipeline", run_data_pipeline, summary)
    sensitivity_df = guarded("Sensitivity analysis", run_sensitivity, summary)
    latent_df = guarded("Latent period comparison", run_latent, summary)
    guarded("Spatial Brownian model", run_spatial, summary)

    sections = [("Model runs", [s for s in summary if not s.startswith(("Real", "Parameter"))])]
    data_items = [s for s in summary if s.startswith(("Real", "Parameter"))]
    if data:
        for name, res in data["estimates"].items():
            if "params" in res:
                params = ", ".join(f"{k}={v:.4f}" for k, v in res["params"].items())
                data_items.append(f"{name} fit: {params}; RMSE={res['rmse']:.2f}")
        best = data["predictions"][data["predictions"]["variable"] == "I"]
        if not best.empty:
            top = best.sort_values("MSE").iloc[0]
            data_items.append(f"Best prediction model for I: {top['model']} (MSE={top['MSE']:.2f})")
    sections.append(("Real data and parameter estimation", data_items))
    write_analysis_summary(sections, sensitivity_df, latent_df)
    logger.info("Done. Outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
