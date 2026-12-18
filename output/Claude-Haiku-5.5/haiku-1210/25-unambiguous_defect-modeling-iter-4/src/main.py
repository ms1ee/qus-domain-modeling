"""Main entry point: runs all models, the data pipeline, evaluation and reporting.

Usage (from the project root):
    python src/main.py
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import numpy as np

import config as app_config
import validation
import visualization as viz
from data_processing import DataProcessor
from model_evaluation import (
    compare_prediction_errors,
    latent_period_comparison,
    sensitivity_analysis,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel, build_strategies
from parameter_estimation import ParameterEstimator, write_estimation_report
from report import write_analysis_summary

logger = logging.getLogger("main")


def _timed(name: str, func, *args, **kwargs):
    """Run one pipeline stage; log timing and failures without stopping the pipeline."""
    start = time.perf_counter()
    try:
        output = func(*args, **kwargs)
    except Exception:  # keep the pipeline running; the failure is logged with traceback
        logger.exception("Stage '%s' failed", name)
        return None
    logger.info("Stage '%s' finished in %.2f s", name, time.perf_counter() - start)
    return output


def stage_si(params: dict) -> dict:
    """Run the SI model and plot it."""
    result = SIModel(params["si"]).run_simulation()
    viz.plot_si(result, app_config.IMAGES_DIR / "SI_model_result.png")
    logger.info("SI final infectious count: %.2f", result["I"][-1])
    return result


def stage_sir(params: dict) -> dict:
    """Run the SIR model, demonstrate handling of invalid parameters, and plot."""
    try:
        model = SIRModel(params["sir"])
    except ValueError as exc:
        logger.warning("Invalid SIR configuration (%s); falling back to defaults", exc)
        model = SIRModel(None)
    for bad in ({"gamma": 0.0}, {"beta": -0.05}):
        try:
            SIRModel(bad)
        except ValueError as exc:
            logger.info("Unusual parameters %s handled: %s", bad, exc)
    result = model.run_simulation()
    viz.plot_sir(result, app_config.IMAGES_DIR / "SIR_model_result.png")
    return {"result": result, "R0": model.basic_reproduction_number}


def stage_seir(params: dict) -> dict:
    """Run the SEIR model, plot it and write the summary file and consistency check."""
    model = SEIRModel(params["seir"])
    result = model.run_simulation()
    viz.plot_seir(result, app_config.IMAGES_DIR / "SEIR_model_result.png")
    total = result["S"] + result["E"] + result["I"] + result["R"]
    check = validation.check_consistency(model.N, result["S"], result["E"], result["I"],
                                         result["R"])
    validation.log_results([check])
    peak_idx = int(np.argmax(result["I"]))
    summary_lines = [
        "SEIR model summary",
        "==================",
        f"Population N: {model.N}",
        f"Days simulated: {model.days}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious: {result['I'][peak_idx]:.2f} on day {peak_idx}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Max |total - N|: {float(np.max(np.abs(total - model.N))):.6g}",
    ]
    out = app_config.PROCESSED_DATA_DIR / "seir_summary.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    return result


def stage_isolation(params: dict) -> dict:
    """Run the isolation SEIR model with and without isolation measures and plot both."""
    iso_cfg = dict(params["isolation"])
    with_model = IsolationSEIRModel(iso_cfg)
    with_model.solve_ode()
    without_cfg = dict(iso_cfg, q=0.0, lambda_val=0.0, alpha=0.0)
    without_model = IsolationSEIRModel(without_cfg)
    without_model.solve_ode()

    def as_dict(model):
        return {k: getattr(model, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}

    with_res, without_res = as_dict(with_model), as_dict(without_model)
    viz.plot_isolation_comparison(with_res, without_res,
                                  app_config.IMAGES_DIR / "isolation_comparison.png")
    return {
        "peak_I_with": float(with_res["I"].max()),
        "peak_I_without": float(without_res["I"].max()),
        "final_R_with": float(with_res["R"][-1]),
        "final_R_without": float(without_res["R"][-1]),
    }


def stage_spatial(params: dict) -> dict:
    """Run the spatial Brownian model for each isolation strategy and produce figures."""
    strategies = build_strategies(params["strategies"])
    histories, summary, snapshots_by_name = {}, {}, {}
    for strategy in strategies:
        cfg = dict(params["spatial"])
        cfg.update(strategy.to_config())
        model = SpatialBrownianModel(cfg)
        hist = model.run_simulation()
        histories[strategy.name] = hist
        snapshots_by_name[strategy.name] = model.snapshots
        total_infected = float(hist["E"].sum() + hist["I"].sum() + hist["R"].sum())
        summary[strategy.name] = {
            "peak_infectious": float(hist["I"].max()),
            "final_recovered": float(hist["R"][-1]),
            "final_infected_total": float(hist["R"][-1] + hist["I"][-1] + hist["E"][-1]),
            "total_isolated_person_days": float(hist["isolated"].sum()),
            "daily_sum_infected": total_infected,
        }
        logger.info("Spatial strategy %s: peak I=%.1f, final R=%.1f", strategy.name,
                    summary[strategy.name]["peak_infectious"],
                    summary[strategy.name]["final_recovered"])
    viz.plot_spatial_timeseries(histories, app_config.IMAGES_DIR /
                                "spatial_brownian_timeseries.png")
    frame_name = "full_isolation" if "full_isolation" in snapshots_by_name else (
        strategies[0].name if strategies else None)
    if frame_name is not None and snapshots_by_name.get(frame_name):
        viz.save_spatial_frames(snapshots_by_name[frame_name], app_config.SPATIAL_FRAMES_DIR,
                                every=5, grid_size=params["spatial"]["grid_size"])
    return summary


def stage_data(params: dict):
    """Load the Excel data, derive S, E, I, R and write the processed files."""
    processor = DataProcessor()
    if not processor.load_raw_data(app_config.RAW_DATA_PATH):
        logger.warning("Real data unavailable; data-driven stages are skipped")
        return None
    est_cfg = params["estimation"]
    processor.compute_daily_states(est_cfg["population"], est_cfg["incubation_days"])
    processor.save_processed_files(app_config.PROCESSED_DATA_DIR)
    return processor.get_series()


def stage_estimation(series: dict, params: dict):
    """Fit SIR and SEIR models to the processed data and write the estimation report."""
    est_cfg = params["estimation"]
    estimator = ParameterEstimator(est_cfg["algorithm"], est_cfg["convergence_tolerance"])
    population = series["N"]
    sir_fit = estimator.fit_sir(series["time"], series["I"], series["R"], population)
    seir_fit = estimator.fit_seir(series["time"], series["E"], series["I"], series["R"],
                                  population)
    write_estimation_report([sir_fit, seir_fit],
                            app_config.RESULTS_DIR / "parameter_estimation.txt")
    return [sir_fit, seir_fit]


def stage_evaluation(params: dict, series, fits):
    """Sensitivity analysis, latent-period comparison and model prediction errors."""
    sens_cfg = params["sensitivity"]
    sensitivity_analysis(params["seir"], sens_cfg["perturbations"],
                         app_config.RESULTS_DIR / "sensitivity_analysis.csv",
                         app_config.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent = latent_period_comparison(
        params["seir"], params["latent_comparison"]["latent_infectiousness"],
        app_config.RESULTS_DIR / "latent_period_comparison.txt")
    notes = []
    errors = []
    if series is not None and fits:
        observations = {"I": series["I"], "R": series["R"]}
        predictions = {fit.model_name: fit.predictions for fit in fits if fit.predictions}
        errors = compare_prediction_errors(observations, predictions)
        notes.append("Observations: active infections I and cumulative removed R (days 0..N-1).")
    write_model_comparison(errors, app_config.RESULTS_DIR / "model_comparison.txt", notes)
    return {"latent": latent, "errors": errors}


def build_report(outcome: dict) -> str:
    """Assemble the analysis summary sections and write them to disk."""
    sections = []
    si, sir, seir = outcome.get("si"), outcome.get("sir"), outcome.get("seir")
    fit_lines = []
    if si is not None:
        fit_lines.append(f"SI final infectious: {si['I'][-1]:.2f}")
    if sir is not None:
        fit_lines.append(f"SIR R0 (beta/gamma): {sir['R0']:.4f}; "
                         f"peak infectious {sir['result']['I'].max():.2f}")
    if seir is not None:
        fit_lines.append(f"SEIR R0: {seir['R0_basic']:.4f}; "
                         f"peak infectious {seir['I'].max():.2f}")
    sections.append(("Model fit assessment", fit_lines or ["No model results available."]))

    est_lines = []
    for fit in outcome.get("fits") or []:
        est_lines.append(f"{fit.model_name} ({'converged' if fit.success else 'not converged'}, "
                         f"RMSE {fit.rmse:.2f}):")
        for est in fit.estimates:
            est_lines.append(f"  {est.parameter_name} = {est.value:.5g} +/- {est.error:.3g}")
    sections.append(("Parameter estimation", est_lines or ["Real data unavailable."]))

    evaluation = outcome.get("evaluation") or {}
    err_lines = [f"{e.model_name}: MSE={e.mse:.4g}, MAE={e.mae:.4g}"
                 for e in evaluation.get("errors", [])]
    sections.append(("Prediction accuracy", err_lines or ["No prediction errors computed."]))

    sens_path = app_config.RESULTS_DIR / "sensitivity_analysis_summary.txt"
    sens_lines = (sens_path.read_text(encoding="utf-8").splitlines()
                  if sens_path.exists() else ["Sensitivity analysis not available."])
    sections.append(("Sensitivity analysis", sens_lines))

    comp_lines = []
    iso = outcome.get("isolation")
    if iso:
        comp_lines.append(f"Isolation: peak I {iso['peak_I_without']:.2f} -> "
                          f"{iso['peak_I_with']:.2f}; final R {iso['final_R_without']:.2f} -> "
                          f"{iso['final_R_with']:.2f}")
    spatial = outcome.get("spatial")
    if spatial:
        for name, vals in spatial.items():
            comp_lines.append(f"Spatial [{name}]: peak I={vals['peak_infectious']:.1f}, "
                              f"final R={vals['final_recovered']:.1f}")
    latent = evaluation.get("latent")
    if latent is not None:
        comp_lines.append(f"Latent period: R0 {latent.baseline_r0:.3f} -> {latent.latent_r0:.3f}")
    if errors := evaluation.get("errors"):
        best = min(errors, key=lambda e: e.mse if np.isfinite(e.mse) else np.inf)
        comp_lines.append(f"Best-fitting model by MSE: {best.model_name}")
    sections.append(("Model comparison conclusions", comp_lines or ["No comparisons run."]))

    val_lines = [f"[{'PASS' if v.passed else 'FAIL'}] {v.check_type}: {v.message}"
                 for v in outcome.get("validation", [])]
    sections.append(("Data validation", val_lines or ["No validation results."]))

    path = app_config.REPORTS_DIR / "analysis_summary.txt"
    return write_analysis_summary(path, sections)


def main() -> int:
    """Run the complete pipeline. Returns the process exit code."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app_config.ensure_output_dirs()
    params = app_config.load_parameters()
    outcome = {}

    outcome["si"] = _timed("SI model", stage_si, params)
    sir_out = _timed("SIR model", stage_sir, params)
    if sir_out is not None:
        outcome["sir"] = sir_out
    outcome["seir"] = _timed("SEIR model", stage_seir, params)
    outcome["isolation"] = _timed("isolation SEIR", stage_isolation, params)
    outcome["spatial"] = _timed("spatial Brownian", stage_spatial, params)

    series = _timed("data processing", stage_data, params)
    fits = _timed("parameter estimation", stage_estimation, series, params) if series else None
    outcome["fits"] = fits
    outcome["evaluation"] = _timed("evaluation", stage_evaluation, params, series, fits)
    outcome["validation"] = []
    report_path = _timed("report", build_report, outcome)
    if report_path:
        logger.info("Analysis summary written to %s", report_path)
    logger.info("Pipeline finished. Outputs are in %s", app_config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
