"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):  python src/main.py
"""

import logging
import sys
import time
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_latent_infectiousness,  # noqa: E402
                              compare_models, run_sensitivity_analysis,
                              write_analysis_summary, write_latent_comparison,
                              write_model_comparison, write_seir_summary,
                              write_sensitivity_summary)
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULT  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.isolation_strategy import PREDEFINED_STRATEGIES  # noqa: E402
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULT  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import DEFAULT_CONFIG as SI_DEFAULT  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULT  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULT  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir_model,  # noqa: E402
                           plot_si_model, plot_sir_model,
                           plot_spatial_frames, plot_spatial_timeseries)

logger = logging.getLogger("epidemic")


def setup_logging():
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")


def default_configuration():
    """Default parameters of every model (written to config/model_parameters.json)."""
    return {
        "si": SI_DEFAULT,
        "sir": SIR_DEFAULT,
        "seir": SEIR_DEFAULT,
        "isolation_seir": ISO_DEFAULT,
        "spatial": SPATIAL_DEFAULT,
    }


def run_classic_models(params):
    """PRD 2.1: SI, SIR and SEIR simulations with their figures."""
    lines = []
    si_result = SIModel(params["si"]).run_simulation()
    plot_si_model(si_result, config.IMAGES_DIR / "SI_model_result.png")
    lines.append(f"SI: infected on day {len(si_result['I']) - 1} = "
                 f"{si_result['I'][-1]:.2f} of N = {params['si']['N']}")

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, config.IMAGES_DIR / "SIR_model_result.png",
                   sir_model.basic_reproduction_number)
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
                 f"peak infected = {float(np.max(sir_result['I'])):.2f}")

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, config.IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(config.DATA_OUTPUT_DIR / "seir_summary.txt", seir_result, seir_model)
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.3f}; peak infected = "
                 f"{float(np.max(seir_result['I'])):.2f}")
    return lines


def run_real_data_pipeline(params):
    """PRD 2.2: data preprocessing, parameter estimation and model verification."""
    lines = []
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        return [f"Data loading failed: {processor.last_error}"]
    lines.extend(f"Data warning: {w}" for w in processor.warnings)
    lines.append(f"Loaded {len(processor.raw_data)} daily records")

    population = config.HUBEI_POPULATION
    table = processor.compute_compartments(population, config.LATENT_DAYS)
    processor.save_processed_files(config.DATA_OUTPUT_DIR)

    time_axis = np.arange(len(table), dtype=float)
    observed_i = table["I"].to_numpy(dtype=float)
    observed_r = table["R"].to_numpy(dtype=float)
    s0 = float(table["S"].iloc[0])
    e0 = float(table["E"].iloc[0])
    i0 = float(table["I"].iloc[0])
    r0 = float(table["R"].iloc[0])

    estimator = ParameterEstimator(method="trf", convergence_tolerance=1e-8)
    sir_fit = estimator.estimate_sir(time_axis, observed_i, observed_r, population,
                                     (s0, i0 + e0, r0))
    seir_fit = estimator.estimate_seir(time_axis, observed_i, observed_r, population,
                                       (s0, e0, i0, r0))
    write_estimation_report(config.RESULTS_DIR / "parameter_estimation.txt",
                            sir_fit, seir_fit)
    lines.append(f"SIR fit: " + ", ".join(
        f"{p.parameter_name}={p.fitted_value:.4g}" for p in sir_fit["parameters"]))
    lines.append(f"SEIR fit: " + ", ".join(
        f"{p.parameter_name}={p.fitted_value:.4g}" for p in seir_fit["parameters"]))

    steps = len(table) - 1
    sir_params = {p.parameter_name: p.fitted_value for p in sir_fit["parameters"]}
    seir_params = {p.parameter_name: p.fitted_value for p in seir_fit["parameters"]}
    sir_pred = SIRModel({"N": population, "beta": sir_params["beta"],
                         "gamma": sir_params["gamma"], "S0": s0, "I0": i0 + e0,
                         "R0": r0, "days": steps, "dt": 0.1}).run_simulation()
    seir_pred = SEIRModel({"N": population, "beta": seir_params["beta"],
                           "sigma": seir_params["sigma"], "gamma": seir_params["gamma"],
                           "S0": s0, "E0": e0, "I0": i0, "R0": r0,
                           "days": steps, "dt": 0.1}).run_simulation()
    observed = {"I": observed_i, "R": observed_r}
    predictions = {"SIR": {"I": sir_pred["I"], "R": sir_pred["R"]},
                   "SEIR": {"I": seir_pred["I"], "R": seir_pred["R"]}}
    comparison = compare_models(observed, predictions)
    write_model_comparison(config.RESULTS_DIR / "model_comparison.txt", comparison,
                           len(table))
    for model, errors in comparison.items():
        summary = ", ".join(f"{e.metric_name}={e.value:.2f}" for e in errors)
        lines.append(f"{model} prediction errors: {summary}")
    return lines


def run_isolation_model(params):
    """PRD 2.3: isolation SEIR model with and without isolation of susceptibles."""
    base = dict(params["isolation_seir"])
    with_isolation = IsolationSEIRModel(base)
    with_isolation.solve_ode()
    without_isolation = IsolationSEIRModel(dict(base, q=0.0))
    without_isolation.solve_ode()

    scenarios = {}
    lines = []
    for label, model in (("with isolation", with_isolation),
                         ("without isolation", without_isolation)):
        cumulative = model.N - model.S - model.Sq
        scenarios[label] = {"I": model.I, "cumulative": cumulative}
        lines.append(f"{label}: peak infectious = {float(np.max(model.I)):.2f} on day "
                     f"{int(np.argmax(model.I))}; cumulative infections on day "
                     f"{model.days} = {float(cumulative[-1]):.2f}")
    plot_isolation_comparison(with_isolation.time, scenarios,
                              config.IMAGES_DIR / "isolation_comparison.png")
    return lines


def run_spatial_model(params):
    """PRD 2.4: spatial Brownian SEIR model, isolation strategies and animation frames."""
    base = params["spatial"]
    results = {}
    lines = []
    for strategy in PREDEFINED_STRATEGIES:
        model = SpatialBrownianModel(strategy.apply_to(base))
        results[strategy.name] = model.run_simulation()

    baseline = results["no_isolation"]
    num = base["num_individuals"]
    for name, result in results.items():
        ever_infected = num - int(result["S"][-1])
        reduction = 0.0
        if float(np.max(baseline["I"])) > 0:
            reduction = (1.0 - float(np.max(result["I"])) / float(np.max(baseline["I"]))) * 100.0
        lines.append(f"{name}: peak infectious = {int(np.max(result['I']))}; "
                     f"ever infected = {ever_infected}; peak reduction vs no isolation = "
                     f"{reduction:.1f}%")

    full = results["full_isolation"]
    plot_spatial_timeseries(full, config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    plot_spatial_frames(full["snapshots"], base["grid_size"], config.SPATIAL_FRAMES_DIR)
    lines.append(f"Animation frames written to {config.SPATIAL_FRAMES_DIR}")
    return lines


def run_sensitivity(params):
    """PRD 2.5: parameter sensitivity analysis of the SEIR model."""
    table = run_sensitivity_analysis(params["seir"])
    table.to_csv(config.RESULTS_DIR / "sensitivity_analysis.csv", index=False)
    write_sensitivity_summary(config.RESULTS_DIR / "sensitivity_analysis_summary.txt", table)
    return [f"Sensitivity rows computed: {len(table)}",
            "Details in results/sensitivity_analysis_summary.txt"]


def run_latent_comparison(params):
    """PRD 2.5: comparison of models with and without incubation-period infectiousness."""
    results = compare_latent_infectiousness(params["seir"], epsilon_infectious=0.5)
    write_latent_comparison(config.RESULTS_DIR / "latent_period_comparison.txt", results)
    return [f"{label}: peak infected = {metrics['peak_infected']:.2f}, "
            f"total infected = {metrics['total_infected']:.2f}"
            for label, metrics in results.items()]


def main():
    """Run the full pipeline. Each step is isolated so that one failure does not stop the rest."""
    setup_logging()
    started = time.perf_counter()
    config.ensure_output_dirs()
    params = config.load_or_create_configuration(default_configuration())

    steps = [
        ("Classic models (SI, SIR, SEIR)", run_classic_models),
        ("Real data modelling and verification", run_real_data_pipeline),
        ("Isolation SEIR model", run_isolation_model),
        ("Spatial Brownian model", run_spatial_model),
        ("Sensitivity analysis", run_sensitivity),
        ("Latent period comparison", run_latent_comparison),
    ]
    sections = []
    for title, step in steps:
        logger.info("Running: %s", title)
        try:
            lines = step(params)
        except Exception as exc:  # keep going so that the other outputs are produced
            logger.exception("Step '%s' failed", title)
            lines = [f"FAILED: {exc}"]
        sections.append((title, lines))

    elapsed = time.perf_counter() - started
    sections.append(("Run information", [f"Total execution time: {elapsed:.2f} s",
                                         f"Output directory: {config.OUTPUT_DIR}"]))
    write_analysis_summary(config.REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("Done in %.2f s. Outputs are in %s", elapsed, config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
