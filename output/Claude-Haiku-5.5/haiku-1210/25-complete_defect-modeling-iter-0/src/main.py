"""Main entry point of the infectious disease modelling program.

Run from the project root with:  python src/main.py
Each stage is isolated so that a failure is logged and the remaining stages
still run. Outputs are written under output/.
"""

import logging
import os
import sys
from collections import OrderedDict
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

import project_config as pc
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    evaluate_model,
    run_sensitivity_analysis,
    summarize_epidemic,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from report import write_analysis_summary, write_seir_summary
from validation import (
    validate_compartments,
    validate_dataset,
    validate_parameters,
    validate_result_consistency,
)
from visualization import (
    plot_data_fit,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")

RANDOM_SEED = 2024
FRAME_STEP = 5

SPATIAL_STRATEGIES = OrderedDict([
    ("no isolation", (0.0, 0.0)),
    ("exposed isolation (v1=1/5)", (1.0 / 5.0, 0.0)),
    ("infectious isolation (v2=1/3)", (0.0, 1.0 / 3.0)),
    ("combined isolation", (1.0 / 5.0, 1.0 / 3.0)),
])


def setup_logging():
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")


def run_stage(name: str, func: Callable, *args) -> Tuple[Optional[object], Optional[str]]:
    """Run one pipeline stage. Returns (value, error_message)."""
    try:
        value = func(*args)
        logger.info("Stage finished: %s", name)
        return value, None
    except Exception as exc:  # a failing stage must not stop the other stages
        logger.exception("Stage failed: %s", name)
        return None, f"{name}: {exc}"


def format_check(check) -> str:
    status = "PASSED" if check.passed else "FAILED - " + check.error_message
    return f"{check.check_type}: {status}"


def run_classic_models(params: Dict, sections: Dict[str, List[str]]):
    """SI, SIR and SEIR simulations with their figures."""
    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    plot_si(si_result, os.path.join(pc.IMAGES_DIR, "SI_model_result.png"))

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, os.path.join(pc.IMAGES_DIR, "SIR_model_result.png"))

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, os.path.join(pc.IMAGES_DIR, "SEIR_model_result.png"))

    seir_summary = summarize_epidemic(seir_result, seir_model.N)
    write_seir_summary(os.path.join(pc.DATA_OUT_DIR, "seir_summary.txt"),
                       seir_summary, seir_result["R0_basic"])

    sir_summary = summarize_epidemic(sir_result, sir_model.N)
    consistency = validate_result_consistency(sir_result, sir_model.N)
    sections["Classic models"] = [
        f"SI: infected on day {si_model.days} = {si_result['I'][-1]:.2f} "
        f"(S = {si_result['S'][-1]:.2f})",
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
        f"peak infected = {sir_summary['peak_infectious']:.2f} on day "
        f"{sir_summary['peak_day']}; final recovered = {sir_summary['final_recovered']:.2f}",
        f"SEIR: R0 = {seir_result['R0_basic']:.3f}; peak infected = "
        f"{seir_summary['peak_infectious']:.2f} on day {seir_summary['peak_day']}",
        f"SIR conservation check: {format_check(consistency)}",
    ]
    return {"sir_config": params["sir"], "seir_config": params["seir"]}


def run_real_data(params: Dict, sections: Dict[str, List[str]]):
    """Load the Excel data, derive compartments and write the data files."""
    processor = DataProcessor()
    if not processor.load_raw_data(pc.RAW_DATA_FILE):
        raise RuntimeError(f"cannot load raw data from {pc.RAW_DATA_FILE}")
    population = params["data"]["population"]
    dataset_check = validate_dataset(processor.raw_data, processor.source_shape)
    compartments = processor.compute_compartments(population, params["data"]["latent_days"])
    processor.write_outputs(pc.DATA_OUT_DIR)
    compartment_check = validate_compartments(compartments, population)
    sections["Data preprocessing"] = [
        f"Source table shape: {processor.source_shape}",
        f"Days after cleaning: {len(processor.raw_data)}",
        format_check(dataset_check),
        format_check(compartment_check),
    ] + [f"warning: {w}" for w in processor.warnings]
    return compartments


def run_estimation(params: Dict, compartments: Dict, sections: Dict[str, List[str]]):
    """Fit SIR and SEIR models, write estimates and prediction accuracy."""
    est_params = params["estimation"]
    estimator = ParameterEstimator(method=est_params["method"],
                                   tolerance=est_params["tolerance"],
                                   max_iterations=est_params["max_iterations"])
    population = params["data"]["population"]
    sir_fit = estimator.fit_sir(compartments["infectious"], compartments["recovered"],
                                population)
    seir_fit = estimator.fit_seir(compartments["exposed"], compartments["infectious"],
                                  compartments["recovered"], population)
    write_estimation_report(os.path.join(pc.RESULTS_DIR, "parameter_estimation.txt"),
                            [sir_fit, seir_fit])

    observed_sir = {"I": compartments["infectious"], "R": compartments["recovered"]}
    observed_seir = {"E": compartments["exposed"], "I": compartments["infectious"],
                     "R": compartments["recovered"]}
    evaluations = [
        evaluate_model("SIR", observed_sir, sir_fit.predictions),
        evaluate_model("SEIR", observed_seir, seir_fit.predictions),
    ]
    notes = [
        "Observed data: E from daily new cases x latent period, I = active confirmed, "
        "R = deaths + recovered.",
        "Evaluation uses in-sample fits, so the metrics describe goodness of fit.",
    ]
    write_model_comparison(os.path.join(pc.RESULTS_DIR, "model_comparison.txt"),
                           evaluations, notes)

    days = np.arange(len(compartments["infectious"]))
    plot_data_fit(days, observed_seir, seir_fit.predictions,
                  os.path.join(pc.IMAGES_DIR, "real_data_fit.png"))

    sections["Parameter estimation"] = []
    for fit in (sir_fit, seir_fit):
        values = ", ".join(f"{r.parameter_name} = {r.fitted_value:.6g} "
                           f"(±{r.estimation_error:.3g})" for r in fit.results)
        sections["Parameter estimation"].append(f"{fit.model_name}: {values}; "
                                                f"RMSE = {fit.rmse:.2f}, "
                                                f"converged = {fit.success}")
    sections["Prediction accuracy"] = [
        f"{ev.model_name}: MSE = {ev.mean_squared_error:.4g}, "
        f"MAE = {ev.mean_absolute_error:.4g}" for ev in evaluations
    ]
    sections["Model fit assessment"] = [
        "SIR and SEIR are fitted to the same processed Hubei series.",
        "A lower MSE indicates a better fit; see results/model_comparison.txt.",
    ]
    return sir_fit, seir_fit


def run_sensitivity(params: Dict, sections: Dict[str, List[str]]):
    """Parameter sensitivity analysis for SIR and SEIR."""
    frame = run_sensitivity_analysis(params["sir"], params["seir"],
                                     params["sensitivity"]["perturbation"])
    write_sensitivity_outputs(frame,
                              os.path.join(pc.RESULTS_DIR, "sensitivity_analysis.csv"),
                              os.path.join(pc.RESULTS_DIR,
                                           "sensitivity_analysis_summary.txt"))
    plus_rows = frame[frame["case"] == "plus"]
    sections["Sensitivity analysis"] = [
        f"{row['model']} {row['parameter']}: final-size index = "
        f"{row['sensitivity_final']:.4f}" for _, row in plus_rows.iterrows()
    ]


def run_latent_comparison(params: Dict, sections: Dict[str, List[str]]):
    """Compare SEIR outcomes with and without latent-period infectiousness."""
    rows = compare_latent_infectiousness(params["seir"])
    write_latent_comparison(os.path.join(pc.RESULTS_DIR, "latent_period_comparison.txt"),
                            rows)
    sections["Latent period comparison"] = [
        f"{row['scenario']} (beta={row['beta']}, latent infectious="
        f"{row['latent_infectious']}): peak I = {row['peak_infectious']:.2f}, "
        f"attack rate = {row['attack_rate']:.4f}" for row in rows
    ]


def run_isolation(params: Dict, sections: Dict[str, List[str]]):
    """Seven-state isolation model with and without isolation."""
    base = params["isolation"]
    scenarios = OrderedDict([
        ("no isolation (q=0)", dict(base, q=0.0)),
        ("PRD isolation (q=1e-6)", dict(base, q=base["q"])),
        ("enhanced isolation (q=1e-4)", dict(base, q=1e-4)),
    ])
    arrays = OrderedDict()
    lines = []
    for label, config in scenarios.items():
        model = IsolationSEIRModel(config)
        model.solve_ode()
        arrays[label] = {name: getattr(model, name) for name in
                         ("S", "E", "I", "Sq", "Eq", "H", "R")}
        arrays[label]["time"] = model.time
        peak = float(np.max(model.I))
        final_infected = float(model.N - model.S[-1] - model.Sq[-1])
        lines.append(f"{label}: peak I = {peak:.2f}, cumulative infected = "
                     f"{final_infected:.2f}")
        check = validate_result_consistency(arrays[label], model.N)
        lines.append(f"  conservation: {format_check(check)}")
    plot_isolation_comparison(arrays, base["N"],
                              os.path.join(pc.IMAGES_DIR, "isolation_comparison.png"))
    sections["Isolation mechanism"] = lines


def run_spatial(params: Dict, sections: Dict[str, List[str]]):
    """Spatial Brownian simulation for each isolation strategy."""
    curves = OrderedDict()
    lines = []
    combined_model = None
    for label, (v1, v2) in SPATIAL_STRATEGIES.items():
        config = dict(params["spatial"])
        config["v1"] = v1
        config["v2"] = v2
        np.random.seed(RANDOM_SEED)
        model = SpatialBrownianModel(config)
        result = model.run_simulation()
        curves[label] = result
        population = config["num_individuals"]
        attack = (population - result["S"][-1]) / population
        peak = float(np.max(result["I"]))
        lines.append(f"{label}: peak infectious = {peak:.1f}, attack rate = {attack:.4f}, "
                     f"max isolated = {int(np.max(result['isolated']))}")
        check = validate_result_consistency(result, population)
        lines.append(f"  conservation: {format_check(check)}")
        if label == "combined isolation":
            combined_model = model
    plot_spatial_timeseries(curves, os.path.join(pc.IMAGES_DIR,
                                                 "spatial_brownian_timeseries.png"))
    if combined_model is not None:
        frames = plot_spatial_frames(combined_model.snapshots,
                                     params["spatial"]["grid_size"],
                                     pc.FRAMES_DIR, FRAME_STEP)
        lines.append(f"Animation frames written: {len(frames)} (every {FRAME_STEP} days)")
    sections["Spatial Brownian model"] = lines


def main() -> int:
    """Run the complete pipeline. Returns the process exit code."""
    setup_logging()
    pc.ensure_directories()
    np.random.seed(RANDOM_SEED)
    params = pc.load_parameters()
    pc.save_parameters(params)

    sections: Dict[str, List[str]] = OrderedDict()
    failures: List[str] = []
    sections["Parameter validation"] = [format_check(c) for c in validate_parameters(params)]

    _, error = run_stage("classic models", run_classic_models, params, sections)
    if error:
        failures.append(error)

    compartments, error = run_stage("real data preprocessing", run_real_data, params, sections)
    if error:
        failures.append(error)
    if compartments is not None:
        _, error = run_stage("parameter estimation", run_estimation, params,
                             compartments, sections)
        if error:
            failures.append(error)
    else:
        sections["Parameter estimation"] = ["skipped: real data unavailable"]

    _, error = run_stage("sensitivity analysis", run_sensitivity, params, sections)
    if error:
        failures.append(error)

    _, error = run_stage("latent period comparison", run_latent_comparison, params, sections)
    if error:
        failures.append(error)

    _, error = run_stage("isolation model", run_isolation, params, sections)
    if error:
        failures.append(error)

    _, error = run_stage("spatial model", run_spatial, params, sections)
    if error:
        failures.append(error)

    if failures:
        sections["Failures"] = failures
    report_path = os.path.join(pc.REPORTS_DIR, "analysis_summary.txt")
    write_analysis_summary(report_path, sections)
    logger.info("Analysis summary written to %s", report_path)

    if failures:
        logger.error("Completed with %d failed stage(s)", len(failures))
        return 1
    logger.info("All stages completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
