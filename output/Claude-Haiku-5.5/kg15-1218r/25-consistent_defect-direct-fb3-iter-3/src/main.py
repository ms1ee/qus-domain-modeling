"""Main entry point: runs every model, the data pipeline and the analysis.

Usage:  python src/main.py
Outputs are written to the output/ directory (see PRD section 5.5).
"""

import logging
import sys

import pandas as pd

import config as cfg
from data_processing import DataProcessor
from model_evaluation import (compare_latent_infectiousness, compare_models,
                              run_sensitivity_analysis, write_latent_comparison,
                              write_model_comparison, write_sensitivity_outputs)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir, write_estimation_report
from reporting import write_analysis_summary, write_text
from visualization import (plot_isolation_comparison, plot_seir, plot_si, plot_sir,
                           plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("epidemic_markov")


def run_classic_models():
    """SI, SIR and SEIR simulations with their figures (PRD 2.1)."""
    si_result = SIModel(cfg.SI_CONFIG).run_simulation()
    plot_si(si_result, cfg.IMAGES_DIR / "SI_model_result.png")
    logger.info("SI model: final infectious count %.1f", si_result["I"][-1])

    sir_model = SIRModel(cfg.SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    r0 = sir_model.basic_reproduction_number()
    plot_sir(sir_result, cfg.IMAGES_DIR / "SIR_model_result.png",
             title=f"SIR model (R0 = beta/gamma = {r0:.3f})")
    logger.info("SIR model: R0 = %s", r0)

    seir_model = SEIRModel(cfg.SEIR_CONFIG)
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, cfg.IMAGES_DIR / "SEIR_model_result.png")
    write_text(cfg.DATA_OUT_DIR / "seir_summary.txt", [
        "SEIR MODEL SUMMARY", "=" * 50,
        f"Population N: {seir_model.N}",
        f"Basic reproduction number R0: {seir_result['R0_basic']:.4f}",
        f"Peak infectious: {seir_result['I'].max():.2f} at day {int(seir_result['I'].argmax())}",
        f"Final susceptible: {seir_result['S'][-1]:.2f}",
        f"Final recovered: {seir_result['R'][-1]:.2f}",
    ])


def run_edge_case_checks():
    """Show that invalid SIR inputs are rejected with clear messages (PRD 2.1)."""
    cases = [
        ("gamma = 0 (valid, SI limit)", {"gamma": 0}),
        ("negative beta", {"beta": -0.05}),
        ("negative population", {"N": -5, "S0": -6}),
        ("initial conditions do not sum to N", {"S0": 5000}),
        ("dt larger than days", {"dt": 500.0}),
        ("gamma out of range", {"gamma": 50.0}),
    ]
    for label, override in cases:
        config = dict(cfg.SIR_CONFIG)
        config.update(override)
        try:
            model = SIRModel(config)
            model.run_simulation()
            logger.info("Edge case '%s' accepted, R0 = %s", label,
                        model.basic_reproduction_number())
        except ValueError as exc:
            logger.warning("Edge case '%s' rejected: %s", label, exc)


def run_data_pipeline():
    """Load Hubei data, preprocess, estimate parameters and compare models (PRD 2.2, 2.5)."""
    processor = DataProcessor()
    if not processor.load_raw_data(cfg.EPIDEMIC_DATA_PATH):
        logger.error("Epidemic data could not be loaded; data modelling skipped")
        return None
    for line in processor.match_log:
        logger.info("match: %s", line)
    processor.save_raw_csv(cfg.DATA_OUT_DIR / "raw_data.csv")
    processed = processor.compute_compartments(cfg.HUBEI_POPULATION, cfg.LATENCY_DAYS)
    processor.save_processed(cfg.DATA_OUT_DIR)

    S = processed["S"].to_numpy(dtype=float)
    E = processed["E"].to_numpy(dtype=float)
    I = processed["I"].to_numpy(dtype=float)
    R = processed["R"].to_numpy(dtype=float)

    sir_fit = fit_sir(S, I, R)
    seir_fit = fit_seir(S, E, I, R)
    write_estimation_report(cfg.RESULTS_DIR / "parameter_estimation.txt",
                            sir_fit, seir_fit, len(I))

    comparison = compare_models(S, E, I, R, sir_fit, seir_fit)
    write_model_comparison(cfg.RESULTS_DIR / "model_comparison.txt", comparison)

    return {
        "data": {"match_accuracy": processor.match_accuracy, "n_rows": len(I),
                 "issues": processor.validation_issues},
        "sir_fit": sir_fit,
        "seir_fit": seir_fit,
        "comparison": comparison,
    }


def run_isolation_study():
    """Isolation SEIR with and without isolation measures (PRD 2.3)."""
    isolated = IsolationSEIRModel(cfg.ISOLATION_CONFIG)
    isolated.solve_ode()
    no_iso_config = dict(cfg.ISOLATION_CONFIG)
    no_iso_config.update({"q": 0.0, "alpha": 0.0})
    baseline = IsolationSEIRModel(no_iso_config)
    baseline.solve_ode()
    plot_isolation_comparison(baseline, isolated, cfg.IMAGES_DIR / "isolation_comparison.png")

    peak_base = float(baseline.I.max())
    peak_iso = float(isolated.I.max())
    cum_base = float(baseline.N - baseline.S[-1] - baseline.Sq[-1])
    cum_iso = float(isolated.N - isolated.S[-1] - isolated.Sq[-1])
    return {
        "peak infectious without isolation": peak_base,
        "peak infectious with isolation": peak_iso,
        "cumulative infections without isolation": cum_base,
        "cumulative infections with isolation": cum_iso,
        "reduction of cumulative infections (%)":
            100.0 * (cum_base - cum_iso) / cum_base if cum_base > 0 else 0.0,
    }


def run_spatial_study():
    """Spatial Brownian SEIR with isolation, its frames and isolation comparison (PRD 2.4)."""
    model = SpatialBrownianModel(cfg.SPATIAL_CONFIG)
    records = model.run_simulation(snapshot_interval=5)
    plot_spatial_timeseries(records, cfg.IMAGES_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(model.snapshots, cfg.SPATIAL_CONFIG["grid_size"], cfg.FRAMES_DIR)

    no_iso_config = dict(cfg.SPATIAL_CONFIG)
    no_iso_config.update({"v1": 0.0, "v2": 0.0})
    baseline = SpatialBrownianModel(no_iso_config)
    base_records = baseline.run_simulation()

    return {
        "peak infectious with isolation": float(records["I"].max()),
        "peak infectious without isolation": float(base_records["I"].max()),
        "final recovered with isolation": float(records["R"][-1]),
        "final recovered without isolation": float(base_records["R"][-1]),
        "total individuals ever infected with isolation":
            float(cfg.SPATIAL_CONFIG["num_individuals"] - records["S"][-1]),
        "total individuals ever infected without isolation":
            float(cfg.SPATIAL_CONFIG["num_individuals"] - base_records["S"][-1]),
    }


def run_step(name, func, *args, **kwargs):
    """Run one pipeline stage; log failures so the remaining stages still run."""
    try:
        logger.info("=== %s ===", name)
        return func(*args, **kwargs)
    except Exception:  # keep going; the failure is logged with its traceback
        logger.exception("Stage '%s' failed", name)
        return None


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    cfg.ensure_output_dirs()
    cfg.save_json({
        "SI": cfg.SI_CONFIG, "SIR": cfg.SIR_CONFIG, "SEIR": cfg.SEIR_CONFIG,
        "isolation": cfg.ISOLATION_CONFIG, "spatial": cfg.SPATIAL_CONFIG,
        "hubei_population": cfg.HUBEI_POPULATION, "latency_days": cfg.LATENCY_DAYS,
    }, cfg.DATA_OUT_DIR / "model_config.json")

    run_step("classic models", run_classic_models)
    run_step("edge cases", run_edge_case_checks)

    def sensitivity_stage():
        rows = run_sensitivity_analysis(cfg.SEIR_CONFIG)
        pd.DataFrame(rows).to_csv(cfg.RESULTS_DIR / "sensitivity_analysis.csv", index=False)
        return write_sensitivity_outputs(rows, cfg.RESULTS_DIR / "sensitivity_analysis.csv",
                                         cfg.RESULTS_DIR / "sensitivity_analysis_summary.txt")

    def latent_stage():
        rows = compare_latent_infectiousness(cfg.SEIR_CONFIG)
        write_latent_comparison(cfg.RESULTS_DIR / "latent_period_comparison.txt", rows)
        return {"rows": rows}

    data_context = run_step("data pipeline", run_data_pipeline) or {}
    isolation = run_step("isolation study", run_isolation_study) or {}
    spatial = run_step("spatial study", run_spatial_study) or {}
    sensitivity = run_step("sensitivity analysis", sensitivity_stage) or {}
    latent = run_step("latent period comparison", latent_stage) or {}

    context = dict(data_context)
    context.update({
        "isolation": isolation,
        "spatial": spatial,
        "sensitivity": sensitivity,
        "latent": latent,
    })
    if "comparison" in context:
        context["comparison"] = dict(context["comparison"])
    run_step("analysis summary", write_analysis_summary,
             cfg.REPORTS_DIR / "analysis_summary.txt", context)
    logger.info("All outputs written to %s", cfg.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
