"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py                 # run everything with the PRD parameters
    python src/main.py --config cfg.json   # override parameters with a JSON file
"""

import argparse
import copy
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

import config  # noqa: E402
import visualization as viz  # noqa: E402
from config import (apply_overrides, ensure_directories, load_json,  # noqa: E402
                    save_json, write_lines)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_isolation_strategies,  # noqa: E402
                              compare_latent_infectiousness, evaluate_models,
                              population_deviation, run_sensitivity,
                              write_analysis_summary)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (ParameterEstimator,  # noqa: E402
                                  write_parameter_estimation)

logger = logging.getLogger("main")


def setup_logging():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def write_seir_summary(model, result, path):
    """Write key SEIR results to data/seir_summary.txt."""
    peak_index = int(np.argmax(result["I"]))
    lines = [
        "SEIR simulation summary",
        "N = %s" % model.N,
        "beta = %s, sigma = %s, gamma = %s, r = %s" % (model.beta, model.sigma,
                                                      model.gamma, model.r),
        "days = %s, dt = %s" % (model.days, model.dt),
        "Basic reproduction number R0 = beta*r/gamma = %.4f" % result["R0_basic"],
        "Peak infectious count = %.2f on day %d" % (result["I"][peak_index], peak_index),
        "Final size (ever infected) = %.2f" % (model.N - result["S"][-1]),
        "Final recovered = %.2f" % result["R"][-1],
        "Max relative population deviation = %.3e" % population_deviation(result, model.N),
    ]
    write_lines(path, lines)
    return path


def stage_basic_models(params, context):
    """SI, SIR and SEIR simulations with their figures."""
    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    viz.plot_si_result(si_result, os.path.join(config.IMAGES_DIR, "SI_model_result.png"))

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    r0 = sir_model.basic_reproduction_number()
    logger.info("SIR basic reproduction number R0 = %.4f", r0)
    viz.plot_sir_result(sir_result, os.path.join(config.IMAGES_DIR, "SIR_model_result.png"),
                        r0=r0)

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    viz.plot_seir_result(seir_result, os.path.join(config.IMAGES_DIR, "SEIR_model_result.png"))
    write_seir_summary(seir_model, seir_result,
                       os.path.join(config.DATA_OUTPUT_DIR, "seir_summary.txt"))

    return {"consistency": {
        "SIR": population_deviation(sir_result, sir_model.N),
        "SEIR": population_deviation(seir_result, seir_model.N),
        "SI": population_deviation(si_result, si_model.N),
    }}


def stage_data(params, context):
    """Load the Hubei data, preprocess, save standard files, and fit SI/SIR/SEIR."""
    data_cfg = params["data"]
    population = float(data_cfg["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(config.EPIDEMIC_DATA_PATH):
        raise RuntimeError("could not load data file %s" % config.EPIDEMIC_DATA_PATH)
    processor.save_raw_csv(os.path.join(config.DATA_OUTPUT_DIR, "raw_data.csv"))
    processed = processor.preprocess(population=population,
                                     incubation_days=int(data_cfg["incubation_days"]))
    processor.save_standard_files(processed, config.DATA_OUTPUT_DIR)

    estimator = ParameterEstimator(processed, population)
    fits = estimator.fit_all()
    write_parameter_estimation(fits, os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"),
                               len(processed))
    return {
        "processed": processed,
        "fits": fits,
        "population": population,
        "integrity": processor.integrity_report,
        "match_accuracy": processor.match_accuracy,
        "column_mapping": processor.column_mapping,
    }


def stage_evaluation(params, context):
    """Model comparison, sensitivity analysis and latent-period comparison."""
    if "processed" not in context:
        raise RuntimeError("data stage did not complete; evaluation skipped")
    comparison = evaluate_models(
        context["processed"], context["population"], context["fits"],
        os.path.join(config.RESULTS_DIR, "model_comparison.txt"),
        holdout_fraction=float(params["data"]["holdout_fraction"]))
    sensitivity = run_sensitivity(
        params["seir"],
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    latent = compare_latent_infectiousness(
        params["seir"], os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt"))
    return {"comparison": comparison, "sensitivity": sensitivity, "latent": latent}


def stage_isolation(params, context):
    """Seven-state isolation SEIR model with and without isolation measures."""
    cfg = params["isolation"]
    model = IsolationSEIRModel(cfg)
    model.solve_ode()

    baseline_cfg = dict(cfg)
    baseline_cfg["q"] = 0.0
    baseline_cfg["alpha"] = 0.0
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    N = float(model.N)
    ever_isolated = N - model.S - model.Sq
    ever_baseline = N - baseline.S - baseline.Sq
    viz.plot_isolation_comparison(
        model.time, baseline.I, model.I, ever_baseline, ever_isolated,
        os.path.join(config.IMAGES_DIR, "isolation_comparison.png"))

    total_baseline = float(ever_baseline[-1])
    total_isolated = float(ever_isolated[-1])
    reduction = 100.0 * (1.0 - total_isolated / total_baseline) if total_baseline > 0 else 0.0
    return {
        "isolation": {
            "baseline_peak_I": float(np.max(baseline.I)),
            "isolated_peak_I": float(np.max(model.I)),
            "baseline_cumulative_infected": total_baseline,
            "isolated_cumulative_infected": total_isolated,
            "reduction_percent": reduction,
            "consistency_deviation": population_deviation(
                {"S": model.S, "E": model.E, "I": model.I, "Sq": model.Sq,
                 "Eq": model.Eq, "H": model.H, "R": model.R}, N),
        },
        "consistency": {"isolation": population_deviation(
            {"S": model.S, "E": model.E, "I": model.I, "Sq": model.Sq,
             "Eq": model.Eq, "H": model.H, "R": model.R}, N)},
    }


def stage_spatial(params, context):
    """Spatial Brownian SEIR simulation, frames, time series and isolation strategies."""
    spatial_cfg = dict(params["spatial"])
    np.random.seed(config.RANDOM_SEED)
    model = SpatialBrownianModel(spatial_cfg)
    interval = int(params.get("spatial_frame_interval", 10))
    result = model.run_simulation(snapshot_interval=interval)

    viz.plot_spatial_timeseries(result, os.path.join(config.IMAGES_DIR,
                                                     "spatial_brownian_timeseries.png"))
    for day in sorted(result["snapshots"]):
        viz.plot_spatial_frame(result["snapshots"][day], day, model.grid_size,
                               os.path.join(config.SPATIAL_FRAMES_DIR, "frame_%d.png" % day))

    totals = result["S"] + result["E"] + result["I"] + result["R"]
    spatial_dev = float(np.max(np.abs(totals - model.num_individuals)) / model.num_individuals)
    peak_index = int(np.argmax(result["I"]))
    spatial_summary = {
        "peak_infected": float(result["I"][peak_index]),
        "peak_day": peak_index,
        "total_infected": float(model.num_individuals - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }

    strategies = compare_isolation_strategies(
        spatial_cfg, params.get("spatial_strategy_seeds", [1, 2, 3]),
        os.path.join(config.RESULTS_DIR, "isolation_strategy_comparison.txt"))
    return {
        "spatial": spatial_summary,
        "spatial_strategies": strategies,
        "consistency": {"spatial": spatial_dev},
    }


def stage_report(params, context):
    """Write the analysis summary report."""
    write_analysis_summary(os.path.join(config.REPORTS_DIR, "analysis_summary.txt"), context)
    return {}


STAGES = [
    ("basic models", stage_basic_models),
    ("data pipeline", stage_data),
    ("evaluation", stage_evaluation),
    ("isolation model", stage_isolation),
    ("spatial model", stage_spatial),
    ("analysis report", stage_report),
]


def merge_results(context, result):
    """Merge a stage result into the shared context (dict values are merged key by key)."""
    for key, value in result.items():
        if isinstance(value, dict) and isinstance(context.get(key), dict):
            context[key].update(value)
        else:
            context[key] = value


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Epidemic model study (SI/SIR/SEIR, "
                                                 "isolation, spatial Brownian motion).")
    parser.add_argument("--config", help="optional JSON file overriding PRD parameters")
    return parser.parse_args(argv)


def main(argv=None):
    """Run all stages. Returns 0 when every stage succeeded, 1 otherwise."""
    setup_logging()
    args = parse_args(argv)
    params = copy.deepcopy(config.PARAMETERS)
    if args.config:
        try:
            params = apply_overrides(params, load_json(args.config))
            logger.info("parameters overridden from %s", args.config)
        except (OSError, ValueError) as exc:
            logger.error("could not read configuration %s: %s", args.config, exc)
            return 1

    ensure_directories()
    save_json(params, os.path.join(config.CONFIG_DIR, "model_parameters.json"))
    np.random.seed(config.RANDOM_SEED)

    context = {}
    failures = []
    for name, stage in STAGES:
        logger.info("=== stage: %s ===", name)
        try:
            merge_results(context, stage(params, context) or {})
        except Exception as exc:  # noqa: BLE001 - keep going so other outputs are produced
            logger.exception("stage '%s' failed: %s", name, exc)
            failures.append(name)

    if failures:
        logger.error("completed with failures in: %s", ", ".join(failures))
        return 1
    logger.info("all stages completed; outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
