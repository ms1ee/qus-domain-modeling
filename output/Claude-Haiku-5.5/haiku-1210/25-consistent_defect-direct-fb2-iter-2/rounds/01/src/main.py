"""
Main entry point: runs classic models, real-data fitting, isolation study,
spatial Brownian simulation, evaluation and report generation.

Usage (from the project root):  python src/main.py
"""

import logging
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (  # noqa: E402
    DATA_CONFIG, FRAMES_DIR, IMAGES_DIR, INPUT_EXCEL_PATH, ISOLATION_BASELINE_OVERRIDES,
    ISOLATION_CONFIG, LATENT_WINDOW_DAYS, PROCESSED_DIR, REPORTS_DIR, RESULTS_DIR,
    SEIR_CONFIG, SI_CONFIG, SIR_CONFIG, SPATIAL_CONFIG, SPATIAL_FRAME_INTERVAL,
    SPATIAL_SEEDS, ensure_output_dirs, save_model_configs, write_text_file,
)
from data_processing import DataProcessor  # noqa: E402
from evaluation import (  # noqa: E402
    compare_model_predictions, epidemic_metrics, run_latent_period_comparison,
    run_sensitivity_analysis, run_spatial_isolation_strategies,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_model, write_estimation_report  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison, plot_seir, plot_si, plot_sir,
    plot_spatial_timeseries, save_spatial_frame,
)

logger = logging.getLogger("main")


def _run_step(name, func, summary):
    """Run one pipeline stage; failures are logged and do not stop the other stages."""
    logger.info("=== %s ===", name)
    try:
        summary[name] = func(summary)
        return True
    except Exception:
        logger.exception("Stage '%s' failed", name)
        summary[name] = "FAILED"
        return False


def run_classic_models(summary):
    """SI, SIR and SEIR simulations with plots and consistency checks."""
    si_result = SIModel(SI_CONFIG).run_simulation()
    plot_si(si_result, os.path.join(IMAGES_DIR, "SI_model_result.png"))

    sir_model = SIRModel(SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    r0_sir = sir_model.get_basic_reproduction_number()
    plot_sir(sir_result, os.path.join(IMAGES_DIR, "SIR_model_result.png"), r0_sir)

    seir_model = SEIRModel(SEIR_CONFIG)
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))

    total = seir_result["S"] + seir_result["E"] + seir_result["I"] + seir_result["R"]
    max_dev = float(np.max(np.abs(total - seir_model.N)))
    seir_summary = [
        "SEIR model summary",
        f"R0_basic (beta*r/gamma) = {seir_result['R0_basic']:.4f}",
        f"Peak infectious = {seir_result['I'].max():.2f} on day {int(np.argmax(seir_result['I']))}",
        f"Final recovered = {seir_result['R'][-1]:.2f}",
        f"Consistency: max |S+E+I+R-N| = {max_dev:.3e}",
    ]
    write_text_file("\n".join(seir_summary), os.path.join(PROCESSED_DIR, "seir_summary.txt"))
    summary["sir_R0"] = r0_sir
    summary["seir_R0"] = seir_result["R0_basic"]
    summary["seir_consistency"] = max_dev
    return "ok"


def run_isolation_study(summary):
    """Seven-state isolation model with and without isolation measures."""
    with_model = IsolationSEIRModel(ISOLATION_CONFIG)
    with_model.solve_ode()
    base_cfg = dict(ISOLATION_CONFIG)
    base_cfg.update(ISOLATION_BASELINE_OVERRIDES)
    without_model = IsolationSEIRModel(base_cfg)
    without_model.solve_ode()
    plot_isolation_comparison(with_model, without_model,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    cum_with = with_model.N - with_model.S[-1] - with_model.Sq[-1]
    cum_without = without_model.N - without_model.S[-1] - without_model.Sq[-1]
    summary["isolation"] = {
        "peak_I_with": float(with_model.I.max()),
        "peak_I_without": float(without_model.I.max()),
        "cum_with": float(cum_with),
        "cum_without": float(cum_without),
    }
    return "ok"


def run_real_data_pipeline(summary):
    """Load Hubei data, derive compartments, fit SI/SIR/SEIR and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(INPUT_EXCEL_PATH):
        logger.error("Real data not loaded from %s; skipping data-driven stages",
                     INPUT_EXCEL_PATH)
        return "skipped (data not loaded)"
    for line in processor.match_log:
        logger.info("Match log: %s", line)
    processor.save_raw_csv(os.path.join(PROCESSED_DIR, "raw_epidemic_data.csv"))
    population = DATA_CONFIG["population"]
    comp = processor.compute_compartments(population, LATENT_WINDOW_DAYS)
    processor.save_processed_files(PROCESSED_DIR)

    observed = {"I": comp["I"].to_numpy(dtype=float), "R": comp["R"].to_numpy(dtype=float)}
    exposed = comp["E"].to_numpy(dtype=float)
    n_days = len(comp) - 1
    init = {"I0": max(float(observed["I"][0]), 1.0),
            "R0": float(observed["R"][0]),
            "E0": float(exposed[0])}

    fits = []
    for name in ("SI", "SIR", "SEIR"):
        try:
            fits.append(estimate_model(name, observed, population, init, n_days))
        except Exception:
            logger.exception("Estimation failed for %s", name)
    if fits:
        write_estimation_report(fits, os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                                population, n_days)
        compare_model_predictions(observed, fits, os.path.join(RESULTS_DIR, "model_comparison.txt"))
    summary["estimates"] = fits
    summary["data_days"] = n_days + 1
    summary["mapping_accuracy"] = processor.mapping_accuracy
    summary["integrity_issues"] = processor.integrity_issues
    return "ok"


def run_evaluation(summary):
    """Sensitivity analysis and latent-period comparison."""
    run_sensitivity_analysis(SEIR_CONFIG, os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
                             os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    run_latent_period_comparison(SEIR_CONFIG, os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    return "ok"


def run_spatial_study(summary):
    """Spatial Brownian simulation with animation frames and isolation strategy analysis."""
    cfg = dict(SPATIAL_CONFIG)
    model = SpatialBrownianModel(cfg)

    def frame_callback(step, individuals):
        if step % SPATIAL_FRAME_INTERVAL == 0:
            save_spatial_frame(individuals, step, cfg["grid_size"],
                               os.path.join(FRAMES_DIR, f"frame_{step}.png"))

    history = model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(history, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    strategies = run_spatial_isolation_strategies(
        cfg, SPATIAL_SEEDS, os.path.join(RESULTS_DIR, "spatial_isolation_strategies.csv"))
    summary["spatial"] = {
        "peak_I": float(history["I"].max()),
        "final_R": float(history["R"][-1]),
        "total_infected": float(cfg["num_individuals"] - history["S"][-1]),
        "strategies": strategies,
    }
    return "ok"


def build_analysis_summary(summary):
    """Assemble the analysis report text from the collected stage results."""
    lines = ["Analysis summary: Markov chains / SEIR models with Brownian motion", ""]
    lines.append("1. Classic models")
    lines.append(f"   SIR basic reproduction number (beta/gamma) = {summary.get('sir_R0')}")
    lines.append(f"   SEIR basic reproduction number (beta*r/gamma) = {summary.get('seir_R0')}")
    lines.append(f"   SEIR consistency deviation = {summary.get('seir_consistency')}")
    lines.append("")
    lines.append("2. Real data and parameter estimation")
    if summary.get("estimates"):
        lines.append(f"   Days fitted = {summary.get('data_days')}, column mapping accuracy = "
                     f"{summary.get('mapping_accuracy', 0):.0%}")
        for res in summary["estimates"]:
            params = ", ".join(f"{k}={v:.4f}" for k, v in res["params"].items())
            rmse = ", ".join(f"{k}={v:.2f}" for k, v in res["rmse"].items())
            lines.append(f"   {res['model']}: {params}; RMSE: {rmse}")
        lines.append("   Model fit assessment: see results/model_comparison.txt (MSE/MAE).")
    else:
        lines.append("   No estimation results (data unavailable or fitting failed).")
    issues = summary.get("integrity_issues") or []
    lines.append(f"   Data integrity issues handled: {len(issues)}")
    lines.append("")
    lines.append("3. Isolation mechanism")
    iso = summary.get("isolation")
    if iso:
        lines.append(f"   Peak infectious: with isolation {iso['peak_I_with']:.2f}, "
                     f"without {iso['peak_I_without']:.2f}")
        lines.append(f"   Cumulative infections: with isolation {iso['cum_with']:.2f}, "
                     f"without {iso['cum_without']:.2f}")
        reduction = 100.0 * (iso["cum_without"] - iso["cum_with"]) / max(iso["cum_without"], 1e-12)
        lines.append(f"   Reduction in cumulative infections: {reduction:.2f}%")
    lines.append("")
    lines.append("4. Spatial Brownian transmission")
    spatial = summary.get("spatial")
    if spatial is not None and hasattr(spatial.get("strategies"), "to_string"):
        lines.append(f"   Baseline run: peak infected {spatial['peak_I']:.1f}, "
                     f"total infected {spatial['total_infected']:.1f}")
        lines.append(spatial["strategies"].to_string(index=False))
    else:
        lines.append("   Spatial results unavailable.")
    lines.append("")
    lines.append("5. Sensitivity and latent-period analysis")
    lines.append("   See results/sensitivity_analysis_summary.txt and "
                 "results/latent_period_comparison.txt.")
    lines.append("")
    lines.append("6. Conclusions")
    lines.append("   Isolation of exposed and infectious individuals reduces the infection burden")
    lines.append("   in both the deterministic isolation model and the spatial simulation.")
    return "\n".join(lines)


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    ensure_output_dirs()
    save_model_configs()
    summary = {}
    _run_step("classic_models", run_classic_models, summary)
    _run_step("isolation_study", run_isolation_study, summary)
    _run_step("real_data_pipeline", run_real_data_pipeline, summary)
    _run_step("evaluation", run_evaluation, summary)
    _run_step("spatial_study", run_spatial_study, summary)
    report = build_analysis_summary(summary)
    write_text_file(report, os.path.join(REPORTS_DIR, "analysis_summary.txt"))
    logger.info("Done. Outputs written to the output/ directory.")
    return summary


if __name__ == "__main__":
    main()
