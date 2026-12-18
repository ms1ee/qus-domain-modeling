"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py [--skip-frames] [--skip-real-data]
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    check_model_consistency,
    compare_isolation_effect,
    compare_models,
    compute_sensitivity_indices,
    latent_period_comparison,
    run_sensitivity_analysis,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_summary,
    write_text_report,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import run_parameter_estimation, write_estimation_report  # noqa: E402
from settings import (  # noqa: E402
    HUBEI_POPULATION,
    IMAGES_DIR,
    ISOLATION_SEIR_CONFIG,
    PROCESSED_DATA_DIR,
    RAW_CSV_FILE,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    SEIR_CONFIG,
    SI_CONFIG,
    SIR_CONFIG,
    SPATIAL_CONFIG,
    SPATIAL_FRAMES_DIR,
    save_config_json,
)
from utils import ensure_directories, setup_logging, write_lines  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_si,
    plot_seir,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def run_basic_models(report):
    """SI, SIR and SEIR models (PRD 2.1)."""
    si = SIModel(SI_CONFIG).run_simulation()
    plot_si(si, IMAGES_DIR / "SI_model_result.png")
    report.append(("SI model", [
        f"N={SI_CONFIG['N']}, beta={SI_CONFIG['beta']}, r={SI_CONFIG['r']}, days={SI_CONFIG['days']}",
        f"final S={si['S'][-1]:.2f}, final I={si['I'][-1]:.2f}",
    ]))

    sir_model = SIRModel(SIR_CONFIG)
    sir = sir_model.run_simulation()
    plot_sir(sir, IMAGES_DIR / "SIR_model_result.png")
    report.append(("SIR model", [
        f"beta={SIR_CONFIG['beta']}, gamma={SIR_CONFIG['gamma']}, days={SIR_CONFIG['days']}",
        f"basic reproduction number R0 = {sir_model.basic_reproduction_number():.3f}",
        f"peak I = {np.max(sir['I']):.1f} on day {int(np.argmax(sir['I']))}",
        f"final R = {sir['R'][-1]:.1f}",
    ]))

    seir_model = SEIRModel(SEIR_CONFIG)
    seir = seir_model.run_simulation()
    plot_seir(seir, IMAGES_DIR / "SEIR_model_result.png")
    lines = [
        f"N={seir_model.N}, beta={seir_model.beta}, sigma={seir_model.sigma}, "
        f"gamma={seir_model.gamma}, r={seir_model.r}",
        f"basic reproduction number R0 = {seir['R0_basic']:.3f}",
        f"peak I = {np.max(seir['I']):.1f} on day {int(np.argmax(seir['I']))}",
        f"final S={seir['S'][-1]:.1f}, E={seir['E'][-1]:.1f}, I={seir['I'][-1]:.1f}, R={seir['R'][-1]:.1f}",
    ]
    write_lines(PROCESSED_DATA_DIR / "seir_summary.txt", lines)
    report.append(("SEIR model", lines))


def run_real_data(report):
    """Real-data loading, preprocessing, estimation and model comparison (PRD 2.2, 2.5)."""
    proc = DataProcessor()
    if not proc.load_raw_data(RAW_DATA_FILE):
        logger.warning("real data could not be loaded from %s; skipping", RAW_DATA_FILE)
        report.append(("Real data", [f"Data file not loaded: {RAW_DATA_FILE}. Real-data modelling skipped."]))
        return None

    proc.save_raw_csv(RAW_CSV_FILE)
    daily = proc.compute_compartments(population=HUBEI_POPULATION)
    proc.save_compartment_files(PROCESSED_DATA_DIR)
    proc.save_daily_csv(RESULTS_DIR / "daily_compartments.csv")

    data_lines = [
        f"column matching accuracy = {proc.match_accuracy * 100:.0f}%",
        *proc.match_log,
        f"integrity issues: {len(proc.integrity_issues)}",
        *proc.integrity_issues,
        f"days = {len(daily)}",
    ]
    report.append(("Data preprocessing", data_lines))

    fits = run_parameter_estimation(daily, HUBEI_POPULATION)
    write_estimation_report(fits, RESULTS_DIR / "parameter_estimation.txt")
    report.append(("Parameter estimation", [
        f"{name}: " + ", ".join(f"{k}={v:.5g}" for k, v in fit["parameters"].items())
        + (f", R0={fit['R0']:.3f}" if fit["R0"] is not None else "")
        + f", RMSE(I)={fit['rmse_I']:.2f}"
        for name, fit in fits.items()
    ]))

    rows = compare_models(daily["I"].to_numpy(), daily["R"].to_numpy(), fits)
    write_model_comparison(rows, RESULTS_DIR / "model_comparison.txt")
    best = min((r for r in rows if np.isfinite(r["MSE_I"])), key=lambda r: r["MSE_I"])
    report.append(("Prediction accuracy", [
        f"{r['model']}: MSE(I)={r['MSE_I']:.2f}, MAE(I)={r['MAE_I']:.2f}" for r in rows
    ] + [f"Best model on I(t): {best['model']}"]))
    return fits


def run_isolation(report):
    """Seven-state isolation SEIR model and comparison chart (PRD 2.3)."""
    scenarios_cfg = {
        "no isolation (q=0)": dict(ISOLATION_SEIR_CONFIG, q=0.0),
        "PRD isolation (q=1e-6)": dict(ISOLATION_SEIR_CONFIG),
        "enhanced isolation (q=1e-3)": dict(ISOLATION_SEIR_CONFIG, q=1e-3),
    }
    results, lines = {}, []
    N = ISOLATION_SEIR_CONFIG["N"]
    for label, cfg in scenarios_cfg.items():
        model = IsolationSEIRModel(cfg)
        res = model.solve_ode()
        results[label] = res
        lines.append(f"{label}: peak I={np.max(res['I']):.1f} (day {int(np.argmax(res['I']))}), "
                     f"final cumulative infected={N - res['S'][-1]:.1f}, "
                     f"final hospitalised H={res['H'][-1]:.1f}")
    plot_isolation_comparison(results, N, IMAGES_DIR / "isolation_comparison.png")
    report.append(("Isolation mechanism", lines))


def run_spatial(report, save_frames):
    """Spatial Brownian transmission model (PRD 2.4)."""
    model = SpatialBrownianModel(SPATIAL_CONFIG)
    hist = model.run_simulation()
    plot_spatial_timeseries(hist, IMAGES_DIR / "spatial_brownian_timeseries.png")
    if save_frames:
        paths = save_spatial_frames(model.frames, model.grid_size, SPATIAL_FRAMES_DIR)
        logger.info("saved %d spatial frames", len(paths))
    summary = compare_isolation_effect(SPATIAL_CONFIG)
    lines = [f"final counts: S={hist['S'][-1]:.0f}, E={hist['E'][-1]:.0f}, "
             f"I={hist['I'][-1]:.0f}, R={hist['R'][-1]:.0f}"]
    for label, values in summary.items():
        lines.append(
            f"{label}: mean peak I={values['mean_peak_infected']:.1f}, "
            f"mean total infected={values['mean_total_infected']:.1f}, "
            f"mean peak isolated={values['mean_peak_isolated']:.1f}"
        )
    report.append(("Spatial Brownian model", lines))


def run_evaluation(report):
    """Sensitivity analysis and latent-period comparison (PRD 2.5)."""
    df = run_sensitivity_analysis()
    df.to_csv(RESULTS_DIR / "sensitivity_analysis.csv", index=False)
    indices = compute_sensitivity_indices(df)
    write_sensitivity_summary(indices, RESULTS_DIR / "sensitivity_analysis_summary.txt")
    report.append(("Sensitivity analysis", [
        f"{r['model']} {r['parameter']} -> {r['outcome']}: index={r['sensitivity_index']:+.4f}"
        for _, r in indices.iterrows()
    ]))

    latent = latent_period_comparison()
    write_latent_comparison(latent, RESULTS_DIR / "latent_period_comparison.txt")
    report.append(("Latent-period infectiousness", [
        f"{r['scenario']}: peak I={r['peak_infected']:.1f}, final size={r['final_size']:.1f}"
        for _, r in latent.iterrows()
    ]))


def run_consistency_checks(report):
    """Result-consistency checks (PRD 2.6)."""
    lines = []
    sir = SIRModel(SIR_CONFIG).run_simulation()
    lines += [f"SIR: {i}" for i in check_model_consistency(sir, SIR_CONFIG["N"], ("S", "I", "R"))]
    seir = SEIRModel(SEIR_CONFIG).run_simulation()
    lines += [f"SEIR: {i}" for i in check_model_consistency(seir, SEIR_CONFIG["N"], ("S", "E", "I", "R"))]
    iso = IsolationSEIRModel(ISOLATION_SEIR_CONFIG).solve_ode()
    lines += [f"Isolation SEIR: {i}" for i in check_model_consistency(
        iso, ISOLATION_SEIR_CONFIG["N"], ("S", "E", "I", "R", "Sq", "Eq", "H"))]
    if not lines:
        lines = ["all result consistency checks passed"]
    report.append(("Result consistency checks", lines))


def _run_stage(name, func, report, *args):
    """Run one stage, logging and recording failures without aborting the program."""
    logger.info("stage: %s", name)
    try:
        return func(report, *args)
    except Exception as exc:
        logger.exception("stage %s failed", name)
        report.append((f"{name} (FAILED)", [str(exc)]))
        return None


def main(argv=None):
    """Run the whole project.  Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic modelling")
    parser.add_argument("--skip-frames", action="store_true", help="do not write spatial animation frames")
    parser.add_argument("--skip-real-data", action="store_true", help="skip Excel-based real-data modelling")
    args = parser.parse_args(argv)

    setup_logging(logging.INFO)
    ensure_directories([IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR])
    config_path = save_config_json()
    logger.info("configuration saved to %s", config_path)

    report = [("Configuration", [f"parameter file: {config_path}"])]
    _run_stage("Basic models", run_basic_models, report)
    if not args.skip_real_data:
        _run_stage("Real data modelling", run_real_data, report)
    else:
        report.append(("Real data modelling", ["skipped by command-line option"]))
    _run_stage("Isolation SEIR model", run_isolation, report)
    _run_stage("Spatial Brownian model", run_spatial, report, not args.skip_frames)
    _run_stage("Model evaluation", run_evaluation, report)
    _run_stage("Consistency checks", run_consistency_checks, report)

    write_text_report(REPORTS_DIR / "analysis_summary.txt", report)
    logger.info("analysis summary written to %s", REPORTS_DIR / "analysis_summary.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
