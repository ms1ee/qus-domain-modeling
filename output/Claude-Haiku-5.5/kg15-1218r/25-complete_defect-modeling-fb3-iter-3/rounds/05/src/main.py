"""Command-line entry point.

Runs the classic SI, SIR and SEIR models, the Hubei data pipeline and
parameter estimation, model evaluation, sensitivity and latent-period
analyses, the isolation SEIR model and the spatial Brownian model, then
writes the output tree described in the PRD under ``output/``.

Usage:
    python src/main.py [--root PROJECT_ROOT] [--skip-spatial]
"""

from __future__ import annotations

import argparse
import logging
import os
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

import reporting
from config_io import DEFAULT_MODEL_CONFIG, load_model_config
from data_processing import DataProcessor
from model_evaluation import (ModelEvaluator, SensitivityAnalyzer,
                              compare_latent_infectiousness)
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator
from validation import DataValidator
from visualization import Visualizer

LOGGER = logging.getLogger("epidemic")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_paths(root: str) -> Dict[str, str]:
    """Input and output locations relative to the project root."""
    output = os.path.join(root, "output")
    return {
        "root": root,
        "raw_data": os.path.join(root, "data", "epidemic_data.xlsx"),
        "config": os.path.join(root, "config", "model_config.json"),
        "output": output,
        "images": os.path.join(output, "images"),
        "data": os.path.join(output, "data"),
        "results": os.path.join(output, "results"),
        "reports": os.path.join(output, "reports"),
    }


def ensure_directories(paths: Dict[str, str]) -> None:
    """Create the output directory tree."""
    for key in ("images", "data", "results", "reports"):
        os.makedirs(paths[key], exist_ok=True)
    os.makedirs(os.path.join(paths["images"], "spatial_spread_frames"), exist_ok=True)


def _run_stage(name: str, func: Callable, status: Dict[str, str]):
    """Run one pipeline stage; failures are logged and do not stop later stages."""
    LOGGER.info("stage started: %s", name)
    try:
        value = func()
    except Exception:  # top-level resilience: log and continue with other stages
        LOGGER.exception("stage failed: %s", name)
        status[name] = "FAILED"
        return None
    status[name] = "OK"
    return value


def stage_classic_models(config: dict, viz: Visualizer, paths: Dict[str, str]) -> dict:
    """SI, SIR and SEIR runs with figures and the SEIR summary file."""
    si_result = SIModel(config["si"]).run_simulation()
    viz.plot_si(si_result)

    sir_model = SIRModel(config["sir"])
    sir_result = sir_model.run_simulation()
    viz.plot_sir(sir_result, sir_model.basic_reproduction_number)

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    viz.plot_seir(seir_result)
    reporting.write_seir_summary(os.path.join(paths["data"], "seir_summary.txt"),
                                 seir_model, seir_result)
    return {"SI": si_result, "SIR": sir_result, "SEIR": seir_result}


def stage_data(config: dict, paths: Dict[str, str]) -> Tuple[dict, list]:
    """Load the Excel data, validate it, derive S, E, I, R and export them."""
    processor = DataProcessor()
    if not processor.load_raw_data(paths["raw_data"]):
        raise RuntimeError(f"cannot load raw data from {paths['raw_data']}")
    validator = DataValidator()
    checks = validator.validate_raw_data(processor.raw_data)
    compartments = processor.compute_compartments(config["population"],
                                                  config["latent_lag_days"])
    checks += validator.validate_consistency(compartments, config["population"])
    processor.export_compartments(compartments, paths["data"])
    return compartments, checks


def stage_estimation(config: dict, compartments: dict, paths: Dict[str, str]):
    """Least-squares fits of SI, SIR and SEIR to the Hubei compartments."""
    est = config["estimation"]
    estimator = ParameterEstimator(method=est["method"],
                                   max_iterations=est["max_iterations"],
                                   tolerance=est["tolerance"], dt=est["dt"])
    fits = estimator.fit_all(compartments, config["population"])
    if not fits:
        raise RuntimeError("no model could be fitted")
    reporting.write_parameter_estimation(
        os.path.join(paths["results"], "parameter_estimation.txt"), fits)
    return estimator, fits


def stage_evaluation(estimator: ParameterEstimator, compartments: dict, fits: dict,
                     config: dict, paths: Dict[str, str]) -> list:
    """Prediction error comparison across models."""
    evaluator = ModelEvaluator(estimator, config["train_fraction"])
    metrics = evaluator.evaluate(compartments, config["population"], fits)
    reporting.write_model_comparison(
        os.path.join(paths["results"], "model_comparison.txt"), metrics)
    return metrics


def stage_sensitivity(config: dict, paths: Dict[str, str]) -> list:
    """Parameter sensitivity CSV and summary."""
    sens = config["sensitivity"]
    analyzer = SensitivityAnalyzer(sens["perturbations_percent"],
                                   sens["elasticity_step_percent"])
    rows = analyzer.run()
    elasticities = analyzer.elasticities()
    reporting.write_sensitivity_csv(
        os.path.join(paths["results"], "sensitivity_analysis.csv"), rows)
    reporting.write_sensitivity_summary(
        os.path.join(paths["results"], "sensitivity_analysis_summary.txt"), elasticities)
    return elasticities


def stage_latent(paths: Dict[str, str]) -> list:
    """Latent-period infectiousness comparison."""
    output_file = os.path.join(paths["results"], "latent_period_comparison.txt")
    comparisons = compare_latent_infectiousness(output_file=output_file)
    reporting.write_latent_period_comparison(output_file, comparisons)
    return comparisons


def stage_isolation(config: dict, viz: Visualizer) -> List[str]:
    """Isolation SEIR scenarios and comparison figure."""
    base = dict(ISOLATION_DEFAULTS)
    base.update(config.get("isolation", {}))
    scenarios = {
        "no isolation (q=0)": 0.0,
        "PRD isolation (q=1e-6)": 1e-6,
        "strong isolation (q=1e-5)": 1e-5,
    }
    curves: Dict[str, dict] = {}
    lines: List[str] = []
    for label, q in scenarios.items():
        cfg = dict(base)
        cfg["q"] = q
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        curves[label] = {"I": model.I, "Sq": model.Sq, "Eq": model.Eq,
                         "H": model.H, "R": model.R}
        peak_day = int(np.argmax(model.I))
        lines.append(f"{label}: peak infectious {model.I[peak_day]:.2f} on day "
                     f"{peak_day}, final recovered {model.R[-1]:.2f}")
    viz.plot_isolation_comparison(curves)
    return lines


def stage_spatial(config: dict, viz: Visualizer) -> List[str]:
    """Spatial Brownian simulations with and without isolation, plus figures."""
    base = dict(config["spatial"])
    scenarios = {
        "with isolation": {"v1": base["v1"], "v2": base["v2"],
                           "isolation_duration": base["isolation_duration"]},
        "without isolation": {"v1": 0.0, "v2": 0.0},
    }
    results: Dict[str, dict] = {}
    lines: List[str] = []
    for label, overrides in scenarios.items():
        cfg = dict(base)
        cfg.update(overrides)
        model = SpatialBrownianModel(cfg)
        interval = 10 if label == "with isolation" else 0
        result = model.run_simulation(frame_interval=interval)
        results[label] = result
        peak_day = int(np.argmax(result["I"]))
        lines.append(
            f"{label}: peak infectious {result['I'][peak_day]:.1f} on day {peak_day}, "
            f"final recovered {result['R'][-1]:.1f}, "
            f"max isolated {int(np.max(result['isolated']))}")
    viz.plot_spatial_timeseries(results)
    viz.plot_spatial_frames(results["with isolation"]["frames"], base["grid_size"])
    return lines


def main(argv: Optional[List[str]] = None) -> int:
    """Run the full program. Returns 0 if every stage succeeded, else 1."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion "
                                                 "infectious disease models.")
    parser.add_argument("--root", default=PROJECT_ROOT,
                        help="project root containing data/ (default: parent of src/)")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the agent-based spatial simulation")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    paths = build_paths(os.path.abspath(args.root))
    ensure_directories(paths)

    try:
        config = load_model_config(paths["config"])
    except ValueError as exc:
        LOGGER.error("%s; using built-in defaults", exc)
        config = dict(DEFAULT_MODEL_CONFIG)

    viz = Visualizer(paths["images"])
    status: Dict[str, str] = {}
    validator = DataValidator()
    param_checks = validator.validate_parameters(
        config["spatial"],
        non_negative=("sigma", "beta", "sigma_rate", "gamma", "v1", "v2",
                      "isolation_duration"),
        positive=("grid_size", "num_individuals"))

    _run_stage("classic models", lambda: stage_classic_models(config, viz, paths), status)
    data = _run_stage("data pipeline",
                      lambda: stage_data(config, paths), status)
    compartments, data_checks = data if data else (None, [])
    data_checks = list(data_checks) + param_checks

    estimation = None
    fits: dict = {}
    metrics: list = []
    if compartments is not None:
        estimation = _run_stage("parameter estimation",
                                lambda: stage_estimation(config, compartments, paths),
                                status)
        if estimation:
            estimator, fits = estimation
            metrics = _run_stage("model evaluation",
                                 lambda: stage_evaluation(estimator, compartments,
                                                          fits, config, paths),
                                 status) or []
    else:
        status["parameter estimation"] = "SKIPPED"
        status["model evaluation"] = "SKIPPED"

    elasticities = _run_stage("sensitivity analysis",
                              lambda: stage_sensitivity(config, paths), status) or []
    latent = _run_stage("latent period comparison",
                        lambda: stage_latent(paths), status) or []
    iso_lines = _run_stage("isolation model",
                           lambda: stage_isolation(config, viz), status) or []
    if args.skip_spatial:
        status["spatial model"] = "SKIPPED"
        spatial_lines: List[str] = []
    else:
        spatial_lines = _run_stage("spatial model",
                                   lambda: stage_spatial(config, viz), status) or []

    _run_stage("analysis report",
               lambda: reporting.write_analysis_report(
                   os.path.join(paths["reports"], "analysis_summary.txt"),
                   data_checks, fits, metrics, elasticities, latent,
                   iso_lines, spatial_lines, status),
               status)

    for stage, state in status.items():
        LOGGER.info("%s: %s", stage, state)
    failed = [s for s, state in status.items() if state == "FAILED"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
