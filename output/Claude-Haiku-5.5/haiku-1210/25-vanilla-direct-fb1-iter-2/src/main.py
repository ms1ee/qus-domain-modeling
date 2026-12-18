"""Main entry point: runs all models, the real-data analysis, evaluation and reporting.

Usage (from the project root):  python src/main.py
"""

import json
import logging
import sys
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import (  # noqa: E402
    CONFIG_FILE,
    FRAMES_DIR,
    IMAGES_DIR,
    LATENT_DAYS_FOR_E,
    POPULATION_HUBEI,
    PROCESSED_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_directories,
    resolve_parameters,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    latent_period_comparison,
    run_sensitivity_analysis,
    summarize_isolation,
    write_analysis_summary,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    fit_seir,
    fit_si,
    fit_sir,
    write_parameter_report,
)
from visualization import (  # noqa: E402
    plot_fit,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")

INVALID_SIR_CASES = [
    ("negative beta", {"beta": -0.05}),
    ("gamma = 0", {"gamma": 0.0}),
    ("out-of-range gamma", {"gamma": 250.0}),
    ("abnormal initial conditions", {"S0": 9000}),
    ("negative initial infected", {"I0": -1, "S0": 10000}),
    ("incorrect time parameter", {"days": 0}),
    ("time step too large", {"dt": 2.0}),
    ("abnormal population", {"N": 0, "S0": 0, "I0": 0}),
]


def setup_logging():
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def run_si(params, summary):
    """Run the SI model and save its plot."""
    result = SIModel(params["SI"]).run_simulation()
    plot_si(result, IMAGES_DIR / "SI_model_result.png")
    summary.append(("SI model", [
        f"N = {params['SI']['N']}, beta = {params['SI']['beta']}, r = {params['SI']['r']}",
        f"Final susceptible S({result['S'].size - 1}) = {result['S'][-1]:.2f}",
        f"Final infected I({result['I'].size - 1}) = {result['I'][-1]:.2f}",
    ]))


def run_sir(params, summary):
    """Run the SIR model, save its plots and report R0."""
    model = SIRModel(params["SIR"])
    result = model.run_simulation()
    plot_sir(result, IMAGES_DIR / "SIR_model_result.png")
    r0 = model.basic_reproduction_number()
    summary.append(("SIR model", [
        f"beta = {model.beta}, gamma = {model.gamma}, R0 = beta/gamma = {r0:.3f}",
        f"Peak infected = {result['I'].max():.2f} at day {int(np.argmax(result['I']))}",
        f"Final recovered = {result['R'][-1]:.2f}",
    ]))


def run_validation_demo(params, summary):
    """Show that invalid SIR configurations are rejected with clear messages."""
    lines = []
    for label, override in INVALID_SIR_CASES:
        cfg = dict(params["SIR"], **override)
        try:
            SIRModel(cfg)
            lines.append(f"NOT detected: {label}")
        except ValueError as exc:
            lines.append(f"detected [{label}]: {exc}")
    summary.append(("Parameter validation checks", lines))


def run_seir(params, summary):
    """Run the SEIR model, save its plot and a text summary."""
    model = SEIRModel(params["SEIR"])
    result = model.run_simulation()
    plot_seir(result, IMAGES_DIR / "SEIR_model_result.png")
    peak_idx = int(np.argmax(result["I"]))
    lines = [
        f"N = {model.N:.0f}, beta = {model.beta}, sigma = {model.sigma}, "
        f"gamma = {model.gamma}, r = {model.r}",
        f"R0 (basic) = {result['R0_basic']:.4f}",
        f"Peak infected = {result['I'][peak_idx]:.2f} at day {peak_idx}",
        f"Final recovered = {result['R'][-1]:.2f}",
    ]
    (PROCESSED_DIR / "seir_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary.append(("SEIR model", lines))
    return result


def run_real_data(params, summary):
    """Load, match, clean and fit the Hubei COVID-19 data; returns the observation dict."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.warning("real data not available at %s; skipping data analysis", RAW_DATA_FILE)
        summary.append(("Real data", [f"data file not available: {RAW_DATA_FILE}"]))
        return None
    processor.clean_data_frame()
    issues = processor.check_integrity()
    processor.save_match_log(RESULTS_DIR / "column_matching_log.txt")
    series = processor.build_daily_series(POPULATION_HUBEI, LATENT_DAYS_FOR_E)
    processor.save_processed_series(series, PROCESSED_DIR)
    series.to_csv(PROCESSED_DIR / "daily_compartments.csv", index=False)

    clean = processor.clean_data
    t = np.arange(len(clean), dtype=float)
    cumulative = clean["cumulative_confirmed"].to_numpy(dtype=float)
    infected = series["I"].to_numpy(dtype=float)
    removed = series["R"].to_numpy(dtype=float)
    N = POPULATION_HUBEI

    fits = [fit_si(t, cumulative, N), fit_sir(t, infected, removed, N),
            fit_seir(t, infected, removed, N)]
    write_parameter_report(fits, RESULTS_DIR / "parameter_estimation.txt")

    observed = {"cumulative_confirmed": cumulative, "I": infected, "R": removed}
    compare_models(observed, fits, RESULTS_DIR / "model_comparison.txt")
    plot_fit(t, observed, fits, IMAGES_DIR / "real_data_fit.png")

    lines = [f"column mapping accuracy = {processor.mapping_accuracy:.0%}",
             f"mapping: {processor.column_mapping}",
             f"integrity issues: {len(issues)}"]
    for fit in fits:
        params_text = ", ".join(f"{k}={v:.4g}" for k, v in fit["parameters"].items())
        lines.append(f"{fit['model']}: {params_text}; RMSE = {fit['rmse']:.2f}")
    summary.append(("Real data modelling (Hubei COVID-19)", lines))
    return fits, observed, t


def run_isolation(params, summary):
    """Compare the seven-state isolation model with and without isolation measures."""
    iso_cfg = dict(params["isolation_SEIR"])
    base_cfg = dict(iso_cfg, q=0.0, alpha=0.0)
    isolated = IsolationSEIRModel(iso_cfg)
    iso_res = isolated.solve_ode()
    baseline = IsolationSEIRModel(base_cfg)
    base_res = baseline.solve_ode()
    plot_isolation_comparison(base_res, iso_res, IMAGES_DIR / "isolation_comparison.png")
    effect = summarize_isolation(base_res, iso_res, isolated.N)
    summary.append(("Isolation mechanism (seven-state SEIR)", [
        f"Peak infectious without isolation = {effect['baseline_peak']:.2f}",
        f"Peak infectious with isolation    = {effect['isolated_peak']:.2f} "
        f"(reduction {effect['peak_reduction']:.2%})",
        f"Total infections without isolation = {effect['baseline_total']:.2f}",
        f"Total infections with isolation    = {effect['isolated_total']:.2f} "
        f"(averted {effect['infections_averted']:.2f})",
    ]))


def run_spatial(params, summary):
    """Run the spatial Brownian model with and without isolation; save figures and frames."""
    cfg = dict(params["spatial_brownian"])
    iso_model = SpatialBrownianModel(cfg)
    iso_res = iso_model.run_simulation(snapshot_interval=10)
    base_model = SpatialBrownianModel(dict(cfg, v1=0.0, v2=0.0))
    base_res = base_model.run_simulation()
    plot_spatial_timeseries(iso_res, IMAGES_DIR / "spatial_brownian_timeseries.png",
                            baseline=base_res)
    frames = save_spatial_frames(iso_res["snapshots"], iso_model.grid_size, FRAMES_DIR)
    peak_iso = float(iso_res["I"].max())
    peak_base = float(base_res["I"].max())
    reduction = (peak_base - peak_iso) / peak_base if peak_base > 0 else 0.0
    summary.append(("Spatial Brownian model", [
        f"individuals = {iso_model.num_individuals}, grid = {iso_model.grid_size}x"
        f"{iso_model.grid_size}, sigma = {iso_model.sigma}, beta = {iso_model.beta}",
        f"Peak infectious with isolation    = {peak_iso:.1f}",
        f"Peak infectious without isolation = {peak_base:.1f} (isolation reduction {reduction:.2%})",
        f"Final recovered with isolation    = {iso_res['R'][-1]:.0f}",
        f"Spatial frames saved             = {len(frames)}",
    ]))


def run_evaluation(params, summary):
    """Sensitivity analysis and latent-period comparison."""
    table = run_sensitivity_analysis(params["SIR"], params["SEIR"])
    write_sensitivity_outputs(table, RESULTS_DIR / "sensitivity_analysis.csv",
                              RESULTS_DIR / "sensitivity_analysis_summary.txt")
    rows = latent_period_comparison(params["SEIR"], RESULTS_DIR / "latent_period_comparison.txt")
    summary.append(("Sensitivity analysis", [
        "Full results in results/sensitivity_analysis.csv",
        f"Parameters varied: {', '.join(sorted(set(table['parameter'])))}",
    ]))
    summary.append(("Latent-period infectiousness", [
        f"peak infected with c={row['latent_infectiousness']:.1f}: {row['peak_infected']:.2f}"
        for row in rows
    ]))


def run_step(name, func, *args):
    """Run one pipeline step, logging any failure without aborting the remaining steps."""
    try:
        return func(*args)
    except Exception:  # noqa: BLE001 - report and continue with other steps
        logger.exception("step '%s' failed", name)
        return None


def main():
    """Run the whole program and write all outputs."""
    setup_logging()
    ensure_directories()
    if not CONFIG_FILE.exists():
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    params = resolve_parameters(CONFIG_FILE)
    logger.info("parameters loaded from %s", CONFIG_FILE)
    summary = []

    run_step("SI", run_si, params, summary)
    run_step("SIR", run_sir, params, summary)
    run_step("validation", run_validation_demo, params, summary)
    run_step("SEIR", run_seir, params, summary)
    real = run_step("real data", run_real_data, params, summary)
    run_step("isolation", run_isolation, params, summary)
    run_step("spatial", run_spatial, params, summary)
    run_step("evaluation", run_evaluation, params, summary)

    if real is not None:
        fits = real[0]
        lines = [f"{fit['model']}: " + ", ".join(
            f"{k}={v:.4g}" for k, v in fit["parameters"].items()) for fit in fits]
        summary.insert(0, ("Prediction accuracy and fit", [
            f"RMSE: " + "; ".join(f"{fit['model']}={fit['rmse']:.2f}" for fit in fits),
            f"MAE: " + "; ".join(f"{fit['model']}={fit['mae']:.2f}" for fit in fits),
        ] + lines))

    write_analysis_summary(summary, REPORTS_DIR / "analysis_summary.txt")
    logger.info("analysis summary written to %s", REPORTS_DIR / "analysis_summary.txt")
    logger.info("run complete; outputs in %s", IMAGES_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
