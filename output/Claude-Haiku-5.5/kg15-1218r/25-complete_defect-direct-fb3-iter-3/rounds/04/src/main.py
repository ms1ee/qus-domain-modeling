"""Main entry point of the epidemic modelling project.

Usage:
    python src/main.py [--input FILE] [--output DIR] [--config FILE] [--log-level LEVEL]

Each stage runs inside its own error handler so that one failing stage does not
stop the others. The exit status is 0 only if every stage succeeded.
"""

import argparse
import logging
import sys
import traceback
from pathlib import Path

import numpy as np

from config import (
    DEFAULT_CONFIG_FILE,
    DEFAULT_INPUT_FILE,
    DEFAULT_OUTPUT_ROOT,
    create_output_layout,
    load_parameters,
    save_parameters,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    compare_model_predictions,
    run_sensitivity_analysis,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import (
    ISOLATION_STRATEGIES,
    compare_isolation_strategies,
    summarize_result,
)
from parameter_estimation import estimate_parameters, write_estimation_report
from report import write_analysis_summary
from validation import check_parameter_values, check_compartments, check_result_consistency
from visualization import (
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

LOGGER = logging.getLogger("epidemic")
FULL_ISOLATION = "full_isolation"


def run_step(name, func, *args, **kwargs):
    """Run one stage, log failures and return (succeeded, result)."""
    try:
        value = func(*args, **kwargs)
        LOGGER.info("stage finished: %s", name)
        return True, value
    except Exception as exc:  # keep the remaining stages running
        LOGGER.error("stage failed: %s: %s", name, exc)
        LOGGER.debug("%s", traceback.format_exc())
        return False, None


def _isolation_arrays(model):
    """Dictionary of the arrays produced by IsolationSEIRModel.solve_ode()."""
    return {key: getattr(model, key) for key in
            ("time", "S", "E", "I", "Sq", "Eq", "H", "R")}


def run_classic_models(params, layout):
    """Simulate SI, SIR and SEIR models and save their figures and the SEIR summary."""
    si_result = SIModel(params["si"]).run_simulation()
    plot_si_result(si_result, layout["images"] / "SI_model_result.png")

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, layout["images"] / "SIR_model_result.png")

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, layout["images"] / "SEIR_model_result.png")

    for name, result, population in (
        ("SI", si_result, params["si"]["N"]),
        ("SIR", sir_result, sir_model.N),
        ("SEIR", seir_result, seir_model.N),
    ):
        for issue in check_result_consistency(result, population):
            LOGGER.warning("%s result consistency: %s", name, issue)

    peak = int(np.argmax(seir_result["I"]))
    summary_lines = [
        f"N = {seir_model.N:.0f}, beta = {seir_model.beta}, sigma = {seir_model.sigma}, "
        f"gamma = {seir_model.gamma}",
        f"basic reproduction number R0 = beta/gamma = {seir_result['R0_basic']:.4f}",
        f"peak infectious = {seir_result['I'][peak]:.4f} on day {peak}",
        f"final susceptible = {seir_result['S'][-1]:.4f}, final recovered = "
        f"{seir_result['R'][-1]:.4f}",
    ]
    with open(layout["data"] / "seir_summary.txt", "w", encoding="utf-8") as handle:
        handle.write("\n".join(summary_lines) + "\n")

    fit_lines = [
        f"SI: final infectious = {si_result['I'][-1]:.2f} of N = {params['si']['N']}",
        f"SIR: R0 = {sir_model.basic_reproduction_number:.4f}, final recovered = "
        f"{sir_result['R'][-1]:.2f}",
        f"SEIR: R0 = {seir_result['R0_basic']:.4f}, peak infectious = "
        f"{seir_result['I'][peak]:.4f}",
    ]
    return {"fit_lines": fit_lines, "seir_lines": summary_lines}


def run_data_modeling(params, layout, input_path):
    """Load the Hubei data, write s/i/r/e files, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(str(input_path)):
        raise RuntimeError(f"could not load raw data from {input_path}")
    population = float(params["data"]["population"])
    compartments = processor.compute_daily_compartments(
        population, latent_days=int(params["data"]["latent_days"])
    )
    processor.save_daily_series(layout["data"])

    observed = {key: compartments[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
    for issue in check_compartments(observed, population):
        LOGGER.warning("data consistency: %s", issue)

    estimates = estimate_parameters(observed, population)
    estimate_lines = write_estimation_report(
        estimates, layout["results"] / "parameter_estimation.txt"
    )
    rows = compare_model_predictions(estimates)
    comparison_lines = write_model_comparison(rows, layout["results"] / "model_comparison.txt")
    return {
        "estimate_lines": estimate_lines,
        "comparison_lines": comparison_lines,
        "rows": rows,
        "estimates": estimates,
    }


def run_isolation(params, layout):
    """Solve the isolation model with and without isolation measures and plot the comparison."""
    iso_cfg = dict(params["isolation"])
    model = IsolationSEIRModel(iso_cfg)
    model.solve_ode()
    baseline_cfg = dict(iso_cfg, q=0.0, alpha=0.0, lambda_val=0.0, deltaH=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    isolated_res = _isolation_arrays(model)
    baseline_res = _isolation_arrays(baseline)
    plot_isolation_comparison(baseline_res, isolated_res,
                              layout["images"] / "isolation_comparison.png")

    peak_base = float(np.max(baseline_res["E"] + baseline_res["I"]))
    peak_iso = float(np.max(isolated_res["E"] + isolated_res["I"]))
    reduction = (peak_base - peak_iso) / peak_base * 100.0 if peak_base > 0 else 0.0
    lines = [
        f"peak exposed+infectious without isolation = {peak_base:.2f}",
        f"peak exposed+infectious with isolation = {peak_iso:.2f}",
        f"peak reduction due to isolation measures = {reduction:.2f}%",
        f"final recovered without isolation = {baseline_res['R'][-1]:.2f}, "
        f"with isolation = {isolated_res['R'][-1]:.2f}",
    ]
    return {"lines": lines}


def run_spatial(params, layout):
    """Run the spatial model for each isolation strategy and save frames and time series."""
    spatial_cfg = dict(params["spatial"])
    results = compare_isolation_strategies(spatial_cfg, ISOLATION_STRATEGIES)
    total = int(spatial_cfg["num_individuals"])
    frames = plot_spatial_frames(
        results[FULL_ISOLATION]["snapshots"],
        str(layout["frames"]),
        float(spatial_cfg["grid_size"]),
        int(spatial_cfg.get("frame_interval", 5)),
    )
    plot_spatial_timeseries(results, layout["images"] / "spatial_brownian_timeseries.png")

    summaries = {name: summarize_result(res, total) for name, res in results.items()}
    for name, res in results.items():
        for issue in check_result_consistency(res, total):
            LOGGER.warning("spatial %s consistency: %s", name, issue)

    base = summaries["no_isolation"]
    lines = [f"frames written: {len(frames)}"]
    for name, summary in summaries.items():
        reduction = 0.0
        if base["attack_rate"] > 0:
            reduction = (base["attack_rate"] - summary["attack_rate"]) / base["attack_rate"]
        lines.append(
            f"{name}: peak infectious = {summary['peak_infected']:.0f} on day "
            f"{summary['peak_day']}, attack rate = {summary['attack_rate']:.4f}, "
            f"attack rate reduction vs no isolation = {reduction * 100:.2f}%"
        )
    return {"lines": lines, "summaries": summaries}


def run_evaluation(params, layout):
    """Sensitivity analysis and latent-period comparison."""
    sens_cfg = params["sensitivity"]
    base = dict(params["seir"])
    base["beta"] = float(sens_cfg["base_beta"])
    table = run_sensitivity_analysis(base, parameters=tuple(sens_cfg["parameters"]))
    sensitivity_lines = write_sensitivity_outputs(
        table,
        layout["results"] / "sensitivity_analysis.csv",
        layout["results"] / "sensitivity_analysis_summary.txt",
    )

    latent_cfg = params["latent"]
    scenarios = {
        f"beta={float(b):g}": dict(params["seir"], beta=float(b))
        for b in latent_cfg["beta_values"]
    }
    latent_table = compare_latent_infectiousness(scenarios, float(latent_cfg["latent_factor"]))
    latent_lines = write_latent_comparison(
        latent_table, layout["results"] / "latent_period_comparison.txt"
    )
    return {"sensitivity_lines": sensitivity_lines, "latent_lines": latent_lines}


def write_report(layout, classic, data_ctx, isolation, spatial, evaluation):
    """Assemble and write output/reports/analysis_summary.txt from available stage results."""
    sections = []
    if classic:
        sections.append(("Model fit assessment", classic["fit_lines"]))
    if data_ctx:
        sections.append(("Parameter estimation results", data_ctx["estimate_lines"]))
        sections.append(("Prediction accuracy analysis", data_ctx["comparison_lines"]))
    if evaluation:
        sections.append(("Sensitivity analysis results", evaluation["sensitivity_lines"]))
    if isolation:
        sections.append(("Isolation measures", isolation["lines"]))
    if spatial:
        sections.append(("Spatial Brownian motion model", spatial["lines"]))
    if evaluation:
        sections.append(("Latent-period model comparison", evaluation["latent_lines"]))
    write_analysis_summary(layout["reports"] / "analysis_summary.txt", sections)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Infectious disease model pipeline")
    parser.add_argument("--input", default=str(DEFAULT_INPUT_FILE),
                        help="Excel file with Hubei COVID-19 data")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT_ROOT),
                        help="output root directory")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_FILE),
                        help="JSON parameter file (created with defaults if missing)")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the whole pipeline. Returns the process exit status."""
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(message)s")

    try:
        params = load_parameters(args.config)
    except (OSError, ValueError) as exc:
        LOGGER.error("cannot read configuration %s: %s; using defaults", args.config, exc)
        params = load_parameters(None)
    for issue in check_parameter_values(params["spatial"]):
        LOGGER.warning("spatial parameter: %s", issue)
    try:
        save_parameters(params, args.config)
    except OSError as exc:
        LOGGER.warning("could not write configuration file: %s", exc)

    layout = create_output_layout(args.output)
    all_ok = True

    ok, classic = run_step("classic models", run_classic_models, params, layout)
    all_ok &= ok
    ok, data_ctx = run_step("data modeling", run_data_modeling, params, layout,
                            Path(args.input))
    all_ok &= ok
    ok, isolation = run_step("isolation model", run_isolation, params, layout)
    all_ok &= ok
    ok, spatial = run_step("spatial model", run_spatial, params, layout)
    all_ok &= ok
    ok, evaluation = run_step("evaluation", run_evaluation, params, layout)
    all_ok &= ok
    ok, _ = run_step("report", write_report, layout, classic, data_ctx, isolation,
                     spatial, evaluation)
    all_ok &= ok

    LOGGER.info("pipeline finished %s", "successfully" if all_ok else "with errors")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
