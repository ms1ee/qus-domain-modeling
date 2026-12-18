"""Command-line entry point.

Runs the SI, SIR and SEIR models, the Hubei data pipeline with parameter
estimation, sensitivity and latent-period analyses, the isolation SEIR model,
the spatial Brownian model, and writes the analysis report.

Usage (from the project root)::

    python src/main.py [--config path/to/overrides.json]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import config  # noqa: E402
import evaluation  # noqa: E402
import parameter_estimation  # noqa: E402
import plotting  # noqa: E402
from data_management import (  # noqa: E402
    check_simulation_consistency,
    load_json,
    save_csv,
    save_json,
    write_analysis_report,
    write_text,
)
from data_processing import DataProcessor  # noqa: E402
from models import isolation_seir_model, seir_model, sir_model, si_model  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS  # noqa: E402

LOGGER = logging.getLogger("main")


def build_settings(overrides=None):
    """Merge default model configurations with user overrides."""
    settings = {
        "si": dict(si_model.DEFAULT_CONFIG),
        "sir": dict(sir_model.DEFAULT_CONFIG),
        "seir": dict(seir_model.DEFAULT_CONFIG),
        "isolation_seir": dict(isolation_seir_model.DEFAULT_CONFIG),
        "spatial": dict(SPATIAL_DEFAULTS),
        "data": {
            "population": config.HUBEI_POPULATION,
            "incubation_days": config.INCUBATION_DAYS,
            "data_file": config.EPIDEMIC_DATA_FILE,
        },
    }
    for key, value in (overrides or {}).items():
        if key in settings and isinstance(value, dict):
            settings[key].update(value)
    return settings


def _peak(values):
    """Return (peak value, peak index) of a series."""
    index = int(max(range(len(values)), key=lambda i: values[i]))
    return float(values[index]), index


def run_si_model(settings):
    """Run the SI model and plot its time series."""
    model = SIModel(settings["si"])
    result = model.run_simulation()
    plotting.plot_si_result(result, os.path.join(config.IMAGES_DIR, "SI_model_result.png"))
    issues = check_simulation_consistency(result, model.N)
    final_i = float(result["I"][-1])
    lines = [
        f"beta={model.beta}, r={model.r}, N={model.N}, days={model.days}",
        f"final infectious I = {final_i:.2f}",
        f"consistency issues: {issues if issues else 'none'}",
    ]
    return {"lines": lines}


def run_sir_model(settings):
    """Run the SIR model, compute R0 and plot the time series and phase diagram."""
    model = SIRModel(settings["sir"])
    result = model.run_simulation()
    plotting.plot_sir_result(result, os.path.join(config.IMAGES_DIR, "SIR_model_result.png"))
    peak, day = _peak(result["I"])
    issues = check_simulation_consistency(result, model.N)
    lines = [
        f"beta={model.beta}, gamma={model.gamma}, basic reproduction number R0={model.basic_reproduction_number:.4f}",
        f"peak infectious={peak:.2f} at day {day}",
        f"final recovered={float(result['R'][-1]):.2f}",
        f"consistency issues: {issues if issues else 'none'}",
    ]
    return {"lines": lines}


def run_seir_model(settings):
    """Run the SEIR model, plot it and write the SEIR summary file."""
    model = SEIRModel(settings["seir"])
    result = model.run_simulation()
    plotting.plot_seir_result(result, os.path.join(config.IMAGES_DIR, "SEIR_model_result.png"))
    peak, day = _peak(result["I"])
    issues = check_simulation_consistency(result, model.N)
    lines = [
        f"beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, r={model.r}",
        f"basic reproduction number R0={result['R0_basic']:.4f}",
        f"peak infectious={peak:.2f} at day {day}",
        f"final susceptible={float(result['S'][-1]):.2f}",
        f"consistency issues: {issues if issues else 'none'}",
    ]
    write_text(lines, os.path.join(config.PROCESSED_DATA_DIR, "seir_summary.txt"))
    return {"lines": lines}


def run_data_pipeline(settings):
    """Load the Hubei workbook, compute daily S, E, I, R and write data files."""
    processor = DataProcessor()
    data_cfg = settings["data"]
    if not processor.load_raw_data(data_cfg["data_file"]):
        LOGGER.warning("data could not be loaded from %s", data_cfg["data_file"])
        processor.write_matching_log(os.path.join(config.RESULTS_DIR, "column_matching_log.txt"))
        return None
    daily = processor.compute_daily_states(data_cfg["population"], data_cfg["incubation_days"])
    processor.write_state_files(daily, config.PROCESSED_DATA_DIR)
    save_csv(processor.raw_data, os.path.join(config.PROCESSED_DATA_DIR, "raw_data.csv"))
    save_csv(daily, os.path.join(config.PROCESSED_DATA_DIR, "processed_daily_states.csv"))
    processor.write_matching_log(os.path.join(config.RESULTS_DIR, "column_matching_log.txt"))
    lines = [
        f"source file: {data_cfg['data_file']}",
        f"rows={len(daily)}, matching accuracy={processor.matching_accuracy:.0%}",
        "column mapping: " + ", ".join(
            f"{k}<-{v['sourceColumnName']}" for k, v in processor.column_mapping.items()
        ),
    ]
    return {"daily": daily, "lines": lines, "matching_accuracy": processor.matching_accuracy}


def run_estimation(bundle, settings):
    """Estimate parameters, compare model predictions and plot the fits."""
    population = settings["data"]["population"]
    observed = parameter_estimation.observed_from_daily(bundle["daily"], population)
    estimates = parameter_estimation.estimate_all(observed)
    parameter_estimation.write_parameter_estimates(
        estimates, os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"), population
    )
    rows = evaluation.compare_models(observed["cumulative"], estimates)
    evaluation.write_model_comparison(rows, os.path.join(config.RESULTS_DIR, "model_comparison.txt"))
    plotting.plot_model_fit(
        observed["cumulative"],
        {name: fit["predicted_confirmed"] for name, fit in estimates.items()},
        os.path.join(config.IMAGES_DIR, "model_fit_comparison.png"),
    )
    lines = []
    for name, fit in estimates.items():
        params = ", ".join(f"{k}={v['value']:.4g}" for k, v in fit["parameters"].items())
        lines.append(f"{name}: {params}" + (f", R0={fit['R0']:.3f}" if "R0" in fit else ""))
    for row in rows:
        lines.append(f"{row['modelName']}: MSE={row['mse']:.4g}, MAE={row['mae']:.4g}")
    best = min(rows, key=lambda r: r["mse"]) if rows else None
    if best:
        lines.append(f"best fit by MSE: {best['modelName']}")
    return {"lines": lines}


def run_sensitivity(settings):  # pylint: disable=unused-argument
    """Run the sensitivity analysis and write its CSV and summary."""
    return evaluation.run_sensitivity_analysis(
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )


def run_latent(settings):
    """Run the latent-period infectiousness comparison."""
    return evaluation.run_latent_period_comparison(
        settings, os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt")
    )


def run_isolation(settings):
    """Run the isolation SEIR model with and without isolation and plot it."""
    result = evaluation.run_isolation_seir_comparison(settings)
    plotting.plot_isolation_comparison(
        result["baseline"], result["isolated"],
        os.path.join(config.IMAGES_DIR, "isolation_comparison.png"),
    )
    return {"lines": result["lines"]}


def run_spatial(settings):
    """Run the spatial Brownian model, save animation frames and the time series."""
    frame_days = set(range(0, int(settings["spatial"]["days"]) + 1, config.FRAME_INTERVAL_DAYS))
    grid = int(settings["spatial"]["grid_size"])

    def frame_callback(day, individuals):
        if day in frame_days:
            plotting.plot_spatial_frame(
                individuals, day, grid,
                os.path.join(config.SPATIAL_FRAMES_DIR, f"frame_{day}.png"),
            )

    result = evaluation.run_spatial_isolation_comparison(settings, frame_callback=frame_callback)
    plotting.plot_spatial_timeseries(
        {"with_isolation": result["with_isolation"],
         "without_isolation": result["without_isolation"]},
        os.path.join(config.IMAGES_DIR, "spatial_brownian_timeseries.png"),
    )
    return {"lines": result["lines"]}


def write_report(summary, settings):
    """Write output/reports/analysis_summary.txt from the step summaries."""
    def lines_of(key):
        entry = summary.get(key)
        if entry and "lines" in entry:
            return list(entry["lines"])
        return ["not available (step failed or was skipped; see log output)"]

    sections = [
        ("Model fit assessment", lines_of("estimation")),
        ("Parameter estimation results", lines_of("data") + lines_of("estimation")),
        ("Prediction accuracy analysis", lines_of("estimation")),
        ("Sensitivity analysis results", lines_of("sensitivity")),
        ("Latent period comparison", lines_of("latent")),
        ("Isolation and spatial analysis", lines_of("isolation") + lines_of("spatial")),
        ("Deterministic model summaries", lines_of("SI") + lines_of("SIR") + lines_of("SEIR")),
        ("Settings", [f"{k}: {v}" for k, v in settings.items() if k != "data"]),
    ]
    return write_analysis_report(
        os.path.join(config.REPORTS_DIR, "analysis_summary.txt"),
        "Analysis summary: Markov chains and Brownian motion in infectious disease models",
        sections,
    )


def _step(name, func, *args):
    """Run one pipeline step; log and swallow errors so the other steps still run."""
    try:
        LOGGER.info("running %s", name)
        return func(*args)
    except Exception:  # pylint: disable=broad-except
        LOGGER.exception("step '%s' failed", name)
        return None


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic model pipeline")
    parser.add_argument("--config", help="JSON file with parameter overrides per model")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the complete pipeline. Returns the process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.ensure_directories()
    overrides = {}
    if args.config:
        try:
            overrides = load_json(args.config)
        except (OSError, ValueError) as exc:
            LOGGER.error("cannot read configuration '%s': %s", args.config, exc)
    settings = build_settings(overrides)
    save_json(settings, config.MODEL_CONFIG_FILE)

    summary = {}
    summary["SI"] = _step("SI model", run_si_model, settings)
    summary["SIR"] = _step("SIR model", run_sir_model, settings)
    summary["SEIR"] = _step("SEIR model", run_seir_model, settings)
    bundle = _step("data pipeline", run_data_pipeline, settings)
    summary["data"] = bundle
    if bundle is not None:
        summary["estimation"] = _step("parameter estimation", run_estimation, bundle, settings)
    summary["sensitivity"] = _step("sensitivity analysis", run_sensitivity, settings)
    summary["latent"] = _step("latent period comparison", run_latent, settings)
    summary["isolation"] = _step("isolation SEIR model", run_isolation, settings)
    summary["spatial"] = _step("spatial Brownian model", run_spatial, settings)
    _step("analysis report", write_report, summary, settings)
    LOGGER.info("pipeline finished; outputs are in %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
