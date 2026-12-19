"""Command-line entry point: runs every model, the data pipeline, evaluations and reports.

Usage:
    python src/main.py [--config config.json] [--skip-frames] [--log-level INFO]
"""

import argparse
import logging
import sys
from pathlib import Path

from config import (FRAMES_DIR, IMAGES_DIR, PROCESSED_DIR, RAW_DATA_PATH, REPORTS_DIR,
                    RESULTS_DIR, ensure_output_dirs, load_config, save_config,
                    write_text_lines)
from data_processing import DataProcessor
from model_evaluation import (epidemic_metrics, latent_period_comparison,
                              sensitivity_analysis, write_latent_period_comparison,
                              write_model_comparison, write_sensitivity_outputs)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import (ISOLATION_STRATEGIES, SpatialBrownianModel,
                                           summarize_spatial_history)
from parameter_estimation import ParameterEstimator, write_parameter_estimation
from reporting import build_report
from validation import check_dataset_integrity, check_result_consistency, validate_settings
from visualization import (plot_fit_vs_data, plot_isolation_comparison, plot_seir_result,
                           plot_si_result, plot_sir_result, plot_spatial_frames,
                           plot_spatial_timeseries)

logger = logging.getLogger("main")


def safe_run(label, func, *args, **kwargs):
    """Run one pipeline step; log any exception and return None so later steps still run."""
    try:
        return func(*args, **kwargs)
    except Exception:  # keep the program running; the failure is logged with traceback
        logger.exception("Step '%s' failed; continuing with the remaining steps", label)
        return None


def run_deterministic_models(settings):
    """SI, SIR and SEIR simulations with their figures and the SEIR summary file."""
    si_result = SIModel(settings["si"]).run_simulation()
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")
    logger.info("SI model finished (final infectious count %.1f)", si_result["I"][-1])

    sir = SIRModel(settings["sir"])
    sir_result = sir.run_simulation()
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")
    logger.info("SIR model finished: R0 = beta/gamma = %.3f", sir.basic_reproduction_number)

    seir = SEIRModel(settings["seir"])
    seir_result = seir.run_simulation()
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    metrics = epidemic_metrics(seir_result, seir.N)
    write_seir_summary(PROCESSED_DIR / "seir_summary.txt", settings["seir"], metrics)
    return {"SIR_R0": sir.basic_reproduction_number, "SEIR_R0": seir.R0_basic}


def write_seir_summary(path, seir_cfg, metrics):
    """Write parameters and key outputs of the SEIR run to output/data/seir_summary.txt."""
    lines = [
        "SEIR model summary",
        f"N = {seir_cfg['N']}, beta = {seir_cfg['beta']}, sigma = {seir_cfg['sigma']}, "
        f"gamma = {seir_cfg['gamma']}, contact rate r = {seir_cfg['r']}",
        f"simulation days = {seir_cfg['days']}",
        f"basic reproduction number R0 = {metrics['R0_basic']:.4f}",
        f"peak infectious count = {metrics['peak_infected']:.2f} on day {metrics['peak_day']:.1f}",
        f"final epidemic size = {metrics['final_size']:.4f}",
    ]
    return write_text_lines(path, lines)


def demonstrate_invalid_parameters():
    """Show that invalid parameter values are rejected with a clear error and no crash."""
    cases = [
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
    ]
    for label, override in cases:
        try:
            SIRModel(override).run_simulation()
            logger.warning("Invalid case '%s' was accepted unexpectedly", label)
        except ValueError as exc:
            logger.warning("Invalid SIR parameters rejected (%s): %s", label, exc)


def run_data_pipeline(settings):
    """Load, validate, preprocess and export the Hubei COVID-19 data."""
    processor = DataProcessor(population=settings["population"],
                              latent_days=settings["data"]["latent_days"])
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("Real data could not be loaded from %s; data-driven steps skipped",
                     RAW_DATA_PATH)
        return None
    for line in processor.match_log:
        logger.info(line)
    validation = check_dataset_integrity(processor.raw_data)
    processor.compute_daily_states()
    processor.save_processed(PROCESSED_DIR)
    observed = processor.get_observed_arrays()
    return {"processor": processor, "observed": observed, "validation": validation}


def run_estimation(settings, observed):
    """Fit SI, SIR and SEIR models; write estimation, comparison and fit figures."""
    est = settings["estimation"]
    estimator = ParameterEstimator(method=est["method"], max_iterations=est["max_iterations"],
                                   tolerance=est["tolerance"], dt=est["dt"])
    fits = {}
    for name in ("SI", "SIR", "SEIR"):
        try:
            fits[name] = estimator.fit(name, observed["cumulative_confirmed"],
                                       settings["population"],
                                       recovered0=observed["recovered"][0],
                                       train_fraction=est["train_fraction"])
        except Exception:
            logger.exception("Fitting of %s failed", name)
    write_parameter_estimation(RESULTS_DIR / "parameter_estimation.txt", fits, est["method"])
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", fits)
    if fits:
        plot_fit_vs_data(observed["cumulative_confirmed"], fits,
                         IMAGES_DIR / "model_fit_vs_data.png")
    return fits


def run_isolation_study(settings):
    """Isolation SEIR with and without isolation measures; writes the comparison figure."""
    base = settings["isolation_seir"]
    after_model = IsolationSEIRModel(base)
    after = after_model.solve_ode()
    before_model = IsolationSEIRModel(dict(base, q=0.0, alpha=0.0))
    before = before_model.solve_ode()
    plot_isolation_comparison(before, after, IMAGES_DIR / "isolation_comparison.png")
    return {
        "peak_before": float(before["I"].max()),
        "peak_after": float(after["I"].max()),
        "final_infected_before": float(before_model.N - before["S"][-1]),
        "final_infected_after": float(after_model.N - after["S"][-1]),
    }


def run_spatial_study(settings, skip_frames):
    """Spatial Brownian simulations for each isolation strategy."""
    base = settings["spatial"]
    histories = {}
    summaries = {}
    for name, strategy in ISOLATION_STRATEGIES.items():
        cfg = dict(base, v1=strategy["v1"], v2=strategy["v2"],
                   isolation_duration=strategy["isolation_duration"])
        history = SpatialBrownianModel(cfg).run_simulation()
        histories[name] = history
        summaries[name] = summarize_spatial_history(history)
        logger.info("Spatial strategy '%s': peak infectious = %.1f",
                    name, summaries[name]["peak_infected"])
    plot_spatial_timeseries(histories, IMAGES_DIR / "spatial_brownian_timeseries.png")
    if not skip_frames:
        frames = plot_spatial_frames(histories["combined"], FRAMES_DIR, interval=1)
        logger.info("Saved %d spatial animation frames to %s", len(frames), FRAMES_DIR)
    lines = ["Spatial Brownian model: isolation strategy comparison", ""]
    for name, summary in summaries.items():
        lines.append(f"{name}: peak infectious = {summary['peak_infected']:.2f} "
                     f"at t = {summary['peak_time']:.1f}, final total infected = "
                     f"{summary['final_total_infected']:.1f}, max isolated = "
                     f"{summary['max_isolated']:.1f}")
    write_text_lines(RESULTS_DIR / "spatial_isolation_strategies.txt", lines)
    return summaries


def run_sensitivity(settings):
    """Sensitivity analysis of the SEIR model."""
    variations = tuple(settings["sensitivity"]["variations"])
    rows, indices, base = sensitivity_analysis(settings["seir"], variations=variations)
    write_sensitivity_outputs(RESULTS_DIR / "sensitivity_analysis.csv",
                              RESULTS_DIR / "sensitivity_analysis_summary.txt",
                              rows, indices, base)
    return indices


def run_latent_study(settings):
    """Latent-period (incubation-infectiousness) comparison."""
    comparison = latent_period_comparison(settings["seir"])
    write_latent_period_comparison(RESULTS_DIR / "latent_period_comparison.txt", comparison)
    return comparison


def write_validation_report(settings):
    """Parameter validity and result-consistency checks for the default models."""
    results = validate_settings(settings)
    seir_result = SEIRModel(settings["seir"]).run_simulation()
    results.append(check_result_consistency(seir_result, settings["seir"]["N"]))
    return results


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic models")
    parser.add_argument("--config", type=Path, default=None,
                        help="optional JSON configuration file overriding the defaults")
    parser.add_argument("--skip-frames", action="store_true",
                        help="do not write the spatial animation frames")
    parser.add_argument("--log-level", default="INFO",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the whole project. Returns a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    try:
        settings = load_config(args.config)
    except (OSError, ValueError) as exc:
        logger.error("Configuration problem (%s); falling back to default parameters", exc)
        settings = load_config(None)
    save_config(settings, RESULTS_DIR / "run_config.json")

    context = {}
    context["r0_info"] = safe_run("deterministic models", run_deterministic_models, settings) or {}
    safe_run("invalid parameter demonstration", demonstrate_invalid_parameters)

    data = safe_run("data pipeline", run_data_pipeline, settings)
    if data is not None:
        context["validation"] = data["validation"]
        context["fits"] = safe_run("parameter estimation", run_estimation, settings,
                                   data["observed"]) or {}
    context["validation"] = context.get("validation", []) + (
        safe_run("settings validation", write_validation_report, settings) or [])

    context["isolation"] = safe_run("isolation study", run_isolation_study, settings)
    context["spatial"] = safe_run("spatial study", run_spatial_study, settings,
                                  args.skip_frames)
    context["indices"] = safe_run("sensitivity analysis", run_sensitivity, settings) or {}
    context["latent"] = safe_run("latent period comparison", run_latent_study, settings)

    report_path = safe_run("analysis report", build_report,
                           REPORTS_DIR / "analysis_summary.txt", context)
    if report_path is not None:
        logger.info("Analysis summary written to %s", report_path)
    logger.info("All steps finished. Outputs are in the output/ directory.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
