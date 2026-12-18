"""Program entry point: runs every model, the real-data pipeline, the isolation study,
the spatial Brownian simulation, the evaluation modules and writes the reports."""

import argparse
import logging
import os
import sys
import traceback

import numpy as np

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import config as cfg  # noqa: E402
from config import (  # noqa: E402
    DATA_OUTPUT_DIR,
    FRAMES_DIR,
    HUBEI_POPULATION,
    IMAGES_DIR,
    MODEL_CONFIG_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_directories,
    save_json_config,
    write_text_lines,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    compute_elasticities,
    compute_prediction_error,
    latent_period_comparison,
    run_sensitivity_analysis,
    save_sensitivity_csv,
    summarize_trajectory,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from report_generator import write_analysis_summary  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

LOGGER = logging.getLogger("main")
RANDOM_SEED = 2024
ESTIMATION_METHOD = "least_squares"
ESTIMATION_TOLERANCE = 1e-8
LATENT_DAYS = 5


def setup_logging(verbose=False):
    """Configure console logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def safe_run(label, func, *args, **kwargs):
    """Run one stage; on failure log the error and return None so other stages continue."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # keeps the rest of the program running
        LOGGER.error("%s failed: %s", label, exc)
        LOGGER.debug(traceback.format_exc())
        return None


def default_configurations():
    """Default parameter sets written to config/model_params.json."""
    return {
        "random_seed": RANDOM_SEED,
        "SI": SIModel.DEFAULT_CONFIG,
        "SIR": SIRModel.DEFAULT_CONFIG,
        "SEIR": SEIRModel.DEFAULT_CONFIG,
        "IsolationSEIR": IsolationSEIRModel.DEFAULT_CONFIG,
        "SpatialBrownian": SpatialBrownianModel.DEFAULT_CONFIG,
        "estimation": {
            "method": ESTIMATION_METHOD,
            "tolerance": ESTIMATION_TOLERANCE,
            "latent_days": LATENT_DAYS,
            "population": HUBEI_POPULATION,
        },
    }


def run_si_model():
    """SI model simulation and figure."""
    model = SIModel()
    result = model.run_simulation()
    path = plot_si_result(result, os.path.join(IMAGES_DIR, "SI_model_result.png"), model.N)
    return [
        f"N = {model.N}, beta = {model.beta}, r = {model.r}, S0 = {model.S0}, I0 = {model.I0}",
        f"Infected at day {model.days}: {result['I'][-1]:.2f}",
        f"Figure: {path}",
    ]


def run_sir_model():
    """SIR model simulation, figure, and edge-case demonstrations of parameter validation."""
    model = SIRModel()
    result = model.run_simulation()
    path = plot_sir_result(result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    lines = [
        f"beta = {model.beta}, gamma = {model.gamma}, basic reproduction number R0 = {model.basic_reproduction_number:.3f}",
        f"Peak infected: {result['I'].max():.2f} at day {int(np.argmax(result['I']))}",
        f"Figure: {path}",
        "Edge-case handling:",
    ]
    cases = [
        ("gamma = 0", {"gamma": 0.0}),
        ("negative beta", {"beta": -0.05}),
        ("negative population", {"N": -5}),
        ("initial conditions not summing to N", {"S0": 5000}),
        ("time step longer than simulation", {"days": 5, "dt": 10.0}),
    ]
    for label, override in cases:
        try:
            SIRModel(override)
            lines.append(f"  {label}: accepted (unexpected)")
        except ValueError as exc:
            lines.append(f"  {label}: rejected -> {exc}")
    return lines


def run_seir_model():
    """SEIR model simulation, figure and summary file."""
    model = SEIRModel()
    result = model.run_simulation()
    path = plot_seir_result(result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"), "SEIR model")
    metrics = summarize_trajectory(result, model.N)
    summary_lines = [
        "SEIR model summary",
        f"N = {model.N}, beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}, r = {model.r}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infected = {metrics['peak_infected']:.2f} at day {metrics['peak_day']}",
        f"Final epidemic size fraction = {metrics['final_size_fraction']:.4f}",
        f"Figure: {path}",
    ]
    write_text_lines(os.path.join(DATA_OUTPUT_DIR, "seir_summary.txt"), summary_lines)
    return summary_lines[1:]


def run_real_data_pipeline(data_path):
    """Load the Hubei data, derive S/E/I/R, fit SIR and SEIR, compare models.

    Returns a dictionary with the report lines of each stage, or None if the data
    could not be loaded.
    """
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        LOGGER.warning("real data unavailable (%s); data-driven stages are skipped", data_path)
        write_text_lines(
            os.path.join(RESULTS_DIR, "data_status.txt"),
            [f"Real data could not be loaded from {data_path}.", "See the match log for details."],
        )
        return None

    os.makedirs(DATA_OUTPUT_DIR, exist_ok=True)
    processor.write_match_log(os.path.join(DATA_OUTPUT_DIR, "match_log.txt"))
    daily = processor.compute_daily_states(population=HUBEI_POPULATION, latent_days=LATENT_DAYS)
    processor.write_processed_files(daily, DATA_OUTPUT_DIR)

    estimator = ParameterEstimator(method=ESTIMATION_METHOD, tolerance=ESTIMATION_TOLERANCE)
    sir_outcome = estimator.fit_sir(daily, HUBEI_POPULATION)
    seir_outcome = estimator.fit_seir(daily, HUBEI_POPULATION)
    outcomes = [sir_outcome, seir_outcome]
    write_estimation_report(
        outcomes,
        os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
        ESTIMATION_METHOD,
        source_description=str(data_path),
    )

    observed_active = daily["I"].to_numpy(dtype=float)
    predictions = {o["model"]: o["predicted"]["I"] for o in outcomes}
    rows, best = compare_models(observed_active, predictions)
    errors = {row["model"]: compute_prediction_error(observed_active, predictions[row["model"]]) for row in rows}
    notes = [f"Data rows used: {len(daily)}"]
    write_model_comparison(rows, best, os.path.join(RESULTS_DIR, "model_comparison.txt"), notes)

    fit_lines = []
    for o in outcomes:
        fit_lines.append(f"{o['model']}: RMSE(I) = {o['rmse']['I']:.2f}, RMSE(R) = {o['rmse']['R']:.2f}")
    param_lines = []
    for o in outcomes:
        for p in o["parameters"]:
            param_lines.append(f"{o['model']} {p.parameter_name} = {p.fitted_value:.5f} (error {p.error:.5f})")
        if o["basic_reproduction_number"] is not None:
            param_lines.append(f"{o['model']} basic reproduction number = {o['basic_reproduction_number']:.3f}")
    accuracy_lines = [
        f"{row['model']}: MSE = {row['mse']:.2f}, MAE = {row['mae']:.2f}" for row in rows
    ]
    accuracy_lines.append(f"Best model by MSE: {best}")
    return {
        "fit": fit_lines,
        "parameters": param_lines,
        "accuracy": accuracy_lines,
        "best": best,
        "errors": errors,
        "daily_rows": len(daily),
    }


def run_sensitivity():
    """Sensitivity analysis of the SIR model with respect to beta and gamma."""
    rows = run_sensitivity_analysis(SIRModel.DEFAULT_CONFIG, parameters=("beta", "gamma"))
    save_sensitivity_csv(rows, os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"))
    elasticities = compute_elasticities(rows, parameters=("beta", "gamma"))
    write_sensitivity_summary(elasticities, os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    lines = []
    for name, metrics in elasticities.items():
        for metric, value in metrics.items():
            lines.append(f"{name} -> {metric}: elasticity {value:.4f}")
    return lines


def run_latent_period_study():
    """Compare SEIR with and without infectiousness during the latent period."""
    rows = latent_period_comparison(SEIRModel.DEFAULT_CONFIG, epsilons=(0.0, 1.0))
    write_latent_period_comparison(rows, os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    return [
        f"{row['scenario']}: peak {row['peak_infected']:.1f}, final size {row['final_size_fraction']:.4f}"
        for row in rows
    ]


def run_isolation_study():
    """Isolation SEIR model with and without isolation of susceptible and exposed people."""
    base = dict(IsolationSEIRModel.DEFAULT_CONFIG)
    with_iso = IsolationSEIRModel(base).solve_ode().results()
    without_cfg = dict(base, q=0.0)
    without_iso = IsolationSEIRModel(without_cfg).solve_ode().results()
    path = plot_isolation_comparison(with_iso, without_iso, os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    peak_with = float(np.max(with_iso["I"]))
    peak_without = float(np.max(without_iso["I"]))
    total_with = float(base["N"] - with_iso["S"][-1] - with_iso["Sq"][-1])
    total_without = float(base["N"] - without_iso["S"][-1] - without_iso["Sq"][-1])
    return [
        f"Peak infectious with isolation: {peak_with:.1f}; without: {peak_without:.1f}",
        f"Cumulative infections (day {base['days']}) with isolation: {total_with:.1f}; without: {total_without:.1f}",
        f"Figure: {path}",
    ]


def run_spatial_study():
    """Spatial Brownian SEIR simulation with and without isolation strategies."""
    base = dict(SpatialBrownianModel.DEFAULT_CONFIG)
    np.random.seed(RANDOM_SEED)
    isolated_model = SpatialBrownianModel(base)
    iso_series = isolated_model.run_simulation()

    np.random.seed(RANDOM_SEED)
    free_model = SpatialBrownianModel(dict(base, v1=0.0, v2=0.0))
    free_series = free_model.run_simulation()

    plot_spatial_timeseries(isolated_model.history, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    frame_paths = save_spatial_frames(isolated_model.history, isolated_model.grid_size, FRAMES_DIR)

    n_total = float(isolated_model.num_individuals)
    peak_iso = float(iso_series["I"].max())
    peak_free = float(free_series["I"].max())
    ever_iso = n_total - iso_series["S"][-1]
    ever_free = n_total - free_series["S"][-1]
    inhibition = 1.0 - ever_iso / ever_free if ever_free > 0 else float("nan")
    return [
        f"Individuals: {isolated_model.num_individuals}, grid: {isolated_model.grid_size}x{isolated_model.grid_size}",
        f"Peak infectious with isolation: {peak_iso:.0f}; without isolation: {peak_free:.0f}",
        f"Total ever infected with isolation: {ever_iso:.0f}; without: {ever_free:.0f}",
        f"Inhibition of transmission by isolation: {inhibition:.2%}",
        f"Animation frames written: {len(frame_paths)} in {FRAMES_DIR}",
    ]


def write_reports(sections):
    """Write output/reports/analysis_summary.txt."""
    return write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"), sections)


def parse_args(argv=None):
    """Command-line arguments."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion infectious disease models")
    parser.add_argument("--data", default=cfg.RAW_DATA_PATH, help="path to the Hubei Excel data file")
    parser.add_argument("--seed", type=int, default=RANDOM_SEED, help="random seed for stochastic models")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the whole program; returns the process exit code."""
    args = parse_args(argv)
    setup_logging(args.verbose)
    ensure_directories()
    np.random.seed(args.seed)

    defaults = default_configurations()
    defaults["random_seed"] = args.seed
    safe_run("configuration export", save_json_config, MODEL_CONFIG_PATH, defaults)

    sections = []

    si_lines = safe_run("SI model", run_si_model)
    sections.append(("1. SI model", si_lines or ["SI model failed; see log."]))

    sir_lines = safe_run("SIR model", run_sir_model)
    sections.append(("2. SIR model and parameter validation", sir_lines or ["SIR model failed; see log."]))

    seir_lines = safe_run("SEIR model", run_seir_model)
    sections.append(("3. SEIR model", seir_lines or ["SEIR model failed; see log."]))

    pipeline = safe_run("real data pipeline", run_real_data_pipeline, args.data)
    if pipeline is None:
        pipeline_lines = ["Real data not available or pipeline failed; see log."]
        sections.append(("4. Model fit assessment", pipeline_lines))
        sections.append(("5. Parameter estimation", pipeline_lines))
        sections.append(("6. Prediction accuracy", pipeline_lines))
        sections.append(("7. Model comparison conclusion", pipeline_lines))
    else:
        sections.append(("4. Model fit assessment", pipeline["fit"]))
        sections.append(("5. Parameter estimation", pipeline["parameters"]))
        sections.append(("6. Prediction accuracy", pipeline["accuracy"]))
        conclusion = [f"The best-fitting model by MSE is {pipeline['best']}."]
        sections.append(("7. Model comparison conclusion", conclusion))

    sensitivity_lines = safe_run("sensitivity analysis", run_sensitivity)
    sections.append(("8. Sensitivity analysis", sensitivity_lines or ["Sensitivity analysis failed; see log."]))

    latent_lines = safe_run("latent period study", run_latent_period_study)
    sections.append(("9. Latent-period infectiousness", latent_lines or ["Study failed; see log."]))

    iso_lines = safe_run("isolation study", run_isolation_study)
    sections.append(("10. Isolation measures (7-state model)", iso_lines or ["Isolation study failed; see log."]))

    spatial_lines = safe_run("spatial study", run_spatial_study)
    sections.append(("11. Spatial Brownian transmission", spatial_lines or ["Spatial study failed; see log."]))

    report_path = safe_run("analysis report", write_reports, sections)
    if report_path:
        LOGGER.info("analysis summary written to %s", report_path)
    LOGGER.info("program finished; outputs are in %s", cfg.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
