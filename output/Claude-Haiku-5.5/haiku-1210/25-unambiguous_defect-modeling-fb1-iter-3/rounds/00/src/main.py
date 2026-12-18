"""Main entry point: runs all models, the data pipeline, analyses and the report.

Usage (from the project root):
    python src/main.py [--config params.json] [--data-file path.xlsx]
                       [--output-dir output] [--skip-spatial]
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    DEFAULT_OUTPUT_DIR,
    RAW_DATA_FILE,
    build_output_paths,
    load_config,
    save_config,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    rank_parameters,
    run_latent_period_comparison,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, save_parameter_estimates  # noqa: E402
from report import build_analysis_report  # noqa: E402
from utils import configure_logging, ensure_dirs, get_logger, write_lines  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = get_logger("main")


def run_classic_models(config, paths, context):
    """SI, SIR and SEIR simulations with their figures."""
    si_model = SIModel(config["si"])
    si_result = si_model.run_simulation()
    plot_si_result(si_result, si_model.days, os.path.join(paths["images"], "SI_model_result.png"))

    sir_model = SIRModel(config["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, sir_model.basic_reproduction_number,
                    os.path.join(paths["images"], "SIR_model_result.png"))

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, os.path.join(paths["images"], "SEIR_model_result.png"))
    peak_index = int(np.argmax(seir_result["I"]))
    write_lines(os.path.join(paths["data"], "seir_summary.txt"), [
        "SEIR model summary",
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Peak infectious: {seir_result['I'][peak_index]:.2f} on day {peak_index}",
        f"Final recovered: {seir_result['R'][-1]:.2f}",
        f"Final susceptible: {seir_result['S'][-1]:.2f}",
    ])
    context["classic"] = {
        "sir_R0": sir_model.basic_reproduction_number,
        "seir_R0": seir_result["R0_basic"],
        "seir_peak_I": float(seir_result["I"][peak_index]),
    }


def run_data_pipeline(config, paths, context):
    """Load the Excel data, compute S, E, I, R and write the processed text files."""
    loader = DataProcessor()
    if not loader.load_raw_data(context["data_file"]):
        logger.error("real data unavailable; data-based steps will be skipped")
        write_lines(os.path.join(paths["data"], "column_matching_log.txt"),
                    loader.match_log or ["raw data could not be loaded"])
        return
    write_lines(os.path.join(paths["data"], "column_matching_log.txt"),
                loader.match_log + [""] + loader.integrity_report())
    processed = loader.preprocess(config["data"]["population"],
                                  config["data"]["latent_window_days"])
    loader.save_processed(paths["data"])
    context["processed"] = processed
    context["data_summary"] = [
        f"Rows used: {len(processed)}; dates {processed['date'].iloc[0]} to "
        f"{processed['date'].iloc[-1]}",
        f"Population N = {config['data']['population']}",
        f"Peak active infectious (I+E) = {int((processed['I'] + processed['E']).max())}",
    ] + [f"integrity: {note}" for note in loader.integrity_report()]


def run_parameter_estimation(config, paths, context):
    """Fit the SIR and SEIR models to the processed data."""
    processed = context.get("processed")
    if processed is None:
        logger.warning("parameter estimation skipped: no processed data")
        return
    estimator = ParameterEstimator(processed, config["data"]["population"])
    fits = [estimator.fit_sir(), estimator.fit_seir()]
    save_parameter_estimates(os.path.join(paths["results"], "parameter_estimation.txt"),
                             fits, estimator)
    context["fits"] = fits
    context["estimator"] = estimator


def run_model_comparison(config, paths, context):
    """Compare fitted models and the persistence baseline on I and R."""
    estimator = context.get("estimator")
    if estimator is None:
        logger.warning("model comparison skipped: no estimator")
        return
    predictions = {"persistence baseline": estimator.persistence_baseline()}
    for fit in context.get("fits", []):
        if fit.predicted_I is not None:
            predictions[fit.model_name] = {"I": fit.predicted_I, "R": fit.predicted_R}
    context["comparison"] = compare_models(
        estimator.observed(), predictions,
        os.path.join(paths["results"], "model_comparison.txt"))


def run_isolation_comparison(config, paths, context):
    """Seven-state isolation model with and without isolation measures."""
    base = config["isolation_seir"]
    with_model = IsolationSEIRModel(base)
    with_model.solve_ode()
    after = with_model.get_states()

    no_isolation = dict(base)
    no_isolation.update({"q": 0.0, "alpha": 0.0, "lambda_val": 0.0, "deltaH": 0.0})
    without_model = IsolationSEIRModel(no_isolation)
    without_model.solve_ode()
    before = without_model.get_states()

    plot_isolation_comparison(before, after, os.path.join(paths["images"], "isolation_comparison.png"))
    population = float(base["N"])
    context["isolation"] = {
        "peak_I_before": float(np.max(before["I"])),
        "peak_day_before": float(before["time"][np.argmax(before["I"])]),
        "peak_I_after": float(np.max(after["I"])),
        "peak_day_after": float(after["time"][np.argmax(after["I"])]),
        "attack_before": (population - before["S"][-1] - before["Sq"][-1]) / population,
        "attack_after": (population - after["S"][-1] - after["Sq"][-1]) / population,
    }


def run_spatial_model(config, paths, context):
    """Agent-based Brownian-motion model with and without isolation."""
    spatial_cfg = dict(config["spatial"])
    strategy = IsolationStrategy(
        spatial_cfg["v1"], spatial_cfg["v2"], spatial_cfg["isolation_duration"])
    with_cfg = dict(spatial_cfg)
    with_cfg.update(strategy.to_config())
    with_result = SpatialBrownianModel(with_cfg).run_simulation()

    without_cfg = dict(spatial_cfg)
    without_cfg.update(IsolationStrategy.none().to_config())
    without_result = SpatialBrownianModel(without_cfg).run_simulation()

    frames = save_spatial_frames(with_result["snapshots"], spatial_cfg["grid_size"], paths["frames"])
    plot_spatial_timeseries(
        {"with isolation": with_result, "without isolation": without_result},
        os.path.join(paths["images"], "spatial_brownian_timeseries.png"))
    context["spatial"] = {
        "peak_I_with": float(np.max(with_result["I"])),
        "peak_I_without": float(np.max(without_result["I"])),
        "final_R_with": float(with_result["R"][-1]),
        "final_R_without": float(without_result["R"][-1]),
        "frames": len(frames),
    }


def run_sensitivity(config, paths, context):
    """One-at-a-time sensitivity analysis of the SEIR model."""
    analysis = config["analysis"]
    results = run_sensitivity_analysis(
        config["seir"],
        analysis["sensitivity_parameters"],
        analysis["sensitivity_perturbation"],
        os.path.join(paths["results"], "sensitivity_analysis.csv"),
        os.path.join(paths["results"], "sensitivity_analysis_summary.txt"),
    )
    context["sensitivity_ranking"] = rank_parameters(results)


def run_latent(config, paths, context):
    """Compare SEIR runs with and without infectiousness during incubation."""
    context["latent"] = run_latent_period_comparison(
        config["seir"],
        config["analysis"]["latent_infectiousness_levels"],
        os.path.join(paths["results"], "latent_period_comparison.txt"),
    )


def run_report(config, paths, context):
    """Write output/reports/analysis_summary.txt."""
    build_analysis_report(context, os.path.join(paths["reports"], "analysis_summary.txt"))


def parse_args(argv=None):
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic model pipeline")
    parser.add_argument("--config", default=None, help="JSON parameter file")
    parser.add_argument("--data-file", default=RAW_DATA_FILE, help="Excel data file")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="output directory")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the whole pipeline. Returns 0 if every step succeeded, otherwise 1."""
    args = parse_args(argv)
    paths = build_output_paths(args.output_dir)
    ensure_dirs(paths["images"], paths["frames"], paths["data"], paths["results"],
                paths["reports"], paths["config"])
    configure_logging(level=getattr(logging, args.log_level.upper(), logging.INFO))

    config = load_config(args.config)
    save_config(config, os.path.join(paths["config"], "model_parameters.json"))

    context = {"data_file": args.data_file}
    steps = [
        ("classic models", run_classic_models),
        ("data pipeline", run_data_pipeline),
        ("parameter estimation", run_parameter_estimation),
        ("model comparison", run_model_comparison),
        ("isolation comparison", run_isolation_comparison),
    ]
    if not args.skip_spatial:
        steps.append(("spatial model", run_spatial_model))
    steps += [
        ("sensitivity analysis", run_sensitivity),
        ("latent period comparison", run_latent),
        ("analysis report", run_report),
    ]

    status = {}
    for name, function in steps:
        logger.info("=== step: %s ===", name)
        try:
            function(config, paths, context)
            status[name] = "ok"
        except (ValueError, OSError, KeyError, np.linalg.LinAlgError) as exc:
            logger.error("step '%s' failed: %s", name, exc)
            status[name] = f"failed: {exc}"
        except Exception as exc:  # keep the pipeline running for other steps
            logger.exception("unexpected error in step '%s': %s", name, exc)
            status[name] = f"unexpected error: {exc}"

    logger.info("=== run summary ===")
    for name, state in status.items():
        logger.info("%-28s %s", name, state)
    return 0 if all(state == "ok" for state in status.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
