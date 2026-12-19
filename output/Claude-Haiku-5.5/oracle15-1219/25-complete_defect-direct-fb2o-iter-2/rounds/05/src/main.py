"""Main entry point: runs every model, the real-data study, evaluation and reporting.

Usage (from the project root):
    python src/main.py
"""

import logging
import sys

import numpy as np

from config import (CONFIG_FILE, DATA_DIR, DATA_OUT_DIR, IMAGES_DIR, RAW_DATA_FILE,
                    REPORTS_DIR, RESULTS_DIR, SPATIAL_FRAMES_DIR, ensure_directories,
                    load_config, save_config, DEFAULT_CONFIG)
from data_processing import DataProcessor, save_standard_files
from model_evaluation import (compare_predictions, latent_period_comparison,
                              sensitivity_analysis, write_latent_comparison,
                              write_model_comparison, write_sensitivity_csv,
                              write_sensitivity_summary)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import (run_isolation_strategies,
                                           summarize_spatial_result)
from numerics import peak_value_and_day
from parameter_estimation import (fit_seir, fit_sir, initial_conditions,
                                  write_parameter_estimation)
from reporting import write_analysis_summary, write_seir_summary
from validation import check_compartment_consistency
from visualization import (plot_isolation_comparison, plot_real_data_fit, plot_si,
                           plot_seir, plot_sir, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("main")


def run_classic_models(cfg, sections):
    """Run the SI, SIR and SEIR models and save their figures."""
    lines = []

    si_result = SIModel(dict(cfg["si"])).run_simulation()
    plot_si(si_result, IMAGES_DIR / "SI_model_result.png")
    lines.append(f"SI: final infectious count {si_result['I'][-1]:.2f} "
                 f"after {len(si_result['time']) - 1} days")

    sir_model = SIRModel(dict(cfg["sir"]))
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, IMAGES_DIR / "SIR_model_result.png")
    peak, day = peak_value_and_day(sir_result["I"])
    lines.append(f"SIR: R0 = beta/gamma = {sir_result['R0_basic']:.3f}")
    lines.append(f"SIR: peak infectious {peak:.2f} on day {day}; "
                 f"final removed {sir_result['R'][-1]:.2f}")

    seir_result = SEIRModel(dict(cfg["seir"])).run_simulation()
    plot_seir(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, DATA_OUT_DIR / "seir_summary.txt")
    peak, day = peak_value_and_day(seir_result["I"])
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.3f}; peak infectious "
                 f"{peak:.2f} on day {day}")
    sections["Classic models"] = lines


def run_real_data(cfg, sections):
    """Load the Hubei data, write standardized files, fit models and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        sections["Real data"] = [f"Could not load {RAW_DATA_FILE}; real-data steps skipped."]
        return

    est = cfg["estimation"]
    population = float(est["population"])
    comp = processor.compute_compartments(population, int(est["incubation_days"]))
    consistent, deviation = check_compartment_consistency(comp, population)
    save_standard_files(comp, [DATA_DIR, DATA_OUT_DIR])

    s_obs = comp["S"].to_numpy(float)
    e_obs = comp["E"].to_numpy(float)
    i_obs = comp["I"].to_numpy(float)
    r_obs = comp["R"].to_numpy(float)
    n_days = len(i_obs)

    sir_fit = fit_sir(i_obs, r_obs, population)
    seir_fit = fit_seir(e_obs, i_obs, r_obs, population)
    write_parameter_estimation(sir_fit, seir_fit, RESULTS_DIR / "parameter_estimation.txt")

    init = initial_conditions(i_obs, r_obs, e_obs)
    i0, r0, e0 = init["I0"], init["R0"], init["E0"]
    sir_pred = SIRModel({
        "N": population, "beta": sir_fit["params"]["beta"],
        "gamma": sir_fit["params"]["gamma"], "S0": population - i0 - r0,
        "I0": i0, "R0": r0, "days": n_days - 1, "dt": 0.1,
    }).run_simulation()
    seir_pred = SEIRModel({
        "N": population, "beta": seir_fit["params"]["beta"],
        "sigma": seir_fit["params"]["sigma"], "gamma": seir_fit["params"]["gamma"],
        "E0": e0, "I0": i0, "R0": r0, "S0": population - e0 - i0 - r0,
        "days": n_days - 1, "dt": 0.1,
    }).run_simulation()

    observed = {"E": e_obs, "I": i_obs, "R": r_obs}
    predictions = {
        "SIR": {"I": sir_pred["I"], "R": sir_pred["R"]},
        "SEIR": {"E": seir_pred["E"], "I": seir_pred["I"], "R": seir_pred["R"]},
    }
    rows = compare_predictions(observed, predictions)
    write_model_comparison(rows, RESULTS_DIR / "model_comparison.txt")
    plot_real_data_fit(np.arange(n_days), observed,
                       {"SIR": sir_pred, "SEIR": seir_pred},
                       IMAGES_DIR / "real_data_fit.png")

    best_name = min(rows, key=lambda r: r["MSE"])["model"] if rows else "n/a"
    sections["Real data"] = [
        f"Days analysed: {n_days}; population N = {population:.0f}",
        f"Compartment totals consistent: {consistent} (max deviation {deviation:.2e})",
        f"SIR fit: beta = {sir_fit['params']['beta']:.4f}, "
        f"gamma = {sir_fit['params']['gamma']:.4f}, R0 = {sir_fit['R0_basic']:.3f}",
        f"SEIR fit: beta = {seir_fit['params']['beta']:.4f}, "
        f"sigma = {seir_fit['params']['sigma']:.4f}, "
        f"gamma = {seir_fit['params']['gamma']:.4f}, R0 = {seir_fit['R0_basic']:.3f}",
    ]
    sections["Model fit assessment"] = [
        f"Lowest prediction MSE on infectious counts: {best_name}",
        "Fit quality is reported in results/model_comparison.txt.",
    ]
    sections["Parameter estimation"] = [
        "Full estimates and standard errors: results/parameter_estimation.txt",
        f"SIR RMSE (I, R): {sir_fit['rmse'][0]:.2f}, {sir_fit['rmse'][1]:.2f}",
        f"SEIR RMSE (E, I, R): {seir_fit['rmse'][0]:.2f}, {seir_fit['rmse'][1]:.2f}, "
        f"{seir_fit['rmse'][2]:.2f}",
    ]
    sections["Prediction accuracy"] = [
        f"{row['model']} {row['variable']}: MSE={row['MSE']:.4g}, MAE={row['MAE']:.4g}"
        for row in rows
    ]


def run_isolation(cfg, sections):
    """Compare the seven-compartment model with and without isolation measures."""
    iso_cfg = dict(cfg["isolation"])
    baseline_cfg = dict(iso_cfg)
    baseline_cfg.update({"q": 0.0, "alpha": 0.0})

    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()

    base_dict = {"S": baseline.S, "I": baseline.I, "N": baseline.N}
    iso_dict = {"S": isolated.S, "I": isolated.I, "N": isolated.N}
    plot_isolation_comparison(baseline.time, base_dict, iso_dict,
                              IMAGES_DIR / "isolation_comparison.png")

    base_peak, base_day = peak_value_and_day(baseline.I)
    iso_peak, iso_day = peak_value_and_day(isolated.I)
    base_total = baseline.N - baseline.S[-1]
    iso_total = isolated.N - isolated.S[-1]
    reduction = (1.0 - iso_total / base_total) * 100.0 if base_total > 0 else float("nan")
    sections["Isolation mechanism"] = [
        f"Without isolation: peak infectious {base_peak:.2f} (day {base_day}), "
        f"cumulative infections {base_total:.2f}",
        f"With isolation: peak infectious {iso_peak:.2f} (day {iso_day}), "
        f"cumulative infections {iso_total:.2f}",
        f"Reduction in cumulative infections: {reduction:.2f}%",
    ]


def run_spatial(cfg, sections):
    """Run the Brownian-motion spatial model for all isolation strategies."""
    spatial_cfg = dict(cfg["spatial"])
    results = run_isolation_strategies(spatial_cfg)
    full = results["full_isolation"]
    save_spatial_frames(full["snapshots"], spatial_cfg["grid_size"], SPATIAL_FRAMES_DIR,
                        step=int(cfg.get("frame_step", 1)))
    plot_spatial_timeseries(results, IMAGES_DIR / "spatial_brownian_timeseries.png")

    population = int(spatial_cfg["num_individuals"])
    lines = []
    for name, result in results.items():
        summary = summarize_spatial_result(result, population)
        lines.append(f"{name}: peak infectious {summary['peak_I']:.0f} on day "
                     f"{summary['peak_day']}, total infected {summary['total_infected']:.0f}")
    base_total = summarize_spatial_result(results["no_isolation"], population)["total_infected"]
    full_total = summarize_spatial_result(full, population)["total_infected"]
    if base_total > 0:
        lines.append(f"Isolation inhibition of total infections (full vs none): "
                     f"{(1 - full_total / base_total) * 100:.2f}%")
    sections["Spatial Brownian model"] = lines


def run_evaluation(cfg, sections):
    """Sensitivity analysis and latent-period infectiousness comparison."""
    seir_cfg = dict(cfg["seir"])
    factors = tuple(cfg["sensitivity"]["factors"])
    rows = sensitivity_analysis(seir_cfg, factors=factors)
    write_sensitivity_csv(rows, RESULTS_DIR / "sensitivity_analysis.csv")
    ranking = write_sensitivity_summary(rows, RESULTS_DIR / "sensitivity_analysis_summary.txt")

    latent_rows = latent_period_comparison(seir_cfg, float(cfg["latent"]["epsilon"]))
    write_latent_comparison(latent_rows, RESULTS_DIR / "latent_period_comparison.txt")

    lines = []
    if ranking:
        lines.append(f"Most sensitive parameter (peak infections): {ranking[0][0]} "
                     f"(elasticity {ranking[0][1]:.3f})")
    lines.append(f"Latent-period infectiousness epsilon = {cfg['latent']['epsilon']}: "
                 f"peak infections {latent_rows[-1]['peak_I']:.1f} vs "
                 f"{latent_rows[0]['peak_I']:.1f} without")
    sections["Sensitivity and latent period"] = lines


def validate_configuration(cfg):
    """Make sure the configuration sections exist before running the stages."""
    for key in DEFAULT_CONFIG:
        if key not in cfg:
            raise ValueError(f"configuration section '{key}' is missing")


def main():
    """Run the complete pipeline and return a process exit code."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_directories()
    if not CONFIG_FILE.exists():
        save_config(DEFAULT_CONFIG, CONFIG_FILE)
    cfg = load_config(CONFIG_FILE)
    validate_configuration(cfg)
    np.random.seed(int(cfg["random_seed"]))

    sections = {}
    stages = (
        ("Classic models", run_classic_models),
        ("Real data", run_real_data),
        ("Isolation mechanism", run_isolation),
        ("Spatial Brownian model", run_spatial),
        ("Sensitivity and latent period", run_evaluation),
    )
    exit_code = 0
    for title, stage in stages:
        try:
            stage(cfg, sections)
        except Exception as exc:  # keep going so that other outputs are still produced
            logger.exception("Stage '%s' failed", title)
            sections.setdefault(title, []).append(f"FAILED: {exc}")
            exit_code = 1

    write_analysis_summary(sections, REPORTS_DIR / "analysis_summary.txt")
    logger.info("Done. Outputs are in the output/ directory.")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
