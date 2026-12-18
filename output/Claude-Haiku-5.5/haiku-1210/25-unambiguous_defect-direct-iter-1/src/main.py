"""Main entry point: runs the classic models, data modelling, isolation and spatial
studies, the evaluation modules and writes the analysis report.

Run from the project root with:
    python src/main.py [--no-frames] [--config path/to/config.json]
"""

from __future__ import annotations

import argparse
import logging
import sys
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

import config as project_config
import visualization as viz
from data_processing import DataProcessor
from model_evaluation import (compare_model_predictions, run_latent_period_comparison,
                              run_sensitivity_analysis, write_text)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_si, fit_sir, write_estimation_report
from validation import check_result_consistency, report_issues

logger = logging.getLogger("epidemic")

SPATIAL_SCENARIOS = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "full_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


def configure_logging() -> None:
    """Send log messages to stdout with timestamps."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                        stream=sys.stdout)


def run_stage(name: str, func: Callable[..., Any], *args: Any) -> Optional[Any]:
    """Run one pipeline stage; log and swallow exceptions so later stages still run."""
    logger.info("=== Stage: %s ===", name)
    try:
        return func(*args)
    except Exception:  # keep the pipeline going; the traceback is logged
        logger.error("Stage '%s' failed:\n%s", name, traceback.format_exc())
        return None


def stage_classic_models(params: Dict[str, Any]) -> Dict[str, Any]:
    """SI, SIR and SEIR simulations with figures and invalid-parameter handling."""
    results: Dict[str, Any] = {}

    si_result = SIModel(params["si"]).run_simulation()
    report_issues("SI", check_result_consistency(si_result, params["si"]["N"]), logger)
    viz.plot_si_result(si_result, project_config.IMAGES_DIR / "SI_model_result.png")
    results["SI"] = si_result

    try:
        sir_model = SIRModel(params["sir"])
        sir_result = sir_model.run_simulation()
        report_issues("SIR", check_result_consistency(sir_result, sir_model.N), logger)
        viz.plot_sir_result(sir_result, project_config.IMAGES_DIR / "SIR_model_result.png")
        results["SIR"] = sir_result
        results["SIR_R0"] = sir_model.basic_reproduction_number()
        logger.info("SIR basic reproduction number R0 = %.3f", results["SIR_R0"])
    except ValueError as exc:
        logger.error("SIR model rejected its parameters: %s", exc)

    unusual_cases = {
        "zero recovery rate": {"gamma": 0.0},
        "negative transmission rate": {"beta": -0.05},
    }
    for label, override in unusual_cases.items():
        try:
            SIRModel({**params["sir"], **override}).run_simulation()
            logger.warning("Unusual SIR configuration (%s) was accepted", label)
        except ValueError as exc:
            logger.warning("Handled unusual SIR configuration (%s): %s", label, exc)

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    report_issues("SEIR", check_result_consistency(seir_result, seir_model.N), logger)
    viz.plot_seir_result(seir_result, project_config.IMAGES_DIR / "SEIR_model_result.png")
    results["SEIR"] = seir_result
    summary_lines = [
        "SEIR model summary",
        "=" * 30,
        f"Population N: {seir_model.N:.0f}",
        f"Basic reproduction number R0: {seir_result['R0_basic']:.4f}",
        f"Peak infectious: {seir_result['I'].max():.2f} on day {int(np.argmax(seir_result['I']))}",
        f"Final recovered fraction: {seir_result['R'][-1] / seir_model.N:.4f}",
        f"Final susceptible fraction: {seir_result['S'][-1] / seir_model.N:.4f}",
    ]
    write_text(project_config.PROCESSED_DATA_DIR / "seir_summary.txt", summary_lines)
    return results


def stage_data_modeling(params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Load Hubei data, derive S/E/I/R, estimate parameters and compare models."""
    data_cfg = params["data"]
    population = float(data_cfg["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(project_config.RAW_DATA_FILE):
        logger.error("Real-data modelling skipped: data could not be loaded")
        return None
    processor.preprocess(population, int(data_cfg["incubation_days"]))
    processor.save_processed(project_config.PROCESSED_DATA_DIR)
    series = processor.get_series()
    t = series["time"]
    S, E, I, R = series["S"], series["E"], series["I"], series["R"]
    init = {"E0": float(E[0]), "I0": max(float(I[0]), 1.0), "R0": float(R[0])}

    fits = {
        "SI": fit_si(t, I, population, init["I0"]),
        "SIR": fit_sir(t, I, R, population, init["I0"], init["R0"]),
        "SEIR": fit_seir(t, E, I, R, population, init["E0"], init["I0"], init["R0"]),
    }
    write_estimation_report(project_config.RESULTS_DIR / "parameter_estimation.txt", fits)
    comparison = compare_model_predictions(
        t, {"E": E, "I": I, "R": R}, population, fits, init,
        project_config.RESULTS_DIR / "model_comparison.txt")
    return {"t": t, "fits": fits, "comparison": comparison, "population": population,
            "n_days": len(t), "init": init}


def stage_isolation(params: Dict[str, Any]) -> Dict[str, Any]:
    """Compare the isolation SEIR model with and without isolation measures."""
    base = dict(params["isolation_seir"])
    with_isolation = IsolationSEIRModel(base)
    with_isolation.solve_ode()
    without_isolation = IsolationSEIRModel({**base, "q": 0.0})
    without_isolation.solve_ode()
    iso = with_isolation.to_dict()
    noniso = without_isolation.to_dict()
    report_issues("Isolation model", check_result_consistency(iso, with_isolation.N), logger)
    viz.plot_isolation_comparison(iso["time"], noniso, iso,
                                  project_config.IMAGES_DIR / "isolation_comparison.png")
    peak_with = float(iso["I"].max())
    peak_without = float(noniso["I"].max())
    reduction = (peak_without - peak_with) / peak_without if peak_without > 0 else float("nan")
    return {"peak_with": peak_with, "peak_without": peak_without,
            "peak_reduction": reduction,
            "final_r_with": float(iso["R"][-1]), "final_r_without": float(noniso["R"][-1])}


def stage_spatial(params: Dict[str, Any], save_frames: bool) -> Dict[str, Any]:
    """Run the spatial Brownian model under four isolation strategies."""
    rows: List[Dict[str, Any]] = []
    full_history: Optional[Dict[str, Any]] = None
    spatial_cfg = params["spatial"]
    for name, (v1, v2) in SPATIAL_SCENARIOS.items():
        cfg = dict(spatial_cfg)
        cfg["v1"] = v1
        cfg["v2"] = v2
        model = SpatialBrownianModel(cfg)
        is_full = name == "full_isolation"
        interval = 1 if (is_full and save_frames) else None
        history = model.run_simulation(snapshot_interval=interval)
        infected_peak = float(history["I"].max())
        rows.append({
            "scenario": name,
            "peak_infected": infected_peak,
            "peak_day": int(np.argmax(history["I"])),
            "total_infected": float(model.num_individuals - history["S"][-1]),
            "max_isolated": float(history["isolated"].max()),
        })
        logger.info("Spatial scenario %s: peak infected %.0f", name, infected_peak)
        if is_full:
            full_history = history
    if full_history is not None:
        viz.plot_spatial_timeseries(full_history,
                                    project_config.IMAGES_DIR / "spatial_brownian_timeseries.png")
        if save_frames:
            grid = float(spatial_cfg["grid_size"])
            for day, snapshot in full_history["snapshots"]:
                viz.save_spatial_frame(snapshot, grid,
                                       project_config.FRAMES_DIR / f"frame_{day}.png", day)
            logger.info("Saved %d spatial frames", len(full_history["snapshots"]))
    return {"rows": rows}


def stage_evaluation(params: Dict[str, Any]) -> Dict[str, Any]:
    """Sensitivity analysis and latent-period infectiousness comparison."""
    variation = float(params["sensitivity"]["variation"])
    _, sensitivity_lines = run_sensitivity_analysis(
        params["seir"], variation,
        project_config.RESULTS_DIR / "sensitivity_analysis.csv",
        project_config.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent_df = run_latent_period_comparison(
        params["seir"], params["latent_epsilons"],
        project_config.RESULTS_DIR / "latent_period_comparison.txt")
    return {"sensitivity_lines": sensitivity_lines, "latent": latent_df}


def build_analysis_report(classic: Optional[Dict[str, Any]], data: Optional[Dict[str, Any]],
                          isolation: Optional[Dict[str, Any]], spatial: Optional[Dict[str, Any]],
                          evaluation: Optional[Dict[str, Any]]) -> List[str]:
    """Assemble the analysis summary text from the stage results."""
    lines: List[str] = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    if classic:
        lines.append(f"  SIR R0 (beta/gamma): {classic.get('SIR_R0', float('nan')):.4f}")
        seir = classic.get("SEIR")
        if seir is not None:
            lines.append(f"  SEIR R0 (beta*r/gamma): {seir['R0_basic']:.4f}")
            lines.append(f"  SEIR peak infectious: {seir['I'].max():.1f}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    if data:
        for model, fit in data["fits"].items():
            status = "ok" if fit.get("success") else "FAILED"
            params_text = ", ".join(f"{k}={v:.4g}" for k, v in fit.get("parameters", {}).items())
            lines.append(f"  {model} [{status}]: {params_text}")
        lines.append("  Details: output/results/parameter_estimation.txt")
    else:
        lines.append("  Real data unavailable; estimation skipped.")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    if data is not None:
        comparison = data["comparison"]
        if not comparison.empty:
            for _, row in comparison.iterrows():
                lines.append(f"  {row['model']} {row['series']}: MSE={row['MSE']:.4g}, "
                             f"MAE={row['MAE']:.4g}")
        else:
            lines.append("  No predictions available.")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    if evaluation:
        lines.extend("  " + line for line in evaluation["sensitivity_lines"][-6:])
    lines.append("")

    lines.append("5. Isolation effect (seven-state model)")
    if isolation:
        lines.append(f"  Peak infectious without isolation: {isolation['peak_without']:.1f}")
        lines.append(f"  Peak infectious with isolation: {isolation['peak_with']:.1f}")
        lines.append(f"  Peak reduction: {isolation['peak_reduction']:.2%}")
    lines.append("")

    lines.append("6. Spatial Brownian model isolation strategies")
    if spatial:
        for row in spatial["rows"]:
            lines.append(f"  {row['scenario']}: peak infected={row['peak_infected']:.0f} "
                         f"(day {row['peak_day']}), total infected={row['total_infected']:.0f}, "
                         f"max isolated={row['max_isolated']:.0f}")
    lines.append("")

    lines.append("7. Model comparison conclusions")
    if evaluation is not None:
        latent = evaluation["latent"]
        lines.append("  Latent-period infectiousness changes the peak as follows:")
        for _, row in latent.iterrows():
            lines.append(f"    eps={row['latent_infectiousness']:.2f}: peak="
                         f"{row['peak_infected']:.1f}, final size="
                         f"{row['final_size_fraction']:.4f}")
    lines.append("  Isolation reduces the peak and the final epidemic size in the models above.")
    return lines


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point; returns a process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic study")
    parser.add_argument("--no-frames", action="store_true",
                        help="skip writing the spatial animation frames")
    parser.add_argument("--config", type=Path, default=None,
                        help="JSON file overriding the default parameters")
    args = parser.parse_args(argv)

    configure_logging()
    project_config.ensure_output_dirs()
    params = project_config.load_model_config(args.config)
    project_config.save_json(params, project_config.OUTPUT_DIR / "config_used.json")

    classic = run_stage("classic models", stage_classic_models, params)
    data = run_stage("real data modelling", stage_data_modeling, params)
    isolation = run_stage("isolation SEIR", stage_isolation, params)
    spatial = run_stage("spatial Brownian model", stage_spatial, params, not args.no_frames)
    evaluation = run_stage("evaluation", stage_evaluation, params)

    report_lines = build_analysis_report(classic, data, isolation, spatial, evaluation)
    write_text(project_config.REPORTS_DIR / "analysis_summary.txt", report_lines)
    logger.info("Analysis summary written to %s",
                project_config.REPORTS_DIR / "analysis_summary.txt")
    logger.info("Pipeline finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
