"""Main entry point: runs the complete PRD pipeline and writes every output file.

Usage (from the project root):
    python src/main.py
"""

import logging
import sys

import numpy as np

from config import (
    DATA_DIR,
    DEFAULT_CONFIG_PATH,
    FRAME_DIR,
    IMAGE_DIR,
    OUTPUT_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_PATH,
    REPORT_DIR,
    RESULTS_DIR,
)
from data_management import (
    backup_file,
    ensure_output_dirs,
    load_config_file,
    save_config_file,
    write_text_mirrored,
)
from data_processing import DataProcessor
from data_validation import (
    check_simulation_consistency,
    clean_abnormal_values,
    validate_raw_table,
)
from model_comparison import (
    best_model,
    compare_models,
    latent_period_comparison,
    write_latent_period_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_all, write_estimation_report
from reporting import build_analysis_summary, build_seir_summary
from sensitivity_analysis import (
    run_sensitivity,
    save_sensitivity_outputs,
    summarize_sensitivity,
)
from visualization import (
    plot_isolation_comparison,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_frame,
    plot_spatial_timeseries,
)

LOGGER = logging.getLogger("main")


def _demonstrate_sir_guards(sir_cfg):
    """Show that unusual SIR parameters are rejected without crashing."""
    cases = (("zero recovery rate", {"gamma": 0.0}),
             ("negative transmission rate", {"beta": -0.05}))
    for label, override in cases:
        try:
            SIRModel({**sir_cfg, **override}).run_simulation()
        except ValueError as exc:
            LOGGER.warning("SIR %s rejected safely: %s", label, exc)
        else:
            LOGGER.warning("SIR %s was accepted unexpectedly", label)


def run_classic_models(cfg, ctx):
    """SI, SIR and SEIR models with their figures (PRD 2.1)."""
    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si_model(si_result, IMAGE_DIR / "SI_model_result.png")

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, IMAGE_DIR / "SIR_model_result.png")
    ctx["sir_r0"] = sir_model.basic_reproduction_number
    _demonstrate_sir_guards(cfg["sir"])

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, IMAGE_DIR / "SEIR_model_result.png")
    write_text_mirrored(build_seir_summary(seir_result, seir_model),
                        [PROCESSED_DATA_DIR / "seir_summary.txt"])
    ctx["seir_r0"] = seir_model.basic_reproduction_number

    ctx["model_issues"] = (
        check_simulation_consistency(si_result, cfg["si"]["N"])
        + check_simulation_consistency(sir_result, cfg["sir"]["N"])
        + check_simulation_consistency(seir_result, cfg["seir"]["N"]))
    for issue in ctx["model_issues"]:
        LOGGER.warning("Consistency check: %s", issue)


def run_latent_comparison(cfg, ctx):
    """Comparison of models with and without infectiousness in the latent period."""
    values = cfg["latent_comparison"]["infectivity_values"]
    rows = latent_period_comparison(cfg["seir"], values)
    write_latent_period_comparison(rows, [RESULTS_DIR / "latent_period_comparison.txt"])
    ctx["latent_rows"] = rows


def _isolation_arrays(model):
    """Collect the trajectory arrays of an isolation model run."""
    keys = ("time", "S", "E", "I", "Sq", "Eq", "H", "R")
    return {key: getattr(model, key) for key in keys}


def run_isolation_model(cfg, ctx):
    """Seven-state isolation SEIR model with and without isolation (PRD 2.3)."""
    base = cfg["isolation_seir"]
    with_model = IsolationSEIRModel(base)
    with_model.solve_ode()
    no_isolation = dict(base, q=0.0, alpha=0.0, deltaH=0.0, lambda_val=0.0)
    without_model = IsolationSEIRModel(no_isolation)
    without_model.solve_ode()

    plot_isolation_comparison(_isolation_arrays(with_model),
                              _isolation_arrays(without_model),
                              IMAGE_DIR / "isolation_comparison.png")
    peak_with = int(np.argmax(with_model.I))
    peak_without = int(np.argmax(without_model.I))
    ctx["isolation"] = {
        "peak_I_with": float(with_model.I[peak_with]),
        "peak_day_with": float(with_model.time[peak_with]),
        "peak_I_without": float(without_model.I[peak_without]),
        "peak_day_without": float(without_model.time[peak_without]),
        "final_R_with": float(with_model.R[-1]),
        "final_R_without": float(without_model.R[-1]),
    }


def run_spatial_model(cfg, ctx):
    """Spatial Brownian SEIR model with frames and time series (PRD 2.4)."""
    sp_cfg = cfg["spatial"]
    interval = int(sp_cfg["frame_interval"])

    def save_frame(model, step):
        if step % interval == 0:
            plot_spatial_frame(model.individuals, model.grid_size, step,
                               FRAME_DIR / f"frame_{step}.png")

    with_model = SpatialBrownianModel(sp_cfg)
    hist_with = with_model.run_simulation(callback=save_frame)

    without_model = SpatialBrownianModel(dict(sp_cfg, v1=0.0, v2=0.0))
    hist_without = without_model.run_simulation()

    plot_spatial_timeseries(hist_with, hist_without,
                            IMAGE_DIR / "spatial_brownian_timeseries.png")
    ctx["spatial"] = {
        "peak_I_with": float(np.max(hist_with["I"])),
        "peak_I_without": float(np.max(hist_without["I"])),
        "final_R_with": float(hist_with["R"][-1]),
        "final_R_without": float(hist_without["R"][-1]),
    }


def run_data_pipeline(cfg, ctx):
    """Data loading, preprocessing, estimation and prediction comparison (PRD 2.2)."""
    processor = DataProcessor()
    backup_file(RAW_DATA_PATH)
    if not processor.load_raw_data(RAW_DATA_PATH):
        LOGGER.error("Real data unavailable at %s; data-driven steps skipped",
                     RAW_DATA_PATH)
        ctx["data_loaded"] = False
        return
    ctx["data_loaded"] = True
    ctx["validation_issues"] = validate_raw_table(processor.raw_data)
    for issue in ctx["validation_issues"]:
        LOGGER.warning("Data validation: %s", issue)
    processor.raw_data = clean_abnormal_values(processor.raw_data)

    est_cfg = cfg["estimation"]
    population = float(est_cfg["population"])
    processor.compute_daily_values(population, int(est_cfg["latent_days"]))
    processor.save_processed_data([DATA_DIR, PROCESSED_DATA_DIR])
    observations = processor.get_observations()

    estimates = estimate_all(observations, population, float(est_cfg["dt"]))
    ctx["estimates"] = estimates
    write_estimation_report(
        estimates, population,
        [RESULTS_DIR / "parameter_estimation.txt",
         OUTPUT_DIR / "parameter_estimation.txt"])

    rows = compare_models(observations, estimates)
    best = best_model(rows)
    write_model_comparison(rows, best, [RESULTS_DIR / "model_comparison.txt"])
    ctx["comparison_rows"] = rows
    ctx["best_model"] = best


def run_sensitivity_analysis(cfg, ctx):
    """One-at-a-time sensitivity analysis of the SEIR model (PRD 2.5)."""
    sens = cfg["sensitivity"]
    frame = run_sensitivity(cfg["seir"], sens["factors"], sens["parameters"])
    summary = summarize_sensitivity(frame)
    save_sensitivity_outputs(frame, summary)
    ctx["sensitivity_summary"] = summary


def write_report(_cfg, ctx):
    """Consolidated analysis summary (PRD 2.6)."""
    text = build_analysis_summary(ctx)
    write_text_mirrored(text, [REPORT_DIR / "analysis_summary.txt",
                               OUTPUT_DIR / "analysis_summary.txt"])


STEPS = (
    ("classic models", run_classic_models),
    ("latent period comparison", run_latent_comparison),
    ("isolation model", run_isolation_model),
    ("spatial model", run_spatial_model),
    ("data pipeline", run_data_pipeline),
    ("sensitivity analysis", run_sensitivity_analysis),
    ("analysis report", write_report),
)


def main(argv=None):
    """Run every step. Returns 0 on success, 1 when any step failed."""
    del argv  # no command-line options are defined
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    cfg = load_config_file(DEFAULT_CONFIG_PATH)
    save_config_file(cfg, DEFAULT_CONFIG_PATH)

    ctx = {}
    failures = 0
    for name, step in STEPS:
        LOGGER.info("== Step: %s", name)
        try:
            step(cfg, ctx)
        except ValueError as exc:
            failures += 1
            LOGGER.error("Step '%s' rejected invalid input: %s", name, exc)
        except Exception:  # keep the pipeline running; log full traceback
            failures += 1
            LOGGER.exception("Step '%s' failed", name)
    LOGGER.info("Pipeline finished with %d failed step(s)", failures)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
