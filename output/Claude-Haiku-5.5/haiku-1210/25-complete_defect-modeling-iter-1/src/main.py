"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py [--log-level INFO]
"""

import argparse
import logging
import sys

import numpy as np

import model_evaluation as ev
import parameter_estimation as pe
import visualization as viz
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from settings import (
    FRAMES_DIR,
    IMAGES_DIR,
    ISOLATION_SEIR_CONFIG,
    PROCESSED_DIR,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_CONFIG,
    SPATIAL_FRAME_INTERVAL,
    ensure_output_dirs,
    save_default_configs,
)

logger = logging.getLogger("epidemic_project")

FAILURES = []

ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "default_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
    "strong_isolation": {"v1": 0.5, "v2": 0.5},
}
DEFAULT_STRATEGY = "default_isolation"


def _run_step(name, func, *args, **kwargs):
    """Run one pipeline step; log and record failures so later steps still run."""
    try:
        logger.info("Starting: %s", name)
        result = func(*args, **kwargs)
        logger.info("Finished: %s", name)
        return result
    except Exception as exc:  # noqa: BLE001 - keep the pipeline going
        logger.error("Step '%s' failed: %s", name, exc, exc_info=True)
        FAILURES.append(f"{name}: {exc}")
        return None


def run_classic_models():
    """Run SI, SIR and SEIR with PRD parameters and save their figures."""
    si_result = SIModel().run_simulation()
    viz.plot_si(si_result, IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    viz.plot_sir(sir_result, IMAGES_DIR / "SIR_model_result.png", sir_model.basic_reproduction_number)

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    viz.plot_seir(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    ev.write_seir_summary(PROCESSED_DIR / "seir_summary.txt", seir_result)

    return {
        "SI": si_result,
        "SIR": sir_result,
        "SEIR": seir_result,
        "sir_r0": sir_model.basic_reproduction_number,
        "seir_r0": seir_result["R0_basic"],
    }


def run_data_pipeline():
    """Load the Excel data, write S/E/I/R files and fit SI, SIR and SEIR models."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        raise RuntimeError(f"cannot load raw data: {processor.last_error}")
    issues = processor.validate_data()
    processor.compute_daily_states()
    processor.export_state_files(PROCESSED_DIR)
    observed = processor.observed_arrays()
    population = processor.population
    issues.append(f"maximum balance deviation of S+E+I+R from N: {processor.balance_error:.2f}")

    estimates = {
        "SI": pe.estimate_si(observed, population),
        "SIR": pe.estimate_sir(observed, population),
        "SEIR": pe.estimate_seir(observed, population),
    }
    pe.write_parameter_estimates(
        RESULTS_DIR / "parameter_estimation.txt",
        list(estimates.values()),
        population,
        issues,
    )
    viz.plot_fit_to_data(
        observed,
        {name: res.predictions for name, res in estimates.items()},
        IMAGES_DIR / "model_fit_vs_observed.png",
    )
    return {
        "issues": issues,
        "observed": observed,
        "estimates": estimates,
        "population": population,
        "row_count": len(processor.raw_data),
    }


def run_isolation_comparison():
    """Compare the isolation SEIR model with and without isolation measures."""
    before_config = dict(ISOLATION_SEIR_CONFIG, q=0.0, lambda_val=0.0, alpha=0.0)
    before_model = IsolationSEIRModel(before_config)
    before_model.solve_ode()
    after_model = IsolationSEIRModel(ISOLATION_SEIR_CONFIG)
    after_model.solve_ode()
    before = before_model.results()
    after = after_model.results()
    viz.plot_isolation_comparison(before, after, IMAGES_DIR / "isolation_comparison.png")
    return {"before": before, "after": after, "population": after_model.N}


def run_spatial_study():
    """Run the spatial Brownian model under several isolation strategies."""
    outcomes = {}
    for name, strategy in ISOLATION_STRATEGIES.items():
        config = dict(SPATIAL_CONFIG, **strategy)
        model = SpatialBrownianModel(config)
        interval = SPATIAL_FRAME_INTERVAL if name == DEFAULT_STRATEGY else None
        outcomes[name] = model.run_simulation(frame_interval=interval)
        outcomes[name]["population"] = model.num_individuals
    default = outcomes[DEFAULT_STRATEGY]
    viz.plot_spatial_timeseries(default, IMAGES_DIR / "spatial_brownian_timeseries.png")
    viz.save_spatial_frames(default["frames"], SPATIAL_CONFIG["grid_size"], FRAMES_DIR)
    return outcomes


def _fitted_configs(data):
    """Build SIR and SEIR configurations from fitted parameters and initial conditions."""
    if data is None:
        return None, None
    sir = data["estimates"]["SIR"]
    seir = data["estimates"]["SEIR"]
    sir_config = {"N": data["population"], **sir.parameters, **sir.initial, "days": sir.days, "dt": 1.0}
    seir_config = {"N": data["population"], **seir.parameters, **seir.initial, "days": seir.days, "dt": 1.0}
    return sir_config, seir_config


def _classic_lines(classic):
    if classic is None:
        return ["Classic model step failed; see log."]
    si_final = classic["SI"]["I"][-1]
    sir_peak = float(np.max(classic["SIR"]["I"]))
    return [
        f"SI model: final infectious count after 200 days = {si_final:.2f}",
        f"SIR model: R0 = beta/gamma = {classic['sir_r0']:.3f}, peak infectious = {sir_peak:.2f}",
        f"SEIR model: R0 = beta/gamma = {classic['seir_r0']:.3f}",
    ]


def _fit_lines(data):
    if data is None:
        return ["Data pipeline failed; see log."]
    lines = [f"Valid data rows: {data['row_count']}"]
    for name, res in data["estimates"].items():
        params = ", ".join(f"{k}={v:.5g}" for k, v in res.parameters.items())
        lines.append(f"{name}: {params}")
        lines.extend(f"  RMSE({var}) = {val:.2f}" for var, val in res.rmse.items())
    lines.append("Data issues:")
    lines.extend(f"- {issue}" for issue in data["issues"])
    return lines


def _comparison_lines(comparison):
    if comparison is None:
        return ["Model comparison failed; see log."]
    lines = []
    for model, variables in comparison.items():
        for variable, metric in variables.items():
            lines.append(f"{model} {variable}: MSE = {metric['MSE']:.2f}, MAE = {metric['MAE']:.2f}")
    best = ev.best_model_for(comparison, "I")
    if best:
        lines.append(f"Best infectious-count predictor: {best}")
    return lines


def _isolation_lines(iso):
    if iso is None:
        return ["Isolation comparison failed; see log."]
    before_peak = float(np.max(iso["before"]["I"]))
    after_peak = float(np.max(iso["after"]["I"]))
    before_total = iso["population"] - iso["before"]["S"][-1] - iso["before"]["Sq"][-1]
    after_total = iso["population"] - iso["after"]["S"][-1] - iso["after"]["Sq"][-1]
    reduction = 100.0 * (before_peak - after_peak) / before_peak if before_peak > 0 else 0.0
    return [
        f"Peak infectious without isolation: {before_peak:.2f}",
        f"Peak infectious with isolation: {after_peak:.2f}",
        f"Peak reduction: {reduction:.2f}%",
        f"Cumulative infected without isolation: {before_total:.2f}",
        f"Cumulative infected with isolation: {after_total:.2f}",
    ]


def _spatial_lines(spatial):
    if spatial is None:
        return ["Spatial study failed; see log."]
    lines = []
    for name, result in spatial.items():
        peak = float(np.max(result["I"]))
        total = result["population"] - result["S"][-1]
        lines.append(
            f"{name}: peak infectious = {peak:.1f}, final recovered = {result['R'][-1]:.1f}, "
            f"total infected = {total:.1f}"
        )
    return lines


def _latent_lines(latent):
    if latent is None:
        return ["Latent-period comparison failed; see log."]
    return [
        f"factor {row['latent_factor']:.1f}: peak infectious = {row['peak_infected']:.1f}, "
        f"total infected = {row['total_infected']:.1f}"
        for row in latent
    ]


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Epidemic model pipeline")
    parser.add_argument("--log-level", default="INFO", help="logging level (default INFO)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the full pipeline. Returns 0 when every step succeeded, 1 otherwise."""
    args = _parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    FAILURES.clear()
    try:
        ensure_output_dirs()
    except OSError as exc:
        logger.error("cannot create output directories: %s", exc)
        return 1

    _run_step("save default configuration", save_default_configs)
    classic = _run_step("classic models", run_classic_models)
    data = _run_step("data pipeline", run_data_pipeline)

    sir_config, seir_config = _fitted_configs(data)
    sensitivity = _run_step(
        "sensitivity analysis",
        ev.run_sensitivity_analysis,
        sir_config,
        seir_config,
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    comparison = None
    if data is not None:
        observed_series = {"I": data["observed"]["I"], "R": data["observed"]["R"]}
        predictions = {name: res.predictions for name, res in data["estimates"].items()}
        comparison = _run_step(
            "model comparison",
            ev.compare_models,
            observed_series,
            predictions,
            RESULTS_DIR / "model_comparison.txt",
        )
    latent = _run_step(
        "latent period comparison",
        ev.compare_latent_infectiousness,
        seir_config,
        (0.0, 0.5, 1.0),
        RESULTS_DIR / "latent_period_comparison.txt",
    )
    isolation = _run_step("isolation comparison", run_isolation_comparison)
    spatial = _run_step("spatial Brownian study", run_spatial_study)

    sensitivity_lines = sensitivity[1] if sensitivity is not None else ["Sensitivity analysis failed; see log."]
    sections = [
        ("Classic model results", _classic_lines(classic)),
        ("Data validation and parameter estimation", _fit_lines(data)),
        ("Prediction accuracy", _comparison_lines(comparison)),
        ("Sensitivity analysis", sensitivity_lines),
        ("Latent-period infectiousness", _latent_lines(latent)),
        ("Isolation measures", _isolation_lines(isolation)),
        ("Spatial Brownian transmission", _spatial_lines(spatial)),
        ("Overall conclusion", _conclusion_lines(data, comparison, isolation)),
    ]
    _run_step("analysis summary", ev.write_analysis_summary, REPORTS_DIR / "analysis_summary.txt", sections)

    if FAILURES:
        logger.warning("Completed with %d failed step(s):", len(FAILURES))
        for failure in FAILURES:
            logger.warning("  %s", failure)
        return 1
    logger.info("All steps completed. Outputs are in the output/ directory.")
    return 0


def _conclusion_lines(data, comparison, isolation):
    lines = []
    if data is not None:
        seir = data["estimates"]["SEIR"]
        lines.append(f"SEIR fitted basic reproduction number R0 = {seir.basic_reproduction_number:.3f}")
    if comparison is not None:
        best = ev.best_model_for(comparison, "I")
        if best:
            lines.append(f"The model with the lowest infectious-count error is {best}.")
    if isolation is not None:
        before_peak = float(np.max(isolation["before"]["I"]))
        after_peak = float(np.max(isolation["after"]["I"]))
        if after_peak < before_peak:
            lines.append("Isolation measures reduce the peak infectious count in the isolation model.")
        else:
            lines.append("Isolation measures did not reduce the peak infectious count in this setting.")
    if not lines:
        lines.append("Insufficient results to draw conclusions.")
    return lines


if __name__ == "__main__":
    sys.exit(main())
