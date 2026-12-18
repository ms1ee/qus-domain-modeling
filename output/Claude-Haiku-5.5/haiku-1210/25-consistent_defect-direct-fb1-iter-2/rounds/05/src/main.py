"""Main entry point: runs every model, the data pipeline, the spatial study and the reports.

Usage:
    python src/main.py [--config overrides.json] [--skip-real-data] [--skip-spatial]

The optional JSON file may override defaults per model section:
    {"si": {...}, "sir": {...}, "seir": {...}, "isolation": {...}, "spatial": {...}}
"""

import argparse
import logging
import os
import warnings

import numpy as np

from config import (
    EPIDEMIC_DATA_PATH,
    HUBEI_POPULATION,
    IMAGES_DIR,
    INCUBATION_DAYS,
    OUTPUT_DATA_DIR,
    RAW_CSV_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SIR_CONFIG,
    SPATIAL_FRAMES_DIR,
    default_configs,
    load_json_config,
    save_json_config,
)
from data_processing import DataProcessor
from evaluation import (
    DEFAULT_ISOLATION_SCENARIOS,
    compare_isolation_strategies,
    compare_predictions,
    latent_period_comparison,
    sensitivity_analysis,
    write_isolation_comparison,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (
    ParameterEstimator,
    simulate_seir,
    simulate_si,
    simulate_sir,
    write_parameter_estimation,
)
from report import write_analysis_summary
from utils import ensure_output_dirs, setup_logging, write_text
from validation import check_result_consistency, log_issues
from visualization import (
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frame,
)

logger = logging.getLogger("main")


def _peak(series, time):
    """Return (peak value, day of peak) of a series."""
    index = int(np.argmax(series))
    return float(series[index]), float(time[index])


def run_si_model(configs, sections):
    """Run the SI model (200 days) and save SI_model_result.png."""
    model = SIModel(configs["si"])
    result = model.run_simulation()
    log_issues("SI", check_result_consistency(result, model.N))
    plot_si(result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    sections["fit"].append(f"SI model: final infectious count {result['I'][-1]:.2f} "
                           f"of N={model.N:g} after {model.days} days.")
    return result


def run_sir_model(configs, sections):
    """Run the SIR model, report R0 and save SIR_model_result.png."""
    model = SIRModel(configs["sir"])
    result = model.run_simulation()
    log_issues("SIR", check_result_consistency(result, model.N))
    plot_sir(result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    peak_value, peak_day = _peak(result["I"], result["time"])
    line = (f"SIR model: R0 = beta/gamma = {model.basic_reproduction_number:.3f}; "
            f"peak infectious {peak_value:.1f} on day {peak_day:.0f}; "
            f"final susceptible fraction {result['S'][-1] / model.N:.4f}.")
    sections["fit"].append(line)
    logger.info(line)
    return result


def demonstrate_sir_edge_cases(sections):
    """Exercise the SIR parameter-validation mechanism with anomalous inputs."""
    cases = [
        ("gamma = 0 (recovery disabled)", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
        ("out-of-range recovery rate", {"gamma": 1.5}),
        ("incorrect time step", {"dt": 0.0}),
        ("abnormal population", {"N": -10}),
        ("abnormal initial conditions", {"S0": 9000}),
    ]
    for label, change in cases:
        cfg = dict(SIR_CONFIG)
        cfg.update(change)
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                model = SIRModel(cfg)
                model.run_simulation()
            outcome = "accepted, simulation completed without division errors"
            if caught:
                outcome += f" (warning: {caught[0].message})"
        except ValueError as exc:
            outcome = f"rejected: {exc}"
        line = f"SIR edge case [{label}]: {outcome}"
        logger.info(line)
        sections["fit"].append(line)


def run_seir_model(configs, sections):
    """Run the SEIR model (160 days), save its figure and the SEIR summary file."""
    model = SEIRModel(configs["seir"])
    result = model.run_simulation()
    issues = check_result_consistency(result, model.N)
    log_issues("SEIR", issues)
    plot_seir(result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    peak_value, peak_day = _peak(result["I"], result["time"])
    summary = [
        "SEIR model summary (synthetic parameters)",
        f"Population N: {model.N:g}",
        f"Basic reproduction number R0 = beta*r/gamma = {model.R0_basic:.4f}",
        f"Peak infectious: {peak_value:.2f} on day {peak_day:.0f}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Consistency issues: {len(issues)}",
    ]
    write_text(os.path.join(OUTPUT_DATA_DIR, "seir_summary.txt"), "\n".join(summary) + "\n")
    sections["fit"].append(f"SEIR model: R0 = {model.R0_basic:.3f}; peak infectious "
                           f"{peak_value:.1f} on day {peak_day:.0f}.")
    return result


def run_isolation_study(configs, sections):
    """Compare the isolation SEIR model with and without isolation measures."""
    baseline_cfg = dict(configs["isolation"])
    baseline_cfg.update({"q": 0.0, "lambda_val": 0.0})
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(configs["isolation"])
    isolated.solve_ode()
    base_res, iso_res = baseline.results(), isolated.results()
    log_issues("isolation baseline", check_result_consistency(base_res, baseline.N))
    log_issues("isolation", check_result_consistency(iso_res, isolated.N))
    plot_isolation_comparison(base_res, iso_res, isolated.N,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    peak_base, _ = _peak(base_res["I"], base_res["time"])
    peak_iso, peak_day = _peak(iso_res["I"], iso_res["time"])
    ever_base = baseline.N - base_res["S"][-1]
    ever_iso = isolated.N - iso_res["S"][-1] - iso_res["Sq"][-1]
    sections["fit"].append(
        f"Isolation effect: peak infectious falls from {peak_base:.1f} to {peak_iso:.1f} "
        f"(day {peak_day:.0f}); cumulative infections {ever_base:.1f} -> {ever_iso:.1f}.")
    return iso_res


def run_real_data_pipeline(sections):
    """Load the Hubei data, derive S/E/I/R, fit SI/SIR/SEIR and compare predictions."""
    if not os.path.isfile(EPIDEMIC_DATA_PATH):
        raise FileNotFoundError(f"real data file not found: {EPIDEMIC_DATA_PATH}")
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_DATA_PATH):
        raise RuntimeError("real data could not be loaded; see the match log")
    sections["fit"].extend(f"Data matching: {line}" for line in processor.match_log)
    sections["fit"].extend(f"Data integrity: {line}" for line in processor.integrity_report)
    processor.save_raw_csv(RAW_CSV_PATH)
    processor.compute_seir_series(HUBEI_POPULATION, INCUBATION_DAYS)
    processor.write_standard_files(OUTPUT_DATA_DIR)
    observed = processor.observed_arrays()
    i_obs, r_obs, e_obs = observed["I"], observed["R"], observed["E"]
    days = len(i_obs) - 1
    i0 = max(i_obs[0], 1.0)
    r0 = max(r_obs[0], 0.0)
    e0 = max(e_obs[0], 0.0)

    fits = {}
    estimator_ls = ParameterEstimator(HUBEI_POPULATION, method="least_squares")
    estimator_nm = ParameterEstimator(HUBEI_POPULATION, method="nelder-mead")
    fits["SI"] = estimator_ls.fit_si(i_obs)
    fits["SIR"] = estimator_ls.fit_sir(i_obs, r_obs)
    fits["SEIR"] = estimator_ls.fit_seir(e_obs, i_obs, r_obs)
    fits["SIR (Nelder-Mead)"] = estimator_nm.fit_sir(i_obs, r_obs)
    fits["SEIR (Nelder-Mead)"] = estimator_nm.fit_seir(e_obs, i_obs, r_obs)
    write_parameter_estimation(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                               fits, HUBEI_POPULATION)

    p = fits["SI"]["parameters"]["beta_eff"]
    si_pred = simulate_si(p, HUBEI_POPULATION, i0, days)
    p = fits["SIR"]["parameters"]
    sir_pred = simulate_sir(p["beta"], p["gamma"], HUBEI_POPULATION, i0, r0, days)
    p = fits["SEIR"]["parameters"]
    seir_pred = simulate_seir(p["beta_eff"], p["sigma"], p["gamma"], HUBEI_POPULATION,
                              e0, i0, r0, days)
    predictions = {
        "SI": {"I": si_pred[:, 1]},
        "SIR": {"I": sir_pred[:, 1], "R": sir_pred[:, 2]},
        "SEIR": {"I": seir_pred[:, 2], "R": seir_pred[:, 3]},
    }
    observed_map = {"I": i_obs, "R": r_obs}
    rows = compare_predictions(observed_map, predictions)
    write_model_comparison(os.path.join(RESULTS_DIR, "model_comparison.txt"), rows)
    plot_real_data_fit(None, i_obs, {name: pred["I"] for name, pred in predictions.items()},
                       os.path.join(IMAGES_DIR, "real_data_fit.png"))

    for name, fit in fits.items():
        sections["estimation"].append(
            f"{name}: " + ", ".join(f"{k}={v:.5g}" for k, v in fit["parameters"].items())
            + (f", R0={fit['R0']:.3f}" if "R0" in fit and np.isfinite(fit["R0"]) else "")
            + f", RMSE={fit['rmse']:.2f}, success={fit['success']}")
    for row in rows:
        sections["accuracy"].append(
            f"{row['model']} [{row['variable']}]: MSE={row['MSE']:.4g}, MAE={row['MAE']:.4g}")
    best = {}
    for row in rows:
        if row["variable"] not in best or row["MSE"] < best[row["variable"]]["MSE"]:
            best[row["variable"]] = row
    for variable, row in best.items():
        sections["comparison"].append(
            f"Best model for {variable} (lowest MSE): {row['model']}")
    sections["fit"].append(
        f"Real-data fit: SIR R0={fits['SIR']['R0']:.3f}, SEIR R0={fits['SEIR']['R0']:.3f}.")
    return fits


def run_spatial_study(configs, sections):
    """Run the spatial Brownian model, save frames, the time series and strategy comparison."""
    cfg = configs["spatial"]
    model = SpatialBrownianModel(cfg)
    interval = 5

    def frame_callback(step, current):
        if step % interval == 0:
            save_spatial_frame(current, step, SPATIAL_FRAMES_DIR)

    result = model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(result, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    attack = (model.num_individuals - result["S"][-1]) / model.num_individuals
    sections["fit"].append(
        f"Spatial Brownian model: peak infectious {result['I'].max():.0f}, "
        f"final attack rate {attack:.4f}, max isolated {result['isolated'].max():.0f}.")
    rows = compare_isolation_strategies(cfg, DEFAULT_ISOLATION_SCENARIOS, replicates=2)
    write_isolation_comparison(os.path.join(RESULTS_DIR, "isolation_strategy_comparison.txt"),
                               rows)
    for row in rows:
        sections["comparison"].append(
            f"Isolation strategy {row['scenario']}: attack rate "
            f"{row['attack_rate_mean']:.4f} +/- {row['attack_rate_std']:.4f}")
    return result


def run_sensitivity(configs, sections):
    """Run SEIR sensitivity analysis and write CSV and summary files."""
    rows, summary = sensitivity_analysis(configs["seir"], rel_change=0.2)
    write_sensitivity_csv(os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"), rows)
    write_sensitivity_summary(os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"),
                              summary, 0.2)
    for name, elasticity in summary:
        sections["sensitivity"].append(
            f"{name}: elasticity(total infected)={elasticity['total_infected']:.4f}, "
            f"elasticity(peak)={elasticity['peak_infected']:.4f}")
    return rows


def run_latent_study(configs, sections):
    """Compare SEIR models with and without infectiousness during incubation."""
    rows = latent_period_comparison(configs["seir"])
    write_latent_comparison(os.path.join(RESULTS_DIR, "latent_period_comparison.txt"), rows)
    for row in rows:
        sections["sensitivity"].append(
            f"latent_infectivity={row['latent_infectivity']:g}: total infected "
            f"{row['total_infected']:.1f}, peak {row['peak_infected']:.1f}")
    return rows


def write_report(sections):
    """Write output/reports/analysis_summary.txt from the collected sections."""
    def body(key, fallback):
        return sections.get(key) or [fallback]

    content = [
        ("1. Model fit assessment", body("fit", "No model fit information available.")),
        ("2. Parameter estimation results",
         body("estimation", "Real-data estimation not available (data file missing or failed).")),
        ("3. Prediction accuracy analysis",
         body("accuracy", "Prediction accuracy not computed.")),
        ("4. Sensitivity analysis results", body("sensitivity", "Not computed.")),
        ("5. Model comparison conclusions", body("comparison", "Not computed.")),
        ("Errors and warnings", body("errors", "None.")),
    ]
    return write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"), content)


def _guard(label, func, *args):
    """Run a pipeline step; on failure log the error and continue with the next step."""
    try:
        return func(*args)
    except Exception as exc:  # keep the remaining pipeline running
        logger.exception("step '%s' failed", label)
        args[-1]["errors"].append(f"{label} failed: {exc}") if isinstance(args[-1], dict) else None
        return None


def main(argv=None):
    """Program entry point. Returns 0 on completion."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic study")
    parser.add_argument("--config", default=None,
                        help="JSON file overriding default parameters per model section")
    parser.add_argument("--skip-real-data", action="store_true",
                        help="skip the Hubei data pipeline")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    args = parser.parse_args(argv)

    setup_logging()
    ensure_output_dirs()
    configs = default_configs()
    if args.config:
        overrides = load_json_config(args.config)
        for key, value in overrides.items():
            if key in configs and isinstance(value, dict):
                configs[key].update(value)
            else:
                logger.warning("ignoring unknown configuration section '%s'", key)
    save_json_config(os.path.join(OUTPUT_DATA_DIR, "run_config.json"), configs)

    sections = {"fit": [], "estimation": [], "accuracy": [], "sensitivity": [],
                "comparison": [], "errors": []}

    _guard("SI model", run_si_model, configs, sections)
    _guard("SIR model", run_sir_model, configs, sections)
    _guard("SIR edge cases", demonstrate_sir_edge_cases, sections)
    _guard("SEIR model", run_seir_model, configs, sections)
    _guard("isolation SEIR", run_isolation_study, configs, sections)
    if args.skip_real_data:
        sections["estimation"].append("Real-data pipeline skipped by user request.")
    else:
        _guard("real data pipeline", run_real_data_pipeline, sections)
    if args.skip_spatial:
        sections["fit"].append("Spatial study skipped by user request.")
    else:
        _guard("spatial study", run_spatial_study, configs, sections)
    _guard("sensitivity analysis", run_sensitivity, configs, sections)
    _guard("latent period study", run_latent_study, configs, sections)
    _guard("report", write_report, sections)
    logger.info("Done. Outputs written under the output/ directory.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
