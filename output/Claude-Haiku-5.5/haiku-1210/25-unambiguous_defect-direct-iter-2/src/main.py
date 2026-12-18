"""Program entry point.

Runs the classic SI/SIR/SEIR models, the isolation SEIR model, the spatial
Brownian model, the real-data pipeline (preprocessing, parameter estimation,
prediction comparison), the sensitivity and latent-period analyses, and
writes every output file described in the PRD.

Usage:  python src/main.py [--config PATH] [--log-level LEVEL]
                           [--skip STEP [STEP ...]]
"""

import argparse
import logging
import os
import sys

import numpy as np

from config import (CONFIG_DIR, HUBEI_POPULATION, IMAGES_DIR, OUTPUT_DIR,
                    PARAMETER_CONFIG_PATH, PROCESSED_DATA_DIR, RAW_DATA_PATH,
                    REPORTS_DIR, RESULTS_DIR, SPATIAL_FRAMES_DIR,
                    load_parameter_config)
from data_processing import DataProcessor
from io_utils import ensure_directories, save_json, write_text
from model_evaluation import (compare_latent_infectiousness, compare_models,
                              run_sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_all, format_estimates
from reporting import write_analysis_summary
from validation import population_is_conserved
from visualization import (plot_isolation_comparison, plot_seir_result,
                           plot_si_result, plot_sir_result,
                           plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("main")


def _peak(values):
    """Return (peak value, peak day) of a series."""
    values = np.asarray(values, dtype=float)
    index = int(np.argmax(values))
    return float(values[index]), index


def run_si(params, ctx):
    """SI model simulation and plot (SI_model_result.png)."""
    model = SIModel(params["SI"])
    result = model.run_simulation()
    plot_si_result(result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    peak, day = _peak(result["I"])
    ctx["si"] = {"peak_I": peak, "peak_day": day,
                 "final_I": float(result["I"][-1])}
    logger.info("SI model: peak infectious %.1f on day %d", peak, day)


def run_sir_edge_cases(params, ctx):
    """Exercise unusual SIR parameters; invalid ones are rejected cleanly."""
    cases = {
        "zero recovery rate (gamma = 0)": {"gamma": 0.0},
        "negative transmission rate (beta = -0.05)": {"beta": -0.05},
    }
    notes = []
    for label, override in cases.items():
        cfg = dict(params["SIR"])
        cfg.update(override)
        try:
            model = SIRModel(cfg)
            model.run_simulation()
            note = (f"{label}: accepted, R0 = "
                    f"{model.basic_reproduction_number()}")
        except ValueError as exc:
            note = f"{label}: rejected ({exc})"
        logger.info(note)
        notes.append(note)
    ctx["sir_edge_cases"] = notes


def run_sir(params, ctx):
    """SIR simulation, phase diagram and time series (SIR_model_result.png)."""
    model = SIRModel(params["SIR"])
    result = model.run_simulation()
    plot_sir_result(result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    peak, day = _peak(result["I"])
    ctx["sir"] = {"R0": model.basic_reproduction_number(),
                  "peak_I": peak, "peak_day": day,
                  "final_size": float(model.N - result["S"][-1]),
                  "conserved": population_is_conserved(
                      {k: result[k] for k in ("S", "I", "R")}, model.N)}
    logger.info("SIR model: R0 = %s, peak infectious %.1f on day %d",
                ctx["sir"]["R0"], peak, day)
    run_sir_edge_cases(params, ctx)


def run_seir(params, ctx):
    """SEIR simulation (SEIR_model_result.png) and seir_summary.txt."""
    model = SEIRModel(params["SEIR"])
    result = model.run_simulation()
    plot_seir_result(result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    peak, day = _peak(result["I"])
    conserved = population_is_conserved(
        {k: result[k] for k in ("S", "E", "I", "R")}, model.N)
    ctx["seir"] = {"R0": result["R0_basic"], "peak_I": peak,
                   "peak_day": day,
                   "final_size": float(model.N - result["S"][-1]),
                   "conserved": conserved}
    lines = [
        "SEIR model summary",
        f"Population N = {model.N:.0f}",
        f"Days simulated = {model.days}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious = {peak:.2f} on day {day}",
        f"Final cumulative infected = {ctx['seir']['final_size']:.2f}",
        f"Population conserved = {conserved}",
    ]
    write_text(os.path.join(PROCESSED_DATA_DIR, "seir_summary.txt"), lines)


def run_isolation(params, ctx):
    """Isolation SEIR with and without isolation (isolation_comparison.png)."""
    iso_cfg = dict(params["ISOLATION"])
    model = IsolationSEIRModel(iso_cfg)
    with_iso = model.run_simulation()
    base_cfg = dict(iso_cfg)
    base_cfg["q"] = 0.0
    without_iso = IsolationSEIRModel(base_cfg).run_simulation()
    plot_isolation_comparison(without_iso, with_iso,
                              os.path.join(IMAGES_DIR,
                                           "isolation_comparison.png"))
    peak_with, _ = _peak(with_iso["I"])
    peak_without, _ = _peak(without_iso["I"])
    reduction = (100.0 * (peak_without - peak_with) / peak_without
                 if peak_without > 0 else float("nan"))
    total_states = sum(with_iso[k] for k in IsolationSEIRModel.STATE_NAMES)
    ctx["isolation"] = {
        "peak_with": peak_with,
        "peak_without": peak_without,
        "reduction_pct": reduction,
        "final_removed_with": float(with_iso["R"][-1]),
        "final_removed_without": float(without_iso["R"][-1]),
        "conserved": bool(np.allclose(total_states, iso_cfg["N"],
                                      rtol=1e-6)),
    }
    logger.info("Isolation: peak infectious %.1f (vs %.1f without), "
                "reduction %.2f%%", peak_with, peak_without, reduction)


def _spatial_summary(result):
    """Summary metrics of one spatial simulation."""
    population = result["population"]
    peak, day = _peak(result["I"])
    return {"peak_I": peak, "peak_day": day,
            "total_infected": float(population - result["S"][-1]),
            "max_isolated": float(np.max(result["isolated"])),
            "final_removed": float(result["R"][-1])}


def run_spatial(params, ctx):
    """Spatial Brownian simulations with and without isolation."""
    cfg = dict(params["SPATIAL"])
    with_iso = SpatialBrownianModel(cfg).run_simulation()
    no_iso_cfg = dict(cfg)
    no_iso_cfg["v1"] = 0.0
    no_iso_cfg["v2"] = 0.0
    without_iso = SpatialBrownianModel(no_iso_cfg).run_simulation()
    plot_spatial_timeseries(with_iso, without_iso,
                            os.path.join(IMAGES_DIR,
                                         "spatial_brownian_timeseries.png"))
    frames = save_spatial_frames(with_iso["snapshots"], SPATIAL_FRAMES_DIR,
                                 cfg["grid_size"])
    summary_with = _spatial_summary(with_iso)
    summary_without = _spatial_summary(without_iso)
    ctx["spatial"] = {"with": summary_with, "without": summary_without,
                      "frames": len(frames)}
    logger.info("Spatial model: %d frames written", len(frames))


def run_data_pipeline(params, ctx):
    """Real-data preprocessing, parameter estimation and model comparison."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("Real-data modelling skipped: cannot load %s",
                     RAW_DATA_PATH)
        ctx["data"] = None
        ctx["data_messages"] = list(processor.integrity_messages)
        return
    processed = processor.preprocess(population=HUBEI_POPULATION)
    processor.save_processed(PROCESSED_DATA_DIR)
    arrays = processor.processed_arrays()

    estimates = estimate_all(arrays, HUBEI_POPULATION)
    write_text(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
               format_estimates(estimates, HUBEI_POPULATION))
    comparison = compare_models(arrays, HUBEI_POPULATION,
                                os.path.join(RESULTS_DIR,
                                             "model_comparison.txt"))
    ctx["data"] = {
        "estimates": estimates,
        "comparison": comparison,
        "first_date": str(processed["date"].iloc[0])[:10],
        "last_date": str(processed["date"].iloc[-1])[:10],
        "days": len(processed),
        "peak_active": float(np.max(arrays["I"])),
    }
    ctx["data_messages"] = (list(processor.integrity_messages)
                            + list(processor.match_log))


def run_sensitivity(params, ctx):
    """Parameter sensitivity analysis (sensitivity_analysis.csv)."""
    ctx["sensitivity"] = run_sensitivity_analysis(
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))


def run_latent(params, ctx):
    """Latent-period infectiousness comparison."""
    ctx["latent"] = compare_latent_infectiousness(
        os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))


def write_report(params, ctx):
    """Write output/reports/analysis_summary.txt."""
    sections = []
    seir = ctx.get("seir")
    sir = ctx.get("sir")
    data = ctx.get("data")

    fit_lines = []
    if sir:
        fit_lines.append(f"SIR (beta=0.05, gamma=0.1): R0 = {sir['R0']:.4f}, "
                         f"peak infectious {sir['peak_I']:.1f} on day "
                         f"{sir['peak_day']}")
        fit_lines.append(f"SIR population conserved: {sir['conserved']}")
    if seir:
        fit_lines.append(f"SEIR: R0 = {seir['R0']:.4f}, peak infectious "
                         f"{seir['peak_I']:.1f} on day {seir['peak_day']}")
        fit_lines.append(f"SEIR population conserved: {seir['conserved']}")
    if data:
        for name in ("SI", "SIR", "SEIR"):
            fit = data["estimates"].get(name)
            if fit:
                fit_lines.append(f"{name} fit to real data: RMSE = "
                                 f"{fit['rmse']:.2f}, R^2 (I) = "
                                 f"{fit['r_squared']:.4f}")
    sections.append(("Model fit assessment",
                     fit_lines or ["No model results available."]))

    if data:
        estimate_lines = format_estimates(data["estimates"], HUBEI_POPULATION)
    else:
        estimate_lines = ["Real data not available; estimation skipped."]
    sections.append(("Parameter estimation results", estimate_lines))

    if data:
        prediction_lines = data["comparison"]["lines"]
    else:
        prediction_lines = ["Real data not available; comparison skipped."]
    sections.append(("Prediction accuracy analysis", prediction_lines))

    sections.append(("Sensitivity analysis results",
                     ctx.get("sensitivity")
                     or ["Sensitivity analysis not available."]))

    iso_lines = []
    isolation = ctx.get("isolation")
    if isolation:
        iso_lines.append(f"Peak infectious with isolation: "
                         f"{isolation['peak_with']:.2f}; without: "
                         f"{isolation['peak_without']:.2f}; reduction "
                         f"{isolation['reduction_pct']:.2f}%")
        iso_lines.append(f"Isolation model population conserved: "
                         f"{isolation['conserved']}")
    spatial = ctx.get("spatial")
    if spatial:
        w, wo = spatial["with"], spatial["without"]
        iso_lines.append(f"Spatial model peak infectious: {w['peak_I']:.0f} "
                         f"with isolation vs {wo['peak_I']:.0f} without")
        iso_lines.append(f"Spatial total infected: {w['total_infected']:.0f} "
                         f"with isolation vs {wo['total_infected']:.0f} "
                         "without")
        iso_lines.append(f"Animation frames written: {spatial['frames']}")
    sections.append(("Isolation and spatial transmission",
                     iso_lines or ["Isolation/spatial results not available."]))

    conclusions = []
    if data and data["comparison"]["best"]:
        conclusions.append("Best hold-out prediction (lowest MSE of I): "
                           f"{data['comparison']['best']}")
    if seir and sir:
        conclusions.append("SEIR final size exceeds SIR final size because "
                           "the exposed stage delays but does not prevent "
                           "infection.")
    if isolation and isolation["reduction_pct"] == isolation["reduction_pct"]:
        conclusions.append("Isolation measures "
                           + ("reduce" if isolation["reduction_pct"] > 0
                              else "do not reduce")
                           + " the peak number of infectious individuals.")
    if ctx.get("latent"):
        conclusions.append("Latent-period infectiousness results: see "
                           "results/latent_period_comparison.txt.")
    sections.append(("Model comparison conclusions",
                     conclusions or ["No conclusions available."]))

    messages = ctx.get("data_messages") or []
    sections.append(("Data validation",
                     messages or ["No data integrity messages."]))

    status = ctx.get("status", {})
    sections.append(("Pipeline status",
                     [f"{name}: {state}" for name, state in status.items()]
                     or ["No status recorded."]))

    write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"),
                           sections)


STEPS = (
    ("si", run_si),
    ("sir", run_sir),
    ("seir", run_seir),
    ("isolation", run_isolation),
    ("spatial", run_spatial),
    ("data", run_data_pipeline),
    ("sensitivity", run_sensitivity),
    ("latent", run_latent),
    ("report", write_report),
)


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion infectious disease models")
    parser.add_argument("--config", default=PARAMETER_CONFIG_PATH,
                        help="JSON file with parameter overrides")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--skip", nargs="*", default=[],
                        choices=[name for name, _ in STEPS],
                        help="pipeline steps to skip")
    return parser.parse_args(argv)


def configure_logging(level):
    """Configure root logging."""
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main(argv=None):
    """Run the whole program; returns the process exit code."""
    args = parse_args(argv)
    configure_logging(args.log_level)
    ensure_directories([OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                        PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR,
                        CONFIG_DIR])
    params = load_parameter_config(args.config)
    try:
        save_json(PARAMETER_CONFIG_PATH, params)
    except OSError as exc:
        logger.warning("Cannot save effective configuration: %s", exc)

    ctx = {"status": {}}
    failures = 0
    for name, step in STEPS:
        if name in args.skip:
            ctx["status"][name] = "skipped"
            continue
        try:
            step(params, ctx)
            ctx["status"][name] = "ok"
        except Exception:  # keep going so that other outputs are produced
            logger.exception("Step '%s' failed", name)
            ctx["status"][name] = "failed"
            failures += 1
    logger.info("Pipeline finished: %s", ctx["status"])
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
