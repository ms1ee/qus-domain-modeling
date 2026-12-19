"""Program entry point.

Runs the classic SI/SIR/SEIR models, the real-data analysis, the isolation
SEIR model, the spatial Brownian-motion model, the sensitivity and latent
period studies, and writes every output file described in the PRD.

Usage (from the project root):
    python src/main.py
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Dict

import numpy as np

from config import (
    CONFIG_JSON_PATH,
    HUBEI_POPULATION,
    IMAGES_DIR,
    INPUT_EXCEL_PATH,
    ISOLATION_DEFAULTS,
    OUTPUT_DATA_DIR,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAME_INTERVAL,
    SPATIAL_FRAMES_DIR,
    save_default_configs,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    evaluate_models,
    write_latent_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import (
    SpatialBrownianModel,
    compare_isolation_strategies,
)
from parameter_estimation import ParameterEstimator, write_estimation_report
from report_generator import write_analysis_summary
from sensitivity_analysis import (
    run_sensitivity_analysis,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from utils import ensure_dir, get_logger, check_population_conservation
from visualization import (
    plot_isolation_comparison,
    plot_parameter_fit,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = get_logger()


def summarize_run(result: Dict, population: int) -> Dict:
    """Peak and final-state summary of a compartmental run."""
    infectious = np.asarray(result["I"], dtype=float)
    times = np.asarray(result["time"], dtype=float)
    idx = int(np.argmax(infectious))
    return {
        "N": int(population),
        "days": int(times[-1]),
        "peak_I": float(infectious[idx]),
        "peak_time": float(times[idx]),
        "final_S": float(result["S"][-1]),
        "final_I": float(infectious[-1]),
        "final_R": float(result["R"][-1]) if "R" in result else None,
        "R0_basic": result.get("R0_basic"),
    }


def write_seir_summary(result: Dict, model: SEIRModel, path: str) -> str:
    """Write the SEIR run summary and its consistency check to a text file."""
    summary = summarize_run(result, model.N)
    total = result["S"] + result["E"] + result["I"] + result["R"]
    consistent = check_population_conservation(total, model.N, logger=logger)
    lines = [
        "SEIR model summary",
        "=" * 48,
        f"Population N: {model.N}",
        f"Simulation days: {model.days}",
        f"Transmission rate beta: {model.transmission_rate}",
        f"Contact rate r: {model.contact_rate}",
        f"Incubation rate sigma: {model.incubation_rate}",
        f"Recovery rate gamma: {model.recovery_rate}",
        f"Basic reproduction number R0: {model.basic_reproduction_number:.4f}",
        f"Peak infectious: {summary['peak_I']:.2f} at day {summary['peak_time']:.0f}",
        f"Final susceptible: {summary['final_S']:.2f}",
        f"Final recovered: {summary['final_R']:.2f}",
        f"Consistency check (S+E+I+R = N): {'passed' if consistent else 'FAILED'}",
    ]
    ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def run_classic_models() -> Dict:
    """Run SI, SIR and SEIR models and save their figures and the SEIR summary."""
    summaries = {}

    si_model = SIModel()
    si_result = si_model.run_simulation()
    plot_si_model(si_result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    summaries["SI"] = summarize_run(si_result, si_model.N)

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    summaries["SIR"] = summarize_run(sir_result, sir_model.N)
    logger.info("SIR basic reproduction number R0 = %.3f", sir_model.basic_reproduction_number)

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    write_seir_summary(
        seir_result, seir_model, os.path.join(OUTPUT_DATA_DIR, "seir_summary.txt")
    )
    summaries["SEIR"] = summarize_run(seir_result, seir_model.N)
    return summaries


def run_real_data_analysis() -> Dict:
    """Load the Hubei data, write standardised files, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(INPUT_EXCEL_PATH):
        logger.error("real-data analysis skipped: could not load %s", INPUT_EXCEL_PATH)
        return {"available": False, "issues": ["data file could not be loaded"]}

    processor.save_raw_csv(os.path.join(OUTPUT_DATA_DIR, "raw_epidemic_data.csv"))
    processor.compute_daily_compartments(HUBEI_POPULATION)
    processor.write_compartment_files(OUTPUT_DATA_DIR)
    observed = processor.get_observed_series()

    estimator = ParameterEstimator(observed, HUBEI_POPULATION)
    results = estimator.estimate_all()
    write_estimation_report(
        results,
        os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
        HUBEI_POPULATION,
        estimator.days,
    )
    evaluations = evaluate_models(observed, results)
    best = write_model_comparison(
        evaluations, os.path.join(RESULTS_DIR, "model_comparison.txt")
    )
    plot_parameter_fit(
        observed,
        [(res.model_name, res.predicted) for res in results],
        os.path.join(IMAGES_DIR, "real_data_fit.png"),
    )
    return {
        "available": True,
        "issues": processor.integrity_issues,
        "match_accuracy": processor.match_accuracy,
        "mapping_log": processor.match_log,
        "estimates": results,
        "evaluations": evaluations,
        "best_model": best,
    }


def _isolation_arrays(model: IsolationSEIRModel) -> Dict:
    return {
        "time": model.time,
        "S": model.S,
        "E": model.E,
        "I": model.I,
        "Sq": model.Sq,
        "Eq": model.Eq,
        "H": model.H,
        "R": model.R,
    }


def _isolation_summary(arrays: Dict) -> Dict:
    infectious = np.asarray(arrays["I"]) + np.asarray(arrays["H"])
    idx = int(np.argmax(infectious))
    cumulative = (
        np.asarray(arrays["E"]) + np.asarray(arrays["Eq"]) + np.asarray(arrays["I"])
        + np.asarray(arrays["H"]) + np.asarray(arrays["R"])
    )
    return {
        "peak_infectious": float(infectious[idx]),
        "peak_time": float(arrays["time"][idx]),
        "final_recovered": float(arrays["R"][-1]),
        "cumulative_infections": float(cumulative[-1]),
    }


def run_isolation_model() -> Dict:
    """Run the seven-state isolation model with and without isolation."""
    model = IsolationSEIRModel(dict(ISOLATION_DEFAULTS))
    model.solve_ode()
    with_isolation = _isolation_arrays(model)

    baseline_model = IsolationSEIRModel({**ISOLATION_DEFAULTS, "q": 0.0})
    baseline_model.solve_ode()
    without_isolation = _isolation_arrays(baseline_model)

    plot_isolation_comparison(
        without_isolation,
        with_isolation,
        os.path.join(IMAGES_DIR, "isolation_comparison.png"),
    )
    return {
        "baseline": _isolation_summary(without_isolation),
        "isolation": _isolation_summary(with_isolation),
    }


def _spatial_summary(result: Dict) -> Dict:
    infectious = np.asarray(result["I"])
    idx = int(np.argmax(infectious))
    return {
        "peak_I": float(infectious[idx]),
        "peak_time": float(result["time"][idx]),
        "final_R": float(result["R"][-1]),
        "final_S": float(result["S"][-1]),
        "peak_isolated": float(np.max(result["isolated"])),
    }


def run_spatial_model() -> Dict:
    """Run the spatial Brownian-motion model, its frames, plots and isolation strategies."""
    model = SpatialBrownianModel()
    result = model.run_simulation(record_snapshots=True)
    plot_spatial_timeseries(
        result, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png")
    )
    save_spatial_frames(
        result["snapshots"], model.grid_size, SPATIAL_FRAMES_DIR, SPATIAL_FRAME_INTERVAL
    )
    strategy_results = compare_isolation_strategies()
    strategy_summaries = {name: _spatial_summary(r) for name, r in strategy_results.items()}

    path = os.path.join(RESULTS_DIR, "spatial_isolation_strategies.txt")
    ensure_dir(RESULTS_DIR)
    lines = ["Spatial model: isolation strategy comparison", "=" * 64]
    for name, summary in strategy_summaries.items():
        lines.append(
            f"{name:<16s} peak I = {summary['peak_I']:.2f} (day {summary['peak_time']:.0f}), "
            f"final R = {summary['final_R']:.2f}, peak isolated = {summary['peak_isolated']:.0f}"
        )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"main": _spatial_summary(result), "strategies": strategy_summaries}


def run_sensitivity() -> Dict:
    """Run the sensitivity analysis and write the CSV and summary files."""
    df, baselines = run_sensitivity_analysis()
    write_sensitivity_csv(df, os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"))
    ranking = write_sensitivity_summary(
        df, baselines, os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt")
    )
    return {"ranking": ranking}


def run_latent_study() -> Dict:
    """Compare SEIR with and without latent-period infectiousness."""
    rows = compare_latent_infectiousness()
    write_latent_comparison(rows, os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    return {"rows": rows}


def _run_stage(name: str, stage, context: Dict, failures: list) -> None:
    try:
        context[name] = stage()
        logger.info("stage '%s' completed", name)
    except Exception:  # keep going so that other outputs are still produced
        logger.exception("stage '%s' failed", name)
        failures.append(name)


def main(argv=None) -> int:
    """Run the whole program. Returns 0 on success, 1 if any stage failed."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial Brownian model")
    args = parser.parse_args(argv)

    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, OUTPUT_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        ensure_dir(directory)
    save_default_configs(CONFIG_JSON_PATH)

    context: Dict = {}
    failures: list = []
    _run_stage("classic", run_classic_models, context, failures)
    _run_stage("real_data", run_real_data_analysis, context, failures)
    _run_stage("isolation", run_isolation_model, context, failures)
    if not args.skip_spatial:
        _run_stage("spatial", run_spatial_model, context, failures)
    _run_stage("sensitivity", run_sensitivity, context, failures)
    _run_stage("latent", run_latent_study, context, failures)

    context["classic"] = context.get("classic", {})
    context["latent"] = (context.get("latent") or {}).get("rows", [])
    context["sensitivity"] = context.get("sensitivity") or {}
    try:
        write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"), context)
    except Exception:
        logger.exception("writing the analysis summary failed")
        failures.append("report")

    if failures:
        logger.error("completed with failed stages: %s", ", ".join(failures))
        return 1
    logger.info("all outputs written to %s", os.path.dirname(REPORTS_DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main())
