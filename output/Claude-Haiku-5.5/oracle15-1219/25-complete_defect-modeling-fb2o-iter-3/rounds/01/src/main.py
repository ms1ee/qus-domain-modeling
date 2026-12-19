"""Command-line entry point that runs every module of the project.

Usage::

    python src/main.py [--config CONFIG.json] [--data PATH.xlsx]
                       [--seed 42] [--skip-spatial] [--skip-data] [--verbose]

Each stage is executed inside a guard so that a failing stage is logged and
the remaining stages still run.
"""

import argparse
import logging
import time
from pathlib import Path

import numpy as np

from config import (
    CONFIG_JSON_PATH,
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DIR,
    RAW_DATA_PATH,
    RAW_COLUMNS,
    REPORTS_DIR,
    RESULTS_DIR,
    EXPECTED_DATA_ROWS,
    ensure_output_dirs,
    load_parameters,
    save_json_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    evaluate_models,
    latent_period_comparison,
    seir_base_config,
    sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import (
    DEFAULT_ISOLATION_STRATEGIES,
    SpatialBrownianModel,
)
from parameter_estimation import ParameterEstimator, write_estimation_report
from reporting import write_analysis_summary, write_seir_summary
from validation import (
    check_non_negative,
    check_raw_frame,
    check_result_consistency,
)
from visualization import (
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

LOGGER = logging.getLogger("main")
ISOLATION_STATES = ("time", "S", "E", "I", "R", "Sq", "Eq", "H")


def setup_logging(verbose):
    """Configure console logging."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def run_stage(name, func, *args):
    """Execute one pipeline stage; log and swallow exceptions.

    Returns the stage result or None when the stage failed.
    """
    start = time.perf_counter()
    try:
        value = func(*args)
    except Exception as exc:  # pylint: disable=broad-except
        LOGGER.exception("stage %r failed: %s", name, exc)
        return None
    LOGGER.info("stage %r finished in %.2f s", name, time.perf_counter() - start)
    return value


def run_classic_models(params):
    """Run SI, SIR and SEIR models and produce their figures."""
    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DIR / "seir_summary.txt", seir_result)

    issues = (
        check_result_consistency(si_result, si_model.N, ("S", "I"))
        + check_result_consistency(sir_result, sir_model.N, ("S", "I", "R"))
        + check_result_consistency(seir_result, seir_model.N, ("S", "E", "I", "R"))
        + check_non_negative(seir_result, ("S", "E", "I", "R"))
    )
    lines = [
        f"SI: final infectious {si_result['I'][-1]:.2f} of {si_model.N:.0f}",
        f"SIR: R0 = {sir_model.basic_reproduction_number:.4f}, "
        f"peak infectious {np.max(sir_result['I']):.2f}",
        f"SEIR: R0 = {seir_result['R0_basic']:.4f}, "
        f"peak infectious {np.max(seir_result['I']):.2f}",
        "Consistency issues: " + ("none" if not issues else "; ".join(issues)),
    ]
    return {"lines": lines, "seir_result": seir_result}


def run_isolation(params):
    """Compare the seven-state isolation model with a no-isolation baseline."""
    cfg = dict(params["isolation_seir"])
    model = IsolationSEIRModel(cfg)
    model.solve_ode()
    baseline_cfg = dict(cfg, q=0.0, deltaI=0.0, lambda_val=0.0, deltaH=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    def as_dict(m):
        return {key: np.asarray(getattr(m, key) if key != "time" else m.time)
                for key in ISOLATION_STATES}

    isolated_data = as_dict(model)
    baseline_data = as_dict(baseline)
    plot_isolation_comparison(baseline_data, isolated_data,
                              IMAGES_DIR / "isolation_comparison.png")
    peak_base = float(np.max(baseline.I))
    peak_iso = float(np.max(model.I))
    lines = [
        f"Peak infectious without isolation: {peak_base:.4f}",
        f"Peak infectious with isolation: {peak_iso:.4f}",
        f"Peak reduction: {100.0 * (1.0 - peak_iso / peak_base) if peak_base > 0 else 0.0:.2f}%",
        f"Final recovered without / with isolation: "
        f"{baseline.R[-1]:.2f} / {model.R[-1]:.2f}",
        f"Hospitalised at day {int(model.time[-1])}: {model.H[-1]:.4f}",
    ]
    return {"lines": lines}


def run_spatial(params, seed, frame_interval):
    """Compare isolation strategies in the spatial Brownian model."""
    spatial_cfg = params["spatial"]
    lines = []
    full_result = None
    grid = float(spatial_cfg["grid_size"])
    for strategy in DEFAULT_ISOLATION_STRATEGIES:
        cfg = dict(
            spatial_cfg,
            v1=strategy.exposed_isolation_rate,
            v2=strategy.infectious_isolation_rate,
            isolation_duration=strategy.isolation_duration_days,
        )
        np.random.seed(seed)
        model = SpatialBrownianModel(cfg)
        is_full = strategy.name == "full_isolation"
        result = model.run_simulation(record_snapshots=is_full)
        total = model.num_individuals - result["S"][-1]
        lines.append(
            f"{strategy.name}: peak infectious {np.max(result['I']):.1f}, "
            f"final recovered {result['R'][-1]:.1f}, "
            f"total ever infected {total:.1f}, "
            f"peak isolated {np.max(result['isolated']):.1f}"
        )
        if is_full:
            full_result = result
    if full_result is None:
        raise RuntimeError("full isolation strategy was not simulated")
    plot_spatial_timeseries(full_result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(full_result["snapshots"], FRAMES_DIR, grid, frame_interval)
    lines.append(f"Animation frames written: {len(frames)} in {FRAMES_DIR.name}/")
    return {"lines": lines}


def run_data_stage(params, data_path):
    """Load real data, derive compartments, fit models and compare them."""
    data_cfg = params["data"]
    population = float(data_cfg["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        raise FileNotFoundError(f"could not load raw data from {data_path}")
    for issue in check_raw_frame(processor.raw_data, RAW_COLUMNS, EXPECTED_DATA_ROWS):
        LOGGER.warning("data check: %s", issue)
    processor.compute_compartments(population, data_cfg["incubation_days"])
    processor.save_processed_files(PROCESSED_DIR)
    observed = processor.observed_series()

    estimator = ParameterEstimator(
        method=data_cfg["fit_method"],
        max_iterations=data_cfg["fit_max_iterations"],
        tolerance=data_cfg["fit_tolerance"],
    )
    estimates = {
        "SI": estimator.estimate_si(observed["C"], population),
        "SIR": estimator.estimate_sir(observed["I"], observed["R"], population),
        "SEIR": estimator.estimate_seir(observed["E"], observed["I"],
                                        observed["R"], population),
    }
    notes = [
        "Cumulative confirmed cases C = E + I + R (derived from the raw data).",
        "R = cumulative deaths + cumulative recovered; E is a proxy (cases within "
        "the incubation window).",
        f"Population assumed: {population:.0f}.",
    ]
    write_estimation_report(RESULTS_DIR / "parameter_estimation.txt", estimates, notes)
    fitted = {name: outcome["params"] for name, outcome in estimates.items()}
    metric_lines = evaluate_models(observed, fitted, population,
                                   RESULTS_DIR / "model_comparison.txt")
    seir_params = fitted["SEIR"]
    seir_base = {
        "N": population,
        "beta": seir_params["beta"],
        "sigma": seir_params["sigma"],
        "gamma": seir_params["gamma"],
        "E0": float(observed["E"][0]),
        "I0": max(float(observed["I"][0]), 1.0),
        "R0": float(observed["R"][0]),
        "days": observed["C"].size - 1,
        "dt": 1.0,
    }
    seir_base["S0"] = population - seir_base["E0"] - seir_base["I0"] - seir_base["R0"]
    lines = [f"Observations: {observed['C'].size} days"]
    for name, outcome in estimates.items():
        params_text = ", ".join(f"{res.parameter_name}={res.fitted_value:.4g}"
                                f"+/-{res.error:.2g}" for res in outcome["results"])
        lines.append(f"{name}: {params_text}")
    lines.extend(metric_lines)
    return {"lines": lines, "seir_base": seir_base}


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion epidemic modelling pipeline.")
    parser.add_argument("--config", type=Path, default=None,
                        help="optional JSON file with parameter overrides")
    parser.add_argument("--data", type=Path, default=RAW_DATA_PATH,
                        help="Excel file with Hubei COVID-19 data")
    parser.add_argument("--seed", type=int, default=42, help="random seed")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian model")
    parser.add_argument("--skip-data", action="store_true",
                        help="skip the real-data estimation stage")
    parser.add_argument("--verbose", action="store_true", help="debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the full pipeline and return a process exit code."""
    args = parse_args(argv)
    setup_logging(args.verbose)
    ensure_output_dirs()
    try:
        params = load_parameters(args.config)
    except ValueError as exc:
        LOGGER.error("invalid configuration: %s", exc)
        return 1
    if args.config is None:
        save_json_config(CONFIG_JSON_PATH, params)
    np.random.seed(args.seed)

    sections = []
    classic = run_stage("classic models", run_classic_models, params)
    sections.append(("Classic epidemic models (SI, SIR, SEIR)",
                     classic["lines"] if classic else ["stage failed; see log"]))

    isolation = run_stage("isolation model", run_isolation, params)
    sections.append(("Isolation mechanism SEIR model",
                     isolation["lines"] if isolation else ["stage failed; see log"]))

    if not args.skip_spatial:
        frame_interval = int(params["output"]["frame_interval"])
        spatial = run_stage("spatial model", run_spatial, params, args.seed, frame_interval)
        sections.append(("Brownian motion spatial model (isolation strategies)",
                         spatial["lines"] if spatial else ["stage failed; see log"]))

    seir_base = seir_base_config(params["seir"])
    if not args.skip_data:
        data = run_stage("real data", run_data_stage, params, args.data)
        if data is not None:
            sections.append(("Real data: parameter estimation and model comparison",
                             data["lines"]))
            seir_base = data["seir_base"]
        else:
            sections.append(("Real data", ["stage failed or data unavailable; see log"]))

    evaluation = params["evaluation"]
    sens = run_stage("sensitivity analysis", sensitivity_analysis, seir_base,
                     evaluation["perturbation_percent"],
                     RESULTS_DIR / "sensitivity_analysis.csv",
                     RESULTS_DIR / "sensitivity_analysis_summary.txt")
    sections.append(("Sensitivity analysis", sens if sens else ["stage failed; see log"]))

    latent = run_stage("latent period comparison", latent_period_comparison, seir_base,
                       RESULTS_DIR / "latent_period_comparison.txt")
    sections.append(("Latent period infectiousness", latent if latent else ["stage failed; see log"]))

    run_stage("analysis summary", write_analysis_summary,
              REPORTS_DIR / "analysis_summary.txt", sections)
    LOGGER.info("pipeline complete; outputs in %s", REPORTS_DIR.parent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
