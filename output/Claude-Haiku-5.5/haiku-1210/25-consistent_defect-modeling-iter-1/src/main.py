"""Main entry point: runs every module and writes all outputs.

Usage (from the project root):
    python src/main.py
"""

import logging
import os
import sys

import numpy as np

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (CONFIG_DIR, EPIDEMIC_DATA_PATH, HUBEI_POPULATION,  # noqa: E402
                    IMAGES_DIR, ISOLATION_SEIR_DEFAULTS, LATENT_WINDOW_DAYS,
                    MODEL_CONFIG_PATH, PROCESSED_DATA_DIR, REPORTS_DIR,
                    RESULTS_DIR, SPATIAL_DEFAULTS, SPATIAL_FRAME_INTERVAL,
                    SPATIAL_FRAMES_DIR)
from data_management import (check_result_consistency, ensure_directories,  # noqa: E402
                             export_default_config, write_text)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_latent_period, compare_models,  # noqa: E402
                              sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, save_estimation_report  # noqa: E402
from report_generator import write_analysis_summary  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir,  # noqa: E402
                           plot_si, plot_sir, plot_spatial_timeseries,
                           save_spatial_frame)

logger = logging.getLogger("main")

SENSITIVITY_CSV = os.path.join(RESULTS_DIR, "sensitivity_analysis.csv")
SENSITIVITY_SUMMARY = os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt")
MODEL_COMPARISON = os.path.join(RESULTS_DIR, "model_comparison.txt")
LATENT_COMPARISON = os.path.join(RESULTS_DIR, "latent_period_comparison.txt")
PARAMETER_ESTIMATION = os.path.join(RESULTS_DIR, "parameter_estimation.txt")
ANALYSIS_SUMMARY = os.path.join(REPORTS_DIR, "analysis_summary.txt")

# Isolation strategy configurations compared in the spatial study:
# (label, exposed rate v1, infectious rate v2, duration days).
SPATIAL_STRATEGIES = [
    ("no isolation", 0.0, 0.0, 14),
    ("default (v1=1/5, v2=1/3, 14 d)", 1.0 / 5.0, 1.0 / 3.0, 14),
    ("strong (v1=0.5, v2=0.5, 14 d)", 0.5, 0.5, 14),
    ("long duration (v1=1/5, v2=1/3, 28 d)", 1.0 / 5.0, 1.0 / 3.0, 28),
]


def _output_directories():
    return [IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR,
            REPORTS_DIR, CONFIG_DIR]


def _run_step(name, function, sections, *args):
    """Run one pipeline step; errors are logged and reported, not fatal."""
    try:
        return function(sections, *args)
    except Exception as exc:  # noqa: BLE001 - keep the remaining steps running
        logger.error("step '%s' failed: %s", name, exc)
        sections.append((f"{name} (failed)", f"Error: {exc}"))
        return None


# ---------------------------------------------------------------- basic models
def demonstrate_edge_cases():
    """Feed invalid and edge-case parameters to the SIR model and report results."""
    cases = [
        ("negative beta", {"beta": -0.05}),
        ("gamma = 0", {"gamma": 0.0}),
        ("abnormal initial conditions", {"S0": 9000}),
        ("incorrect time step", {"dt": 2.0}),
        ("non-positive population", {"N": 0}),
        ("non-integer simulation length", {"days": 10.5}),
    ]
    lines = []
    for label, override in cases:
        try:
            model = SIRModel(override)
            lines.append(f"{label}: accepted; R0 = {model.basic_reproduction_number}; "
                         f"notes = {model.warnings}")
        except ValueError as exc:
            lines.append(f"{label}: rejected -> {exc}")
    return "\n".join(lines)


def run_basic_models(sections):
    """Run SI, SIR and SEIR models and save their figures."""
    si_model = SIModel()
    si_result = si_model.run_simulation()
    plot_si(si_result, si_model.simulation_days,
            os.path.join(IMAGES_DIR, "SI_model_result.png"))
    si_issues = check_result_consistency(si_result, si_model.population)

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, os.path.join(IMAGES_DIR, "SIR_model_result.png"),
             sir_model.basic_reproduction_number)
    sir_issues = check_result_consistency(sir_result, sir_model.N)

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    seir_issues = check_result_consistency(seir_result, seir_model.N)

    text = [
        f"SI: {si_model.simulation_days} days, final S = {si_result['S'][-1]:.1f}, "
        f"final I = {si_result['I'][-1]:.1f}; consistency issues: {si_issues or 'none'}",
        f"SIR: R0 = {sir_model.basic_reproduction_number:.3f}, peak I = "
        f"{sir_result['I'].max():.1f}, final R = {sir_result['R'][-1]:.1f}; "
        f"consistency issues: {sir_issues or 'none'}",
        f"SEIR: R0 = {seir_result['R0_basic']:.3f}, peak I = "
        f"{seir_result['I'].max():.1f}; consistency issues: {seir_issues or 'none'}",
        "",
        "Parameter validation and edge cases (SIR):",
        demonstrate_edge_cases(),
    ]
    sections.append(("Classic model simulations", "\n".join(text)))
    return sir_model


# ------------------------------------------------------------------ real data
def run_data_pipeline(sections):
    """Load the Hubei data, write processed files and return the compartments."""
    if not os.path.isfile(EPIDEMIC_DATA_PATH):
        logger.warning("data file not found: %s", EPIDEMIC_DATA_PATH)
        sections.append(("Real data", f"Data file not found: {EPIDEMIC_DATA_PATH}. "
                                      "Real-data steps were skipped."))
        return None
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_DATA_PATH):
        sections.append(("Real data", "The data file could not be loaded."))
        return None
    processor.write_mapping_log(os.path.join(RESULTS_DIR, "column_mapping_log.txt"))
    processor.save_raw_csv(os.path.join(PROCESSED_DATA_DIR, "raw_epidemic_data.csv"))
    compartments = processor.compute_compartments(HUBEI_POPULATION, LATENT_WINDOW_DAYS)
    processor.export_processed_files(PROCESSED_DATA_DIR)
    integrity = processor.integrity_report()
    sections.append(("Data preprocessing", "\n".join(
        [f"Column mapping accuracy: {processor.mapping_accuracy:.2%}"]
        + [f"Integrity: {item}" for item in integrity])))
    return compartments


def run_estimation_and_comparison(compartments, sections):
    """Fit SIR and SEIR to the data, then compare their prediction errors."""
    population = HUBEI_POPULATION
    observed_i = compartments["I"].to_numpy(dtype=float)
    observed_r = compartments["R"].to_numpy(dtype=float)
    observed_e = compartments["E"].to_numpy(dtype=float)
    days = len(observed_i) - 1

    estimator = ParameterEstimator(method="least_squares", tolerance=1e-8)
    sir_fit = estimator.fit_sir(observed_i, observed_r, population)
    seir_fit = estimator.fit_seir(observed_i, observed_r, population,
                                  observed_E=observed_e)
    save_estimation_report([sir_fit, seir_fit], PARAMETER_ESTIMATION,
                           method=estimator.method)

    sir_pred = SIRModel({
        "N": population, "beta": sir_fit.fitted_beta, "gamma": sir_fit.fitted_gamma,
        "S0": population - observed_i[0] - observed_r[0],
        "I0": observed_i[0], "R0": observed_r[0], "days": days, "dt": 0.1,
    }).run_simulation()
    seir_pred = SEIRModel({
        "N": population, "beta": seir_fit.fitted_beta, "sigma": seir_fit.fitted_sigma,
        "gamma": seir_fit.fitted_gamma, "r": 1.0,
        "S0": population - observed_e[0] - observed_i[0] - observed_r[0],
        "E0": observed_e[0], "I0": observed_i[0], "R0": observed_r[0],
        "days": days, "dt": 0.1, "latent_infectious": False,
    }).run_simulation()

    evaluations = compare_models(observed_i, {"SIR": sir_pred["I"],
                                              "SEIR": seir_pred["I"]},
                                 MODEL_COMPARISON)
    estimation_text = "\n".join([
        f"SIR: beta={sir_fit.fitted_beta:.5f}, gamma={sir_fit.fitted_gamma:.5f}, "
        f"RMSE={sir_fit.error:.2f}",
        f"SEIR: beta={seir_fit.fitted_beta:.5f}, sigma={seir_fit.fitted_sigma:.5f}, "
        f"gamma={seir_fit.fitted_gamma:.5f}, RMSE={seir_fit.error:.2f}",
    ])
    accuracy_text = "\n".join(
        f"{name}: MSE={item.mse:.2f}, MAE={item.mae:.2f}"
        for name, item in evaluations.items())
    fit_text = (f"Observed days: {len(observed_i)}. The SIR fit reproduces the "
                f"infectious and removed curves with RMSE {sir_fit.error:.2f}; the SEIR "
                f"fit uses the same data with an additional latent compartment.")
    sections.append(("Parameter estimation", estimation_text))
    sections.append(("Model fit assessment", fit_text))
    sections.append(("Prediction accuracy", accuracy_text))
    sections.append(("Model comparison conclusions",
                     f"Lowest prediction error: "
                     f"{min(evaluations.values(), key=lambda e: e.mse).model_name}"))


# ---------------------------------------------------------------- isolation
def _isolation_states(model):
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "R": model.R, "Sq": model.Sq, "Eq": model.Eq, "H": model.H}


def run_isolation_study(sections):
    """Compare the seven-state model with and without isolation (q = 0 vs q)."""
    no_isolation = IsolationSEIRModel(dict(ISOLATION_SEIR_DEFAULTS, q=0.0))
    no_isolation.solve_ode()
    with_isolation = IsolationSEIRModel(ISOLATION_SEIR_DEFAULTS)
    with_isolation.solve_ode()
    base_states = _isolation_states(no_isolation)
    iso_states = _isolation_states(with_isolation)
    plot_isolation_comparison(base_states, iso_states,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    peak_base = float(np.max(no_isolation.I))
    peak_iso = float(np.max(with_isolation.I))
    reduction = (1.0 - peak_iso / peak_base) * 100.0 if peak_base > 0 else 0.0
    issues = check_result_consistency(iso_states, with_isolation.N)
    text = (f"Peak infectious without isolation: {peak_base:.1f}\n"
            f"Peak infectious with isolation (q={ISOLATION_SEIR_DEFAULTS['q']}): "
            f"{peak_iso:.1f}\n"
            f"Reduction of peak: {reduction:.3f}%\n"
            f"Consistency issues: {issues or 'none'}")
    sections.append(("Isolation mechanism", text))


# ------------------------------------------------------------------ spatial
def run_spatial_study(sections):
    """Run the spatial Brownian model with several isolation strategies."""
    grid = SPATIAL_DEFAULTS["grid_size"]
    results = {}
    for label, v1, v2, duration in SPATIAL_STRATEGIES:
        strategy = IsolationStrategy(v1, v2, duration)
        config = strategy.apply_to(SPATIAL_DEFAULTS)
        model = SpatialBrownianModel(config)
        if label.startswith("default"):
            def save_frame(day, individuals):
                save_spatial_frame(individuals, grid, day,
                                   os.path.join(SPATIAL_FRAMES_DIR, f"frame_{day}.png"))
            history = model.run_simulation(snapshot_callback=save_frame,
                                           snapshot_interval=SPATIAL_FRAME_INTERVAL)
        else:
            history = model.run_simulation()
        results[label] = history

    baseline = results["no isolation"]
    plot_spatial_timeseries(results["default (v1=1/5, v2=1/3, 14 d)"],
                            os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"),
                            baseline=baseline)
    lines = ["Spatial Brownian SEIR model (2500 individuals, 50x50 grid)", ""]
    base_peak = float(np.max(baseline["I"]))
    for label, history in results.items():
        peak = float(np.max(history["I"]))
        final_r = float(history["R"][-1])
        inhibition = (1.0 - peak / base_peak) * 100.0 if base_peak > 0 else 0.0
        lines.append(f"{label}: peak I = {peak:.0f}, final R = {final_r:.0f}, "
                     f"peak inhibition = {inhibition:.2f}%")
    sections.append(("Spatial transmission and isolation", "\n".join(lines)))


# ---------------------------------------------------------- sensitivity/latent
def run_sensitivity_and_latent(sections):
    """Sensitivity analysis and latent-period infectiousness comparison."""
    frame = sensitivity_analysis(SENSITIVITY_CSV, SENSITIVITY_SUMMARY)
    sections.append(("Sensitivity analysis", f"Rows written: {len(frame)} "
                                             f"({SENSITIVITY_CSV})"))
    results = compare_latent_period(LATENT_COMPARISON)
    text = "\n".join(f"{item.scenario}: peak I = {item.peak_infected:.1f}, "
                     f"final size = {item.final_size:.1f}, R0 = {item.r0_basic:.3f}"
                     for item in results)
    sections.append(("Latent period infectiousness", text))


# ---------------------------------------------------------------------- main
def main():
    """Run the complete project and write all output files."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ensure_directories(_output_directories())
    export_default_config(MODEL_CONFIG_PATH)

    sections = []
    _run_step("Classic models", run_basic_models, sections)
    compartments = _run_step("Real data", run_data_pipeline, sections)
    if compartments is not None:
        _run_step("Parameter estimation and comparison",
                  run_estimation_and_comparison, sections, compartments)
    _run_step("Isolation study", run_isolation_study, sections)
    _run_step("Spatial study", run_spatial_study, sections)
    _run_step("Sensitivity and latent period", run_sensitivity_and_latent, sections)

    write_analysis_summary(ANALYSIS_SUMMARY, sections)
    logger.info("analysis report written to %s", ANALYSIS_SUMMARY)


if __name__ == "__main__":
    main()
