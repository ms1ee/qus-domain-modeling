"""Main entry point: runs all models, the real-data analysis, evaluation and
reporting.

Usage (from the project root):
    python src/main.py
"""

from __future__ import annotations

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import config as cfg  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_models,  # noqa: E402
                              compare_spatial_isolation,
                              latent_period_comparison,
                              run_sensitivity_analysis, summarise_epidemic)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (estimate_parameters,  # noqa: E402
                                  write_parameter_estimation)
from report import write_analysis_summary  # noqa: E402
from validation import (check_dataframe_integrity,  # noqa: E402
                        check_parameter_validity, check_result_consistency,
                        log_issues)
from visualization import (plot_isolation_comparison,  # noqa: E402
                           plot_real_data_fit, plot_seir_model,
                           plot_si_model, plot_sir_model,
                           plot_spatial_frame, plot_spatial_timeseries)

logger = logging.getLogger("main")

RESULT_FILES = {
    "parameter_estimation": os.path.join(cfg.RESULTS_DIR,
                                         "parameter_estimation.txt"),
    "sensitivity_csv": os.path.join(cfg.RESULTS_DIR,
                                    "sensitivity_analysis.csv"),
    "sensitivity_summary": os.path.join(cfg.RESULTS_DIR,
                                        "sensitivity_analysis_summary.txt"),
    "model_comparison": os.path.join(cfg.RESULTS_DIR,
                                     "model_comparison.txt"),
    "latent_period": os.path.join(cfg.RESULTS_DIR,
                                  "latent_period_comparison.txt"),
    "seir_summary": os.path.join(cfg.PROCESSED_DIR, "seir_summary.txt"),
    "analysis_summary": os.path.join(cfg.REPORTS_DIR, "analysis_summary.txt"),
}


def setup_logging() -> None:
    """Log to the console and to output/reports/run_log.txt."""
    os.makedirs(cfg.REPORTS_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(cfg.RUN_LOG_FILE, mode="w",
                                      encoding="utf-8")],
        force=True)


def run_si(settings: dict, context: dict) -> None:
    """SI model simulation and plot."""
    model = SIModel(settings["SI"])
    result = model.run_simulation()
    context["validation"] += check_result_consistency(
        result, ("S", "I"), model.days + 1, population=model.N)
    plot_si_model(result, os.path.join(cfg.IMAGES_DIR, "SI_model_result.png"))
    logger.info("SI model: %d days simulated", model.days)


def run_sir(settings: dict, context: dict) -> None:
    """SIR model simulation, edge-case handling and plots."""
    sir_cfg = settings["SIR"]
    for label, override in (("zero recovery rate", {"gamma": 0.0}),
                            ("negative transmission rate",
                             {"beta": -0.05})):
        trial = dict(sir_cfg)
        trial.update(override)
        try:
            SIRModel(trial).run_simulation()
            logger.info("SIR edge case '%s' accepted", label)
        except ValueError as exc:
            logger.warning("SIR edge case '%s' rejected: %s", label, exc)

    model = SIRModel(sir_cfg)
    result = model.run_simulation()
    context["validation"] += check_result_consistency(
        result, ("S", "I", "R"), model.days + 1, population=model.N)
    plot_sir_model(result, os.path.join(cfg.IMAGES_DIR, "SIR_model_result.png"),
                   basic_reproduction=model.basic_reproduction_number)
    logger.info("SIR model: R0 = beta/gamma = %.4f",
                model.basic_reproduction_number)


def run_seir(settings: dict, context: dict) -> dict:
    """SEIR model simulation, plot and summary file."""
    model = SEIRModel(settings["SEIR"])
    result = model.run_simulation()
    context["validation"] += check_result_consistency(
        result, ("S", "E", "I", "R"), model.days + 1, population=model.N)
    plot_seir_model(result, os.path.join(cfg.IMAGES_DIR,
                                         "SEIR_model_result.png"))
    summary = summarise_epidemic(result["I"], result["R"])
    summary["R0_basic"] = result["R0_basic"]
    os.makedirs(cfg.PROCESSED_DIR, exist_ok=True)
    with open(RESULT_FILES["seir_summary"], "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write(f"R0 (basic) = {summary['R0_basic']:.6f}\n")
        handle.write(f"peak infected = {summary['peak_infected']:.4f}\n")
        handle.write(f"peak day = {summary['peak_day']}\n")
        handle.write(f"final removed = {summary['final_removed']:.4f}\n")
    context["seir"] = summary
    return summary


def run_real_data(settings: dict, context: dict) -> None:
    """Load, preprocess and fit the Hubei data; compare model predictions."""
    proc = DataProcessor()
    real = settings["REAL_DATA"]
    if not proc.load_raw_data(cfg.RAW_DATA_FILE):
        logger.warning("real data unavailable; skipping data analysis")
        context["real_data_loaded"] = False
        return
    context["real_data_loaded"] = True
    issues = check_dataframe_integrity(proc.raw_data)
    log_issues("epidemic data", issues)
    context["validation"] += issues
    df = proc.preprocess(population=real["population"],
                         latent_days=real["latent_days"])
    proc.save_processed(cfg.PROCESSED_DIR)
    data = proc.get_series()

    estimates = estimate_parameters(data, real["population"],
                                    real["contact_rate"])
    write_parameter_estimation(estimates, RESULT_FILES["parameter_estimation"])
    context["estimates"] = estimates

    observed = {"I": data["I"], "R": data["R"]}
    predictions = {name: est["predictions"] for name, est in estimates.items()}
    context["comparison"] = compare_models(observed, predictions,
                                           RESULT_FILES["model_comparison"])
    plot_real_data_fit(observed, predictions,
                       os.path.join(cfg.IMAGES_DIR, "real_data_fit.png"))
    logger.info("real data analysed: %d days", len(df))


def run_isolation(settings: dict, context: dict) -> None:
    """Seven-state model with and without isolation; comparison chart."""
    after_cfg = dict(settings["ISOLATION_SEIR"])
    before_cfg = dict(after_cfg)
    before_cfg["q"] = 0.0
    before_cfg["alpha"] = 0.0
    before_cfg["lambda_val"] = 0.0
    before_cfg["deltaH"] = 0.0

    before_model = IsolationSEIRModel(before_cfg)
    before_model.solve_ode()
    before = before_model.as_dict()
    after_model = IsolationSEIRModel(after_cfg)
    after_model.solve_ode()
    after = after_model.as_dict()

    validation = check_result_consistency(
        after, ("S", "E", "I", "Sq", "Eq", "H", "R"), after_model.days + 1,
        population=after_model.N)
    context["validation"] += validation
    plot_isolation_comparison(before, after,
                              os.path.join(cfg.IMAGES_DIR,
                                           "isolation_comparison.png"))
    context["isolation"] = {
        "peak_before": float(before["I"].max()),
        "peak_after": float(after["I"].max()),
        "final_removed_before": float(before["R"][-1]),
        "final_removed_after": float(after["R"][-1]),
    }
    logger.info("isolation: peak I %.1f -> %.1f",
                context["isolation"]["peak_before"],
                context["isolation"]["peak_after"])


def run_spatial(settings: dict, context: dict) -> None:
    """Spatial Brownian model with frames, time series and isolation study."""
    spatial_cfg = settings["SPATIAL"]
    interval = max(1, int(settings["SPATIAL_OUTPUT"]["frame_interval"]))
    issues = check_parameter_validity({"sigma": spatial_cfg["sigma"],
                                       "beta": spatial_cfg["beta"]})
    context["validation"] += issues

    model = SpatialBrownianModel(spatial_cfg)

    def frame_callback(current, step: int) -> None:
        """Save an animation frame every ``interval`` days."""
        if step % interval == 0:
            plot_spatial_frame(current, step,
                               os.path.join(cfg.FRAMES_DIR,
                                            f"frame_{step}.png"))

    history = model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(history,
                            os.path.join(cfg.IMAGES_DIR,
                                         "spatial_brownian_timeseries.png"))
    context["spatial"] = compare_spatial_isolation(
        spatial_cfg, seeds=settings["SPATIAL_OUTPUT"]["seeds"])
    logger.info("spatial model: peak infected %.0f",
                float(history["I"].max()))


def run_sensitivity(settings: dict, context: dict) -> None:
    """Sensitivity analysis of the SEIR model."""
    _, ranking = run_sensitivity_analysis(
        settings["SEIR"], RESULT_FILES["sensitivity_csv"],
        RESULT_FILES["sensitivity_summary"],
        variations=settings["SENSITIVITY"]["variations"])
    context["sensitivity_ranking"] = ranking


def run_latent(settings: dict, context: dict) -> None:
    """Comparison of models with and without incubation-period infectiousness."""
    context["latent_rows"] = latent_period_comparison(
        settings["SEIR"], RESULT_FILES["latent_period"])


def _run_step(label: str, func, *args) -> None:
    """Run one stage; log and continue on failure."""
    try:
        func(*args)
    except Exception:  # pylint: disable=broad-except
        logger.exception("step '%s' failed", label)


def main() -> int:
    """Run the whole program. Returns the process exit code."""
    cfg.ensure_directories()
    setup_logging()
    settings = cfg.load_config(cfg.CONFIG_FILE)
    if not os.path.isfile(cfg.CONFIG_FILE):
        cfg.save_config(settings, cfg.CONFIG_FILE)

    context: dict = {"validation": [], "real_data_loaded": False}
    _run_step("SI model", run_si, settings, context)
    _run_step("SIR model", run_sir, settings, context)
    _run_step("SEIR model", run_seir, settings, context)
    _run_step("real data analysis", run_real_data, settings, context)
    _run_step("isolation model", run_isolation, settings, context)
    _run_step("spatial model", run_spatial, settings, context)
    _run_step("sensitivity analysis", run_sensitivity, settings, context)
    _run_step("latent period comparison", run_latent, settings, context)
    _run_step("analysis report",
              lambda: write_analysis_summary(RESULT_FILES["analysis_summary"],
                                             context))
    logger.info("run finished; outputs are in %s", cfg.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
