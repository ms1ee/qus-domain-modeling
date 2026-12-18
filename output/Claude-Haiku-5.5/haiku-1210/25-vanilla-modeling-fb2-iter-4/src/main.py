"""Command-line entry point: runs every model, analysis and report of the project.

Usage:
    python src/main.py [--config overrides.json] [--data path.xlsx] [--output output_dir]
"""

import argparse
import logging
import os
import sys

import numpy as np

from config import DATA_FILE, HUBEI_POPULATION, OUTPUT_DIR, load_config, output_paths, save_config
from data_processing import DataProcessor
from evaluation import (
    compare_isolation_strategies,
    compare_predictions,
    latent_period_comparison,
    sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_seir, estimate_sir, write_estimation_report
from plotting import PlotGenerator
from report import write_analysis_summary
from validation import build_config

logger = logging.getLogger("main")


def _run_step(name, status, func, *args):
    """Run one analysis step; failures are logged and recorded without stopping the run."""
    try:
        result = func(*args)
        status[name] = "OK"
        return result
    except Exception as exc:  # keep going so that one failing module does not stop the others
        logger.exception("step '%s' failed", name)
        status[name] = f"FAILED: {exc}"
        return None


def run_si(overrides, plotter):
    """SI model simulation and figure."""
    model = SIModel(overrides.get("si"))
    result = model.run_simulation()
    plotter.plot_si(result)
    return [
        f"N={model.N}, beta={model.beta}, r={model.r}, days={model.days}",
        f"final S={result['S'][-1]:.1f}, final I={result['I'][-1]:.1f}",
    ]


def run_sir(overrides, plotter):
    """SIR model simulation, R0 and figures."""
    model = SIRModel(overrides.get("sir"))
    result = model.run_simulation()
    plotter.plot_sir(result)
    return [
        f"N={model.N}, beta={model.beta}, gamma={model.gamma}, days={model.days}",
        f"basic reproduction number R0 = beta/gamma = {model.basic_reproduction_number:.4f}",
        f"peak I={float(np.max(result['I'])):.2f} at day {int(np.argmax(result['I']))}",
        f"final R={result['R'][-1]:.1f}",
    ]


def run_seir(overrides, paths, plotter):
    """SEIR model simulation, figure and summary file."""
    model = SEIRModel(overrides.get("seir"))
    result = model.run_simulation()
    plotter.plot_seir(result)
    peak_index = int(np.argmax(result["I"]))
    lines = [
        f"N={model.N}, beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, r={model.r}",
        f"R0_basic = {result['R0_basic']:.4f}",
        f"peak I={result['I'][peak_index]:.2f} at day {peak_index}",
        f"final S={result['S'][-1]:.1f}, E={result['E'][-1]:.1f}, I={result['I'][-1]:.1f}, R={result['R'][-1]:.1f}",
    ]
    summary_path = os.path.join(paths["data"], "seir_summary.txt")
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n" + "\n".join(lines) + "\n")
    return lines


def run_real_data(data_path, paths, plotter):
    """Column matching, preprocessing, parameter estimation and model comparison on real data."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        raise RuntimeError(f"could not load real data from {data_path}")
    processor.write_mapping_log(os.path.join(paths["data"], "column_mapping_log.txt"))
    daily = processor.compute_daily_values(population=HUBEI_POPULATION)
    processor.write_standard_files(paths["data"])

    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    e_obs = daily["E"].to_numpy(dtype=float)

    sir_fit = estimate_sir(i_obs, r_obs, HUBEI_POPULATION)
    seir_fit = estimate_seir(i_obs, r_obs, e_obs, HUBEI_POPULATION)
    extra = [
        f"data rows: {processor.input_shape[0]} x {processor.input_shape[1]} columns (as read)",
        f"column mapping accuracy: {100.0 * processor.mapping_accuracy:.1f}%",
    ]
    write_estimation_report(
        os.path.join(paths["results"], "parameter_estimation.txt"), sir_fit, seir_fit, extra
    )
    evaluations = compare_predictions(
        i_obs,
        {"SIR": sir_fit["fitted_I"], "SEIR": seir_fit["fitted_I"]},
        os.path.join(paths["results"], "model_comparison.txt"),
    )
    lines = [
        f"SIR fit: beta={sir_fit['values'][0]:.5f}, gamma={sir_fit['values'][1]:.5f}, R0={sir_fit['R0']:.3f}",
        f"SEIR fit: beta*r={seir_fit['values'][0]:.5f}, sigma={seir_fit['values'][1]:.5f}, "
        f"gamma={seir_fit['values'][2]:.5f}, R0={seir_fit['R0']:.3f}",
    ]
    for ev in evaluations:
        lines.append(f"prediction of I by {ev.model_name}: MSE={ev.mse:.2f}, MAE={ev.mae:.2f}")
    return lines, evaluations, sir_fit, seir_fit


def run_isolation(overrides, plotter):
    """Isolation SEIR model with and without isolation measures, plus comparison figure."""
    iso_cfg = dict(overrides.get("isolation", {}))
    model = IsolationSEIRModel(iso_cfg)
    model.solve_ode()
    baseline_cfg = dict(iso_cfg, q=0.0, lambda_val=0.0, deltaH=0.0, alpha=0.0, deltaI=0.0, gammaI=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    plotter.plot_isolation_comparison(
        {"time": baseline.time, "E": baseline.E, "I": baseline.I},
        {"time": model.time, "E": model.E, "I": model.I},
    )
    peak_base = float(np.max(baseline.I))
    peak_iso = float(np.max(model.I))
    return [
        f"N={model.N}, beta={model.beta}, q={model.q}, deltaI={model.deltaI}, gammaI={model.gammaI}",
        f"peak I without measures: {peak_base:.1f}",
        f"peak I with isolation measures: {peak_iso:.1f}",
        f"peak reduction: {100.0 * (1.0 - peak_iso / max(peak_base, 1e-12)):.2f}%",
        f"final cumulative removed R: without={baseline.R[-1]:.1f}, with={model.R[-1]:.1f}",
    ]


def run_spatial(overrides, paths, plotter):
    """Spatial Brownian model: time series figure and animation frames."""
    model = SpatialBrownianModel(overrides.get("spatial"))
    history = model.run_simulation()
    plotter.plot_spatial_timeseries(history)
    frame_paths = plotter.save_spatial_frames(model.snapshots, model.grid_size)
    peak_index = int(np.argmax(history["I"]))
    return [
        f"individuals={model.num_individuals}, grid={model.grid_size}x{model.grid_size}, sigma={model.sigma}",
        f"peak I={history['I'][peak_index]:.1f} at day {peak_index}",
        f"final S={history['S'][-1]:.0f}, E={history['E'][-1]:.0f}, I={history['I'][-1]:.0f}, R={history['R'][-1]:.0f}",
        f"animation frames written: {len(frame_paths)}",
        f"run time: {history['run_time_seconds']:.2f} s",
    ]


def run_evaluation(overrides, paths):
    """Sensitivity analysis, latent-period comparison and isolation-strategy comparison."""
    seir_base = build_config(SEIR_DEFAULTS, overrides.get("seir"), compartments=("E0", "I0", "R0"))
    sens_frame = sensitivity_analysis(
        seir_base,
        os.path.join(paths["results"], "sensitivity_analysis.csv"),
        os.path.join(paths["results"], "sensitivity_analysis_summary.txt"),
    )
    latent = latent_period_comparison(seir_base, os.path.join(paths["results"], "latent_period_comparison.txt"))
    spatial_base = dict(overrides.get("spatial", {}))
    strategies = compare_isolation_strategies(
        spatial_base, os.path.join(paths["results"], "spatial_isolation_strategies.txt")
    )
    lines = [
        f"sensitivity runs: {len(sens_frame)} (see sensitivity_analysis.csv)",
        f"latent period: peak I without={latent['peakInfectedWithoutLatent']:.2f}, "
        f"with={latent['peakInfectedWithLatent']:.2f}",
    ]
    for name, values in strategies.items():
        lines.append(f"isolation strategy {name}: peak I={values['peak_infectious']:.1f}")
    return lines


def main(argv=None):
    """Run the whole project and return a process exit code (0 when every step succeeded)."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic modelling")
    parser.add_argument("--config", default=None, help="JSON file with parameter overrides per model")
    parser.add_argument("--data", default=DATA_FILE, help="Excel file with Hubei COVID-19 data")
    parser.add_argument("--output", default=OUTPUT_DIR, help="output directory")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    overrides = load_config(args.config)
    paths = output_paths(args.output)
    save_config(overrides, os.path.join(paths["config"], "run_config.json"))
    plotter = PlotGenerator(paths["images"])

    status = {}
    sections = []

    lines = _run_step("SI model", status, run_si, overrides, plotter)
    if lines:
        sections.append(("1. SI model", lines))
    lines = _run_step("SIR model", status, run_sir, overrides, plotter)
    if lines:
        sections.append(("2. SIR model", lines))
    lines = _run_step("SEIR model", status, run_seir, overrides, paths, plotter)
    if lines:
        sections.append(("3. SEIR model", lines))

    real = _run_step("Real data modelling", status, run_real_data, args.data, paths, plotter)
    if real:
        sections.append(("4. Real data modelling and parameter estimation", real[0]))

    lines = _run_step("Isolation SEIR model", status, run_isolation, overrides, plotter)
    if lines:
        sections.append(("5. Isolation SEIR model", lines))

    lines = _run_step("Spatial Brownian model", status, run_spatial, overrides, paths, plotter)
    if lines:
        sections.append(("6. Spatial Brownian model", lines))

    lines = _run_step("Evaluation and sensitivity", status, run_evaluation, overrides, paths)
    if lines:
        sections.append(("7. Sensitivity and comparison", lines))

    if real:
        sections.append(("8. Model fit assessment", [
            "Parameter estimates: see results/parameter_estimation.txt",
            "Prediction accuracy: see results/model_comparison.txt",
        ] + real[0]))
    else:
        sections.append(("8. Model fit assessment", ["real data analysis unavailable"]))

    write_analysis_summary(os.path.join(paths["reports"], "analysis_summary.txt"), sections, status)
    failed = [name for name, result in status.items() if result != "OK"]
    if failed:
        logger.error("completed with failures: %s", ", ".join(failed))
        return 1
    logger.info("all steps completed; outputs written to %s", paths["root"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
