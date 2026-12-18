"""Main entry point: runs every model, data analysis and evaluation step.

Usage:
    python src/main.py

Outputs are written under the project's output/ directory.
"""

import logging
import os
import sys

import numpy as np

from config import (FRAME_DIR, IMAGE_DIR, PARAMETER_FILE, PROCESSED_DIR,
                    RAW_DATA_PATH, REPORT_DIR, RESULT_DIR, configure_logging,
                    ensure_output_dirs, get_default_parameters, load_parameters,
                    save_parameters)
from data_processing import DataProcessor, save_compartment_files
from model_evaluation import (compare_models, latent_period_comparison,
                              run_sensitivity_analysis, simulate_fit,
                              write_latent_comparison, write_model_comparison,
                              write_sensitivity_outputs)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_parameter_file
from reporting import write_analysis_summary, write_lines, write_seir_summary
from validation import (validate_consistency, validate_excel_file,
                        validate_key_table, validate_parameters)
from visualization import (plot_data_fit, plot_isolation_comparison,
                           plot_seir, plot_si, plot_sir, plot_spatial_frame,
                           plot_spatial_timeseries)

LOGGER = logging.getLogger("epidemic.main")
FRAME_INTERVAL = 5  # store one animation frame every 5 simulated days


def run_classic_models(params):
    """Run SI, SIR and SEIR models and save their figures."""
    si_result = SIModel(params["SI"]).run_simulation()
    plot_si(si_result, os.path.join(IMAGE_DIR, "SI_model_result.png"))

    sir_model = SIRModel(params["SIR"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, os.path.join(IMAGE_DIR, "SIR_model_result.png"),
             sir_model.basic_reproduction_number)

    seir_model = SEIRModel(params["SEIR"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    write_seir_summary(seir_result, seir_model.N,
                       os.path.join(PROCESSED_DIR, "seir_summary.txt"))

    checks = [
        validate_consistency({"S": si_result["S"], "I": si_result["I"]}, si_result["S"][0] + si_result["I"][0]),
        validate_consistency({"S": sir_result["S"], "I": sir_result["I"], "R": sir_result["R"]}, sir_model.N),
        validate_consistency({"S": seir_result["S"], "E": seir_result["E"],
                              "I": seir_result["I"], "R": seir_result["R"]}, seir_model.N),
    ]
    for check in checks:
        for message in check.error_messages:
            LOGGER.warning("Classic model consistency: %s", message)

    return [
        f"SI: final susceptible {si_result['S'][-1]:.2f}, final infectious {si_result['I'][-1]:.2f}",
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
        f"peak infectious {np.max(sir_result['I']):.2f}; final recovered {sir_result['R'][-1]:.2f}",
        f"SEIR: R0 = beta/gamma = {seir_result['R0_basic']:.3f}; "
        f"peak infectious {np.max(seir_result['I']):.2f}; final recovered {seir_result['R'][-1]:.2f}",
    ]


def run_data_analysis(params):
    """Preprocess Hubei data, estimate parameters and compare model predictions."""
    data_cfg = params["DATA"]
    population = float(data_cfg["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        raise RuntimeError(f"could not load {RAW_DATA_PATH}")

    excel_check = validate_excel_file(RAW_DATA_PATH)
    table_check = validate_key_table(processor.raw_data)
    lines = ["Data validation:"]
    for message in excel_check.warnings + table_check.warnings:
        lines.append(f"  warning: {message}")
    for message in excel_check.error_messages + table_check.error_messages:
        lines.append(f"  error: {message}")
    if not table_check.is_valid:
        raise RuntimeError("key data table failed validation")

    daily = processor.compute_daily_compartments(
        population, int(data_cfg["incubation_days"]))
    daily_check = validate_consistency(
        {"S": daily["susceptible"], "E": daily["exposed"],
         "I": daily["infectious"], "R": daily["recovered"]}, population)
    for message in daily_check.error_messages:
        LOGGER.warning("Daily compartments: %s", message)
    save_compartment_files(daily, PROCESSED_DIR)

    estimator = ParameterEstimator(
        algorithm=data_cfg["algorithm"],
        convergence_tolerance=data_cfg["convergence_tolerance"],
        fit_dt=data_cfg["fit_dt"])
    sir_fit = estimator.estimate_sir(daily, population)
    seir_fit = estimator.estimate_seir(daily, population)
    fits = [sir_fit, seir_fit]
    param_lines = write_parameter_file(fits, os.path.join(RESULT_DIR, "parameter_estimation.txt"))

    metrics = compare_models(fits, daily)
    conclusions = write_model_comparison(metrics, os.path.join(RESULT_DIR, "model_comparison.txt"))

    time_axis = np.arange(len(daily))
    observed = {"infectious": daily["infectious"].to_numpy(float),
                "recovered": daily["recovered"].to_numpy(float)}
    predicted = {fit.model_name: simulate_fit(fit) for fit in fits}
    plot_data_fit(time_axis, observed, predicted, os.path.join(IMAGE_DIR, "data_fit.png"))

    lines.append(f"Days of data: {len(daily)}")
    lines.append("Model fit assessment:")
    for fit in fits:
        lines.append(f"  {fit.model_name}: RMSE {fit.rmse:.2f}, converged={fit.success}")
    lines.append("Parameter estimation (see results/parameter_estimation.txt):")
    lines.extend("  " + line for line in param_lines if line.strip())
    lines.append("Prediction accuracy (MSE / MAE):")
    for metric in metrics:
        lines.append(f"  {metric.model_name} {metric.variable}: MSE={metric.mse:.4g}, MAE={metric.mae:.4g}")
    lines.append("Model comparison conclusions:")
    lines.extend("  " + line for line in conclusions)
    return lines


def run_isolation(params):
    """Run the seven-state isolation model under three isolation scenarios."""
    base = params["ISOLATION_SEIR"]
    scenarios = {
        "no isolation": {**base, "q": 0.0, "lambda_val": 0.0, "alpha": 0.0},
        "PRD isolation (q=1e-6)": dict(base),
        "enhanced isolation (q=1e-4)": {**base, "q": 1e-4},
    }
    curves = {}
    lines = ["Seven-state SEIR model with isolation"]
    for name, cfg in scenarios.items():
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        curves[name] = {"time": model.time, "S": model.S, "I": model.I,
                        "H": model.H, "Sq": model.Sq, "Eq": model.Eq, "R": model.R}
        peak_day = int(np.argmax(model.I))
        lines.append(
            f"{name}: peak infectious {model.I[peak_day]:.4f} (day {peak_day}); "
            f"final recovered {model.R[-1]:.4f}; final hospitalised {model.H[-1]:.4f}; "
            f"final isolated {model.Sq[-1] + model.Eq[-1]:.4f}")
    plot_isolation_comparison(curves, os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    return lines


def make_frame_saver(interval, directory):
    """Build a callback that stores animation frames every ``interval`` steps."""
    def saver(step, model):
        if step % interval == 0:
            plot_spatial_frame(model.individuals, model.grid_size, step,
                               os.path.join(directory, f"frame_{step // interval}.png"))
    return saver


def run_spatial(params):
    """Run the spatial Brownian model with and without isolation strategies."""
    base = params["SPATIAL"]
    full = IsolationStrategy(base["v1"], base["v2"], base["isolation_duration"])
    strategies = {
        "no isolation": IsolationStrategy(0.0, 0.0, base["isolation_duration"]),
        "exposed isolation only": IsolationStrategy(base["v1"], 0.0, base["isolation_duration"]),
        "infectious isolation only": IsolationStrategy(0.0, base["v2"], base["isolation_duration"]),
        "full isolation strategy": full,
    }
    results = {}
    for name, strategy in strategies.items():
        cfg = {**base, **strategy.to_config()}
        model = SpatialBrownianModel(cfg)
        callback = make_frame_saver(FRAME_INTERVAL, FRAME_DIR) if name == "full isolation strategy" else None
        results[name] = model.run_simulation(frame_callback=callback)
        consistency = validate_consistency(
            {key: results[name][key] for key in ("S", "E", "I", "R")}, base["num_individuals"])
        for message in consistency.error_messages:
            LOGGER.warning("Spatial %s: %s", name, message)

    plot_spatial_timeseries(results["full isolation strategy"],
                            os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"),
                            baseline=results["no isolation"])

    lines = [f"Spatial Brownian model: {base['num_individuals']} individuals, "
             f"{base['grid_size']}x{base['grid_size']} grid, sigma={base['sigma']}, beta={base['beta']}"]
    baseline_total = None
    for name, res in results.items():
        peak = int(np.max(res["I"]))
        peak_step = int(np.argmax(res["I"]))
        total = int(base["num_individuals"] - res["S"][-1])
        if name == "no isolation":
            baseline_total = total
        reduction = ""
        if baseline_total and name != "no isolation":
            reduction = f"; reduction in total infected vs no isolation {100 * (1 - total / baseline_total):.1f}%"
        lines.append(f"{name}: peak infectious {peak} (step {peak_step}); "
                     f"total infected {total}; final recovered {int(res['R'][-1])}{reduction}")
    write_lines(os.path.join(RESULT_DIR, "spatial_isolation_effect.txt"), lines)
    return lines


def run_latent(params):
    """Compare SEIR models with and without infectiousness during incubation."""
    latent_k = params["LATENT"]["latent_infectiousness"]
    rows = latent_period_comparison(params["SEIR"], latent_k)
    return write_latent_comparison(
        rows, latent_k, os.path.join(RESULT_DIR, "latent_period_comparison.txt"))


def run_sensitivity(params):
    """Run the parameter sensitivity analysis for SIR and SEIR."""
    ratio = params["SENSITIVITY"]["perturbation_ratio"]
    df, elasticities = run_sensitivity_analysis(params, ratio)
    return write_sensitivity_outputs(
        df, elasticities, ratio,
        os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"))


def _run_step(name, func, params, status):
    """Run one pipeline step, recording success or failure without aborting."""
    try:
        lines = func(params)
        status[name] = "ok"
        LOGGER.info("Step '%s' finished", name)
        return lines
    except Exception as exc:  # pylint: disable=broad-except
        LOGGER.exception("Step '%s' failed: %s", name, exc)
        status[name] = f"failed ({exc})"
        return [f"Step failed: {exc}"]


def main(argv=None):
    """Run the complete project pipeline and return an exit code."""
    del argv  # no command-line options are currently required
    configure_logging()
    ensure_output_dirs()
    if not os.path.isfile(PARAMETER_FILE):
        save_parameters(get_default_parameters(), PARAMETER_FILE)
    params = load_parameters(PARAMETER_FILE)
    check = validate_parameters(params)
    for message in check.warnings:
        LOGGER.warning("Parameter check: %s", message)
    if not check.is_valid:
        for message in check.error_messages:
            LOGGER.error("Parameter error: %s", message)
        return 1

    status = {}
    sections = []
    steps = [
        ("Classic SI/SIR/SEIR models", run_classic_models),
        ("Data analysis and parameter estimation", run_data_analysis),
        ("Seven-state isolation model", run_isolation),
        ("Spatial Brownian model", run_spatial),
        ("Latent period comparison", run_latent),
        ("Sensitivity analysis", run_sensitivity),
    ]
    for title, func in steps:
        sections.append((title, _run_step(title, func, params, status)))

    sections.append(("Step status", [f"{name}: {state}" for name, state in status.items()]))
    write_analysis_summary(os.path.join(REPORT_DIR, "analysis_summary.txt"), sections)
    LOGGER.info("Analysis summary written to %s", os.path.join(REPORT_DIR, "analysis_summary.txt"))
    failed = [name for name, state in status.items() if state != "ok"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
