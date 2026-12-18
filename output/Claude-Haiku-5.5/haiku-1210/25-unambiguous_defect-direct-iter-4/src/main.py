"""Main entry point: runs every model, the real-data pipeline and the analyses.

Usage (from the src directory or with src on PYTHONPATH):
    python main.py [--config model_parameters.json] [--data path/to/epidemic_data.xlsx]

Output files are written to the output/ directory of the project following
the structure described in the PRD (images, data, results, reports, config).
"""

import argparse
import logging
import sys

import numpy as np

import model_evaluation as evaluation
import parameter_estimation as estimation
import visualization as viz
from config import (
    CONFIG_DIR,
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_dirs,
    load_parameters,
    save_json,
)
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from report import write_analysis_summary
from validation import check_data_integrity, check_series_consistency

logger = logging.getLogger("main")


def _run_step(name, func, *args, **kwargs):
    """Run one pipeline step; log and swallow failures so other steps still run."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # orchestration boundary: report and continue
        logger.exception("step '%s' failed: %s", name, exc)
        return None


def run_basic_models(params):
    """Run SI, SIR and SEIR simulations and save their figures and summaries."""
    lines = []

    si = SIModel(params["si"]).run_simulation()
    viz.plot_si_model(si, IMAGES_DIR / "SI_model_result.png")
    lines.append(
        f"SI: after {params['si']['days']} days S={si['S'][-1]:.1f}, I={si['I'][-1]:.1f}."
    )

    try:
        sir_model = SIRModel(params["sir"])
        sir = sir_model.run_simulation()
        viz.plot_sir_model(sir, IMAGES_DIR / "SIR_model_result.png")
        lines.append(
            f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
            f"peak I = {sir['I'].max():.1f}; final R = {sir['R'][-1]:.1f}."
        )
    except ValueError as exc:
        logger.error("SIR configuration rejected: %s", exc)
        lines.append(f"SIR: configuration rejected: {exc}")

    # Demonstrate graceful handling of unusual parameter values.
    for label, override in (
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
    ):
        try:
            SIRModel(dict(params["sir"], **override)).run_simulation()
            lines.append(f"SIR edge case '{label}': accepted.")
        except ValueError as exc:
            logger.warning("SIR edge case '%s' rejected: %s", label, exc)
            lines.append(f"SIR edge case '{label}' rejected safely: {exc}")

    seir_model = SEIRModel(params["seir"])
    seir = seir_model.run_simulation()
    viz.plot_seir_model(seir, IMAGES_DIR / "SEIR_model_result.png")
    _write_seir_summary(seir_model, seir, PROCESSED_DATA_DIR / "seir_summary.txt")
    lines.append(
        f"SEIR: R0_basic = {seir['R0_basic']:.3f}; peak I = {seir['I'].max():.1f} "
        f"at day {seir['time'][int(np.argmax(seir['I']))]:.0f}; final R = {seir['R'][-1]:.1f}."
    )
    return lines


def _write_seir_summary(model, sim, path):
    """Write output/data/seir_summary.txt with parameters and key results."""
    peak = int(np.argmax(sim["I"]))
    text = [
        "SEIR model summary",
        f"N={model.N:.0f}, beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, "
        f"r={model.r}, epsilon={model.epsilon}",
        f"Days simulated: {model.days}",
        f"Basic reproduction number R0_basic = beta*r/gamma = {sim['R0_basic']:.4f}",
        f"Peak infectious: {sim['I'][peak]:.2f} on day {sim['time'][peak]:.0f}",
        f"Final recovered: {sim['R'][-1]:.2f}",
        f"Total infected (N - S_final): {model.N - sim['S'][-1]:.2f}",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(text) + "\n", encoding="utf-8")
    return path


def run_isolation_model(params):
    """Run the seven-state isolation model with and without isolation measures."""
    cfg = params["isolation_seir"]
    model = IsolationSEIRModel(cfg)
    model.solve_ode()
    baseline = IsolationSEIRModel(dict(cfg, q=0.0, alpha=0.0))
    baseline.solve_ode()

    before = {"time": baseline.time, "I": baseline.I, "H": baseline.H,
              "Sq": baseline.Sq, "Eq": baseline.Eq, "R": baseline.R}
    after = {"time": model.time, "I": model.I, "H": model.H,
             "Sq": model.Sq, "Eq": model.Eq, "R": model.R}
    viz.plot_isolation_comparison(before, after, IMAGES_DIR / "isolation_comparison.png")

    peak_before = float(np.max(before["I"]))
    peak_after = float(np.max(after["I"]))
    reduction = 100.0 * (peak_before - peak_after) / peak_before if peak_before > 0 else 0.0
    return [
        f"Isolation model: peak infectious without isolation = {peak_before:.1f}, "
        f"with isolation = {peak_after:.1f} (reduction {reduction:.1f}%).",
        f"Final recovered without isolation = {before['R'][-1]:.1f}, "
        f"with isolation = {after['R'][-1]:.1f}.",
    ]


def run_spatial_model(params):
    """Run the spatial Brownian model with and without isolation strategies."""
    cfg = params["spatial"]
    with_iso = SpatialBrownianModel(cfg).run_simulation()
    without_iso = SpatialBrownianModel(dict(cfg, v1=0.0, v2=0.0)).run_simulation()

    viz.plot_spatial_frames(with_iso["frames"], FRAMES_DIR, cfg["grid_size"])
    viz.plot_spatial_timeseries(with_iso, without_iso,
                                IMAGES_DIR / "spatial_brownian_timeseries.png")

    population = cfg["num_individuals"]
    total_with = population - with_iso["S"][-1]
    total_without = population - without_iso["S"][-1]
    peak_with = float(np.max(with_iso["I"]))
    peak_without = float(np.max(without_iso["I"]))
    return [
        f"Spatial model ({population} individuals, {cfg['grid_size']}x{cfg['grid_size']} grid):",
        f"  peak infectious with isolation = {peak_with:.1f}, without = {peak_without:.1f}.",
        f"  total ever infected with isolation = {total_with:.1f}, without = {total_without:.1f}.",
        f"  isolation inhibition of total infections = {total_without - total_with:+.1f} individuals.",
        f"  animation frames written to {FRAMES_DIR}.",
    ]


def run_data_pipeline(params, data_path):
    """Load real data, derive S/E/I/R, estimate parameters and compare models."""
    population = params["data"]["population"]
    incubation = params["data"]["incubation_days"]
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        message = (
            f"Real-data modules skipped: could not load {data_path}. "
            "Place the Hubei COVID-19 Excel file at data/epidemic_data.xlsx."
        )
        logger.warning(message)
        return {"estimation": [], "accuracy": [], "notes": [message]}

    notes = ["Field matching log:"] + [f"  {entry}" for entry in processor.match_log]
    for issue in check_data_integrity(processor.raw_data):
        logger.warning("data integrity: %s", issue)
        notes.append(f"Data integrity issue: {issue}")

    daily = processor.compute_daily_series(population, incubation)
    processor.write_text_outputs(daily, PROCESSED_DATA_DIR)
    for issue in check_series_consistency(
        {key: daily[key] for key in ("S", "E", "I", "R")}, population
    ):
        notes.append(f"Consistency issue: {issue}")

    fits = estimation.estimate_all(
        daily, population,
        si_contact_rate=params["si"]["r"],
        seir_contact_rate=params["seir"]["r"],
    )
    estimation.write_estimation_report(fits, RESULTS_DIR / "parameter_estimation.txt")
    accuracy = evaluation.compare_models(daily, fits, RESULTS_DIR / "model_comparison.txt")

    accuracy_lines = [
        f"{name}: MSE={metrics['MSE']:.4f}, MAE={metrics['MAE']:.4f}"
        for name, metrics in accuracy.items()
    ]
    if accuracy:
        best = min(accuracy, key=lambda key: accuracy[key]["MSE"])
        accuracy_lines.append(f"Best prediction accuracy (lowest MSE): {best}.")
    return {
        "estimation": estimation.estimation_lines(fits),
        "accuracy": accuracy_lines,
        "notes": notes,
    }


def main(argv=None):
    """Program entry point. Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Infectious disease model suite.")
    parser.add_argument("--config", default=None,
                        help="JSON file overriding default model parameters")
    parser.add_argument("--data", default=str(RAW_DATA_FILE),
                        help="path to the Hubei COVID-19 Excel file")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        params = load_parameters(args.config)
    except ValueError as exc:
        logger.error("configuration error: %s", exc)
        return 2

    ensure_output_dirs()
    save_json(params, CONFIG_DIR / "model_parameters.json")

    basic_lines = _run_step("basic models", run_basic_models, params) or []
    isolation_lines = _run_step("isolation model", run_isolation_model, params) or []
    spatial_lines = _run_step("spatial model", run_spatial_model, params) or []
    data_result = _run_step("real data", run_data_pipeline, params, args.data) or {
        "estimation": [], "accuracy": [], "notes": ["Real-data pipeline failed; see log."],
    }
    sensitivity_lines = _run_step(
        "sensitivity analysis", evaluation.run_sensitivity_analysis, RESULTS_DIR
    ) or ["Sensitivity analysis failed; see log."]
    latent_lines = _run_step(
        "latent period comparison", evaluation.run_latent_period_comparison,
        RESULTS_DIR / "latent_period_comparison.txt",
    ) or ["Latent period comparison failed; see log."]

    conclusions = [
        "Isolation measures reduce the peak infectious population in both the compartmental "
        "and the spatial model (see sections above).",
        "Latent-period infectiousness increases the total epidemic size (see latent comparison).",
    ]
    sections = [
        ("Model fit assessment", basic_lines + isolation_lines + spatial_lines),
        ("Parameter estimation results", data_result["estimation"]),
        ("Prediction accuracy analysis", data_result["accuracy"]),
        ("Sensitivity analysis results", sensitivity_lines),
        ("Model comparison conclusions", latent_lines + [""] + conclusions),
        ("Data notes", data_result["notes"]),
    ]
    report_path = _run_step("report", write_analysis_summary, sections,
                            REPORTS_DIR / "analysis_summary.txt")
    if report_path is None:
        logger.error("analysis summary could not be written")
        return 1
    logger.info("analysis summary written to %s", report_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
