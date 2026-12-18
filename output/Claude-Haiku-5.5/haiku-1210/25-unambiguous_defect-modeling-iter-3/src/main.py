"""Main entry point of the epidemic modelling project.

Usage (from the project root):
    python src/main.py

Every stage is isolated: a failing stage is logged and the remaining stages still run.
"""

import logging
import os
import sys

import numpy as np

import visualization as viz
from config import (BACKUP_DIR, CONFIG_PATH, FRAME_DIR, IMAGE_DIR, PROCESSED_DIR,
                    RAW_DATA_PATH, REPORT_DIR, RESULTS_DIR, ensure_output_dirs,
                    load_parameters, save_parameters)
from data_processing import DataProcessor, backup_raw_file
from model_evaluation import (compare_latent_infectiousness, compare_model_predictions,
                              run_sensitivity_analysis, summarize_epidemic,
                              write_analysis_summary)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from validation import (check_compartment_consistency, check_parameter_sections,
                        check_raw_integrity)

logger = logging.getLogger("epidemic")


def run_stage(name, func, *args):
    """Run one pipeline stage; log and swallow any exception so the run continues."""
    logger.info("=== %s ===", name)
    try:
        return func(*args)
    except Exception as exc:  # stage-level isolation of failures
        logger.error("Stage '%s' failed: %s", name, exc)
        return None


# ------------------------------------------------------------ classic models
def run_classic_models(params):
    """SI, SIR (with parameter-validation demonstration) and SEIR simulations."""
    si_result = SIModel(params["si"]).run_simulation()
    viz.plot_si(si_result, os.path.join(IMAGE_DIR, "SI_model_result.png"))

    sir_cfg = params["sir"]
    sir_result = SIRModel(sir_cfg).run_simulation()
    viz.plot_sir(sir_result, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    for bad in ({"gamma": 0.0}, {"beta": -0.05}):
        try:
            SIRModel(dict(sir_cfg, **bad)).run_simulation()
            logger.warning("Invalid SIR parameters %s were accepted", bad)
        except ValueError as exc:
            logger.info("Invalid SIR parameters %s rejected: %s", bad, exc)

    seir = SEIRModel(params["seir"])
    seir_result = seir.run_simulation()
    viz.plot_seir(seir_result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    summary = summarize_epidemic(seir_result, seir.N)
    summary_lines = [
        f"R0 (beta*r/gamma) = {seir_result['R0_basic']:.4f}",
        f"Peak infected = {summary['peak_infected']:.2f} on day {summary['peak_day']}",
        f"Maximum exposed = {summary['max_exposed']:.2f}",
        f"Final recovered = {summary['final_recovered']:.2f} "
        f"({summary['final_size_fraction'] * 100:.2f}% of population)",
    ]
    with open(os.path.join(PROCESSED_DIR, "seir_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("SEIR model summary\n" + "\n".join(summary_lines) + "\n")
    return {"SI": si_result, "SIR": sir_result, "SEIR": seir_result}


# ------------------------------------------------------------- data pipeline
def run_data_stage(params):
    """Load Hubei data, derive S/E/I/R, write data files and fit the models."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("Raw data unavailable; data-driven modules are skipped")
        return None
    backup = backup_raw_file(RAW_DATA_PATH, BACKUP_DIR)
    for issue in check_raw_integrity(processor.raw_data):
        logger.warning("Data integrity: %s", issue)
    population = int(params["data"]["population"])
    window = int(params["data"]["incubation_window"])
    comp = processor.compute_compartments(population, window)
    for issue in check_compartment_consistency(comp, population):
        logger.warning("Consistency: %s", issue)
    processor.save_compartments(comp, PROCESSED_DIR)

    raw = processor.raw_data
    observed = {
        "I": comp["I"].to_numpy(dtype=float),
        "R": comp["R"].to_numpy(dtype=float),
        "E": comp["E"].to_numpy(dtype=float),
        "cumulative": np.maximum.accumulate(raw["cumulative_confirmed"].to_numpy(dtype=float)),
    }
    estimator = ParameterEstimator(population, observed)
    results = []
    for label, func in (("SI", estimator.fit_si), ("SIR", estimator.fit_sir),
                        ("SEIR", estimator.fit_seir)):
        try:
            results.append(func())
            logger.info("%s fitted", label)
        except Exception as exc:
            logger.error("Fitting %s failed: %s", label, exc)
    write_estimation_report(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                            results, population)
    return {"observed": observed, "results": results, "population": population,
            "backup": backup, "rows": len(raw)}


# --------------------------------------------------------------- isolation
def _isolation_arrays(model):
    """Collect the solved state arrays of an isolation model into a dict."""
    arrays = {key: getattr(model, key) for key in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    arrays["time"] = np.arange(len(model.S), dtype=float)
    return arrays


def run_isolation_stage(params):
    """Solve the isolation SEIR model with and without isolation measures."""
    base = dict(params["isolation"])
    no_isolation = dict(base, q=0.0, lambda_val=0.0, alpha=0.0, deltaH=0.0)
    before_model = IsolationSEIRModel(no_isolation)
    before_model.solve_ode()
    after_model = IsolationSEIRModel(base)
    after_model.solve_ode()
    before = _isolation_arrays(before_model)
    after = _isolation_arrays(after_model)
    viz.plot_isolation_comparison(before, after,
                                  os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    population = float(base["N"])
    peak_before = float(before["I"].max())
    peak_after = float(after["I"].max())
    return {
        "peak_I_without": peak_before,
        "peak_I_with": peak_after,
        "peak_reduction_pct": (peak_before - peak_after) / peak_before * 100.0
        if peak_before else 0.0,
        "ever_infected_without": population - before["S"][-1] - before["Sq"][-1],
        "ever_infected_with": population - after["S"][-1] - after["Sq"][-1],
        "peak_H_with": float(after["H"].max()),
    }


# ----------------------------------------------------------------- spatial
def make_frame_callback(interval, grid_size):
    """Return a callback that saves a frame every `interval` days."""
    def callback(day, individuals):
        if day % interval == 0:
            path = os.path.join(FRAME_DIR, f"frame_{day}.png")
            viz.save_spatial_frame(individuals, day, grid_size, path)
    return callback


def run_spatial_stage(params):
    """Run the Brownian spatial model under three isolation strategies."""
    base = dict(params["spatial"])
    interval = max(1, int(base.get("frame_interval", 2)))
    os.makedirs(FRAME_DIR, exist_ok=True)
    scenarios = {
        "no_isolation": dict(base, v1=0.0, v2=0.0),
        "default_isolation": dict(base),
        "strong_isolation": dict(base, v1=0.5, v2=0.5),
    }
    results = {}
    for name, cfg in scenarios.items():
        model = SpatialBrownianModel(cfg)
        callback = (make_frame_callback(interval, int(cfg["grid_size"]))
                    if name == "default_isolation" else None)
        results[name] = model.run_simulation(frame_callback=callback)
        logger.info("Spatial scenario %s finished", name)
    viz.plot_spatial_timeseries(results,
                                os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))

    population = int(base["num_individuals"])
    baseline_peak = float(np.max(results["no_isolation"]["I"]))
    baseline_total = population - float(results["no_isolation"]["S"][-1])
    stats = {}
    for name, res in results.items():
        peak = float(np.max(res["I"]))
        total = population - float(res["S"][-1])
        stats[name] = {
            "peak_infected": peak,
            "peak_day": int(np.argmax(res["I"])),
            "total_infected": total,
            "max_isolated": float(np.max(res["isolated"])),
            "peak_reduction_pct": (baseline_peak - peak) / baseline_peak * 100.0
            if baseline_peak else 0.0,
            "total_reduction_pct": (baseline_total - total) / baseline_total * 100.0
            if baseline_total else 0.0,
        }
    return stats


# -------------------------------------------------------------- evaluation
def run_evaluation_stage(params, data):
    """Sensitivity analysis, latent-period comparison and model prediction errors."""
    sensitivity = run_sensitivity_analysis(
        params["seir"],
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    latent = compare_latent_infectiousness(
        params["seir"], os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    errors = []
    if data and data["results"]:
        entries = []
        for res in data["results"]:
            target = ("cumulative confirmed" if res.target == "cumulative"
                      else "active infected")
            entries.append((f"{res.model_name} (fitted)", res.observed, res.predicted, target))
        errors = compare_model_predictions(
            entries, os.path.join(RESULTS_DIR, "model_comparison.txt"))
    return {"sensitivity": sensitivity, "latent": latent, "errors": errors}


# ------------------------------------------------------------------ report
def run_report_stage(data, evaluation, isolation_stats, spatial_stats):
    """Assemble output/reports/analysis_summary.txt from all stage results."""
    sections = []

    fit_lines = []
    if data and data["results"]:
        for res in data["results"]:
            fit_lines.append(f"{res.model_name}: algorithm={res.algorithm}, "
                             f"converged={res.converged}, RMSE={res.rmse:.2f} "
                             f"(target: {res.target})")
    else:
        fit_lines.append("Data-driven fitting skipped (raw data unavailable).")
    sections.append(("1. Model fit assessment", fit_lines))

    param_lines = []
    if data:
        for res in data["results"]:
            for est in res.estimates:
                param_lines.append(f"{res.model_name} {est.parameter_name} = "
                                   f"{est.fitted_value:.6g} (+/- {est.error:.3g})")
    sections.append(("2. Parameter estimation results", param_lines))

    accuracy_lines = []
    if evaluation and evaluation["errors"]:
        for err in evaluation["errors"]:
            accuracy_lines.append(f"{err.model_name}: MSE={err.mse:.4f}, MAE={err.mae:.4f}")
    sections.append(("3. Prediction accuracy analysis", accuracy_lines))

    sens_lines = []
    if evaluation is not None:
        df = evaluation["sensitivity"]
        for parameter in ("beta", "r", "sigma", "gamma"):
            sub = df[df["parameter"] == parameter]
            if len(sub):
                sens_lines.append(f"{parameter}: largest peak-infected change "
                                  f"{sub['peak_change_pct'].abs().max():.2f}% "
                                  "over the tested variations")
    sections.append(("4. Sensitivity analysis results", sens_lines))

    comparison_lines = []
    if evaluation and evaluation["errors"]:
        best = min(evaluation["errors"], key=lambda e: e.mse)
        comparison_lines.append(f"Lowest MSE model: {best.model_name}")
    if isolation_stats:
        comparison_lines.append(
            f"Isolation: peak infected reduced by {isolation_stats['peak_reduction_pct']:.2f}% "
            f"({isolation_stats['peak_I_without']:.1f} -> {isolation_stats['peak_I_with']:.1f})")
    if spatial_stats:
        for name, stat in spatial_stats.items():
            comparison_lines.append(
                f"Spatial {name}: peak infected={stat['peak_infected']:.1f}, "
                f"total infected={stat['total_infected']:.1f}, "
                f"total reduction vs no isolation={stat['total_reduction_pct']:.2f}%")
    if evaluation:
        latent = evaluation["latent"]
        comparison_lines.append(
            "Latent-period infectiousness peak change: "
            f"{latent['with_latent_infectiousness']['peak_infected']:.1f} vs "
            f"{latent['without_latent_infectiousness']['peak_infected']:.1f}")
    sections.append(("5. Model comparison conclusions", comparison_lines))

    write_analysis_summary(os.path.join(REPORT_DIR, "analysis_summary.txt"),
                           "Analysis summary", sections)


# -------------------------------------------------------------------- main
def main():
    """Run the complete project pipeline and return a process exit code."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    params = load_parameters()
    for issue in check_parameter_sections(params):
        logger.warning("Parameter check: %s", issue)
    save_parameters(CONFIG_PATH, params)

    run_stage("classic models", run_classic_models, params)
    isolation_stats = run_stage("isolation SEIR model", run_isolation_stage, params)
    spatial_stats = run_stage("spatial Brownian model", run_spatial_stage, params)
    data = run_stage("data pipeline", run_data_stage, params)
    evaluation = run_stage("evaluation", run_evaluation_stage, params, data)
    run_stage("analysis report", run_report_stage, data, evaluation,
              isolation_stats, spatial_stats)
    logger.info("Pipeline finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
