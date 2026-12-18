"""Main entry point.

Runs the classic SI/SIR/SEIR models, the Hubei data pipeline with parameter
estimation and model comparison, the isolation SEIR study, the spatial
Brownian study, the sensitivity and latent-period analyses, and writes the
analysis report. Usage:  python src/main.py
"""

import logging
import os
import sys

import numpy as np

from config import (CONFIG_PATH, FRAME_DIR, IMAGE_DIR, PROCESSED_DIR,
                    RAW_DATA_PATH, REPORT_DIR, RESULT_DIR,
                    ensure_output_directories, load_config)
from data_processing import DataProcessor
from evaluation import (compare_latent_period, compare_models,
                        compare_spatial_strategies, run_sensitivity_analysis)
from io_utils import write_lines
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import DEFAULT_STRATEGIES, set_random_seed
from parameter_estimation import (ParameterEstimator, simulate_sir,
                                  write_parameter_report)
from plotting import (plot_data_fit, plot_isolation_comparison, plot_seir,
                      plot_si, plot_sir, plot_spatial_timeseries,
                      save_spatial_frames)
from report import write_analysis_summary
from validation import (check_dataset_integrity, check_result_consistency,
                        clean_series)

logger = logging.getLogger("epidemic")


def write_seir_summary(out, model, path):
    """Write a short text summary of the SEIR run."""
    peak_idx = int(np.argmax(out["I"]))
    lines = [
        "SEIR MODEL SUMMARY",
        f"N = {model.N}",
        f"beta = {model.beta}",
        f"sigma = {model.sigma}",
        f"gamma = {model.gamma}",
        f"days = {model.simulation_days}",
        f"latent_infectious = {model.latent_infectious}",
        f"basic reproduction number R0 = beta/gamma = {out['R0_basic']:.4f}",
        f"peak infectious = {out['I'][peak_idx]:.2f} on day {peak_idx}",
        f"final susceptible = {out['S'][-1]:.2f}",
        f"final recovered = {out['R'][-1]:.2f}",
    ]
    write_lines(path, lines)


def run_classic_models(cfg, ctx):
    """Run SI, SIR and SEIR models and produce their figures."""
    si_model = SIModel(cfg["si"])
    si_out = si_model.run_simulation()
    _warn_issues(check_result_consistency(si_out, si_model.N), "SI")
    plot_si(si_model.time_axis(), si_out,
            os.path.join(IMAGE_DIR, "SI_model_result.png"))

    sir_model = SIRModel(cfg["sir"])
    sir_out = sir_model.run_simulation()
    _warn_issues(check_result_consistency(sir_out, sir_model.N), "SIR")
    plot_sir(sir_model.time_axis(), sir_out,
             sir_model.basic_reproduction_number,
             os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %.4f",
                sir_model.basic_reproduction_number)

    seir_model = SEIRModel(cfg["seir"])
    seir_out = seir_model.run_simulation()
    _warn_issues(check_result_consistency(seir_out, seir_model.N), "SEIR")
    plot_seir(seir_out["time"], seir_out,
              os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    write_seir_summary(seir_out, seir_model,
                       os.path.join(PROCESSED_DIR, "seir_summary.txt"))

    ctx["sir_r0"] = sir_model.basic_reproduction_number
    ctx["seir_peak"] = float(np.max(seir_out["I"]))
    ctx["seir_final"] = float(seir_out["R"][-1] / seir_model.N)


def _warn_issues(issues, label):
    for issue in issues:
        logger.warning("%s consistency check: %s", label, issue)


def run_data_analysis(cfg, ctx):
    """Load the Hubei data, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("Data unavailable at %s; data-driven steps skipped",
                     RAW_DATA_PATH)
        ctx["data_loaded"] = False
        return
    ctx["data_loaded"] = True
    for issue in check_dataset_integrity(processor.raw_data):
        logger.warning("Data integrity issue: %s", issue)

    est = cfg["estimation"]
    population = float(est["population"])
    processor.compute_daily_states(population)
    processor.save_processed_data(PROCESSED_DIR)
    series = processor.get_series()
    obs_i = clean_series(series["I"])
    obs_r = clean_series(series["R"])
    obs_c = obs_i + obs_r
    n = obs_i.size
    ctx["data_days"] = n
    ctx["population"] = population

    estimator = ParameterEstimator(est["method"], est["max_iterations"],
                                   est["convergence_tolerance"])
    outcomes = []
    try:
        outcomes.append(estimator.fit_si(obs_c, population, cfg["si"]["r"]))
    except (ValueError, RuntimeError) as exc:
        logger.error("SI fit failed: %s", exc)
    try:
        outcomes.append(estimator.fit_sir(obs_i, obs_r, population))
    except (ValueError, RuntimeError) as exc:
        logger.error("SIR fit failed: %s", exc)
    try:
        outcomes.append(estimator.fit_seir(obs_i, obs_r, population))
    except (ValueError, RuntimeError) as exc:
        logger.error("SEIR fit failed: %s", exc)

    write_parameter_report(
        outcomes, os.path.join(RESULT_DIR, "parameter_estimation.txt"),
        metadata={
            "data source": RAW_DATA_PATH,
            "population N": population,
            "days": n,
            "estimation method": est["method"],
        })
    ctx["fits"] = outcomes

    try:
        comparison = compare_models(
            obs_i, obs_r, population, estimator, est["train_fraction"],
            cfg["si"]["r"], os.path.join(RESULT_DIR, "model_comparison.txt"))
        ctx["comparison"] = comparison
    except (ValueError, RuntimeError) as exc:
        logger.error("Model comparison failed: %s", exc)

    predictions = {}
    fits = {outcome.model_name: outcome for outcome in outcomes}
    if "SI" in fits:
        predictions["SI"] = simulate_sir_free_si(fits["SI"], population,
                                                 cfg["si"]["r"], obs_c[0], n - 1)
    if "SIR" in fits:
        pi_, pr_ = simulate_sir(fits["SIR"].parameters(), population,
                                obs_i[0], obs_r[0], n - 1)
        predictions["SIR"] = pi_ + pr_
    if "SEIR" in fits:
        from parameter_estimation import simulate_seir
        qi_, qr_ = simulate_seir(fits["SEIR"].parameters(), population,
                                 obs_i[0], obs_r[0], n - 1)
        predictions["SEIR"] = qi_ + qr_
    plot_data_fit(np.arange(n), obs_c, predictions,
                  os.path.join(IMAGE_DIR, "data_fit_comparison.png"))


def simulate_sir_free_si(outcome, population, contact_rate, initial, days):
    """Predict cumulative infections with a fitted SI outcome."""
    from parameter_estimation import simulate_si
    return simulate_si(outcome.parameters(), population, contact_rate,
                       initial, days)


def run_isolation_study(cfg, ctx):
    """Compare the seven-state model with and without isolation measures."""
    base = dict(cfg["isolation_seir"])
    baseline_cfg = dict(base, q=0.0, lambda_val=0.0, alpha=0.0,
                        deltaH=0.0, deltaI=0.0, gammaI=base["gamma"])
    runs = {}
    for label, config in (("before", baseline_cfg), ("after", base)):
        model = IsolationSEIRModel(config)
        model.solve_ode()
        runs[label] = {key: getattr(model, key) for key in
                       ("S", "E", "I", "Sq", "Eq", "H", "R")}
        runs[label]["time"] = model.time
        runs[label]["N"] = model.N
    plot_isolation_comparison(runs["before"]["time"], runs["before"],
                              runs["after"], os.path.join(IMAGE_DIR,
                                                          "isolation_comparison.png"))
    before, after = runs["before"], runs["after"]
    ctx["isolation"] = {
        "before_peak": float(np.max(before["I"])),
        "after_peak": float(np.max(after["I"])),
        "before_total": float(before["N"] - before["S"][-1] - before["Sq"][-1]),
        "after_total": float(after["N"] - after["S"][-1] - after["Sq"][-1]),
    }


def run_spatial_study(cfg, ctx):
    """Run the spatial Brownian model under each isolation strategy."""
    spatial_cfg = cfg["spatial"]
    results = compare_spatial_strategies(
        spatial_cfg, DEFAULT_STRATEGIES, int(cfg["random_seed"]),
        os.path.join(RESULT_DIR, "spatial_isolation_strategies.txt"))
    time = next(iter(results.values()))["result"]["time"]
    plot_spatial_timeseries(time,
                            {name: entry["result"] for name, entry in results.items()},
                            os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))
    combined = results[DEFAULT_STRATEGIES[-1].name]["result"]
    save_spatial_frames(combined["snapshots"], spatial_cfg["frame_interval"],
                        spatial_cfg["grid_size"], FRAME_DIR)
    ctx["spatial"] = {
        name: {k: v for k, v in entry.items() if k != "result"}
        for name, entry in results.items()
    }


def run_sensitivity(cfg, ctx):
    """Sensitivity of the SEIR peak to its key parameters."""
    ctx["sensitivity"] = run_sensitivity_analysis(
        cfg["seir"], cfg["sensitivity"]["perturbation_percent"],
        os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"))


def run_latent(cfg, ctx):
    """Compare SEIR models with and without latent-period infectiousness."""
    ctx["latent"] = compare_latent_period(
        cfg["seir"], os.path.join(RESULT_DIR, "latent_period_comparison.txt"))


def write_report_step(cfg, ctx):
    """Write output/reports/analysis_summary.txt."""
    write_analysis_summary(os.path.join(REPORT_DIR, "analysis_summary.txt"), ctx)


def main():
    """Run the complete program. Returns 0 on success, 1 otherwise."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        ensure_output_directories()
        cfg = load_config(CONFIG_PATH)
    except (OSError, ValueError) as exc:
        logger.error("Initialisation failed: %s", exc)
        return 1

    seed = int(cfg["random_seed"])
    np.random.seed(seed)
    set_random_seed(seed)

    ctx = {}
    steps = [
        ("classic models", run_classic_models),
        ("data pipeline and estimation", run_data_analysis),
        ("isolation SEIR study", run_isolation_study),
        ("spatial Brownian study", run_spatial_study),
        ("sensitivity analysis", run_sensitivity),
        ("latent period comparison", run_latent),
        ("analysis report", write_report_step),
    ]
    failures = []
    for name, step in steps:
        logger.info("== %s ==", name)
        try:
            step(cfg, ctx)
        except Exception as exc:  # keep the other modules running
            logger.exception("Step '%s' failed: %s", name, exc)
            failures.append(name)

    if failures:
        logger.error("Completed with failures in: %s", ", ".join(failures))
        return 1
    logger.info("All steps completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
