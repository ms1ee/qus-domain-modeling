"""Main entry point.

Runs the classic SI/SIR/SEIR models, the Hubei COVID-19 data pipeline with
parameter estimation, the isolation SEIR model, the spatial Brownian model,
sensitivity and model-comparison studies, validation checks and the report.

Usage:  python src/main.py [--config path/to/model_parameters.json] [--skip-spatial]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

from analysis import (compute_accuracy, latent_period_comparison,
                      peak_information, sensitivity_analysis,
                      write_model_comparison, write_sensitivity_csv,
                      write_sensitivity_summary)
from config import (BACKUP_DIR, FRAMES_DIR, IMAGES_DIR, OUTPUT_DIR,
                    PARAMETER_FILE, PROCESSED_DIR, RAW_DATA_FILE, REPORTS_DIR,
                    RESULTS_DIR, HUBEI_POPULATION, Project, backup_directory,
                    load_parameters, setup_logging, write_text_file)
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import (SpatialBrownianModel,
                                           compare_isolation_strategies,
                                           default_isolation_strategies)
from parameter_estimation import ParameterEstimator, write_estimation_report
from report import write_analysis_summary
from validation import (ValidationResult, check_input_integrity,
                        check_parameter_validity, check_result_consistency)
from visualization import (plot_isolation_comparison, plot_seir, plot_si,
                           plot_sir, plot_spatial_frames,
                           plot_spatial_timeseries)

logger = logging.getLogger(__name__)


def _guarded(name: str, failures: List[str], func: Callable[..., Any], *args: Any) -> Any:
    """Run one pipeline step; on failure log the error and continue with the next step."""
    try:
        return func(*args)
    except Exception:  # top-level guard: the remaining steps must still run
        logger.exception("Step '%s' failed", name)
        failures.append(name)
        return None


def run_classic_models(params: Dict[str, Any]) -> Dict[str, Any]:
    """Run SI, SIR and SEIR models and save their charts."""
    lines: List[str] = []
    validations: List[ValidationResult] = []

    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    plot_si(si_result, IMAGES_DIR / "SI_model_result.png")
    lines.append(f"SI: infected at day {si_model.days} = {si_result['I'][-1]:.2f} "
                 f"of N = {si_model.N}")
    validations.append(check_result_consistency(si_result, si_model.N, name="SI"))

    try:
        sir_model = SIRModel(params["sir"])
        sir_result = sir_model.run_simulation()
    except ValueError as exc:
        logger.error("SIR parameters rejected: %s", exc)
        lines.append(f"SIR: skipped because the parameters are invalid ({exc})")
    else:
        plot_sir(sir_result, IMAGES_DIR / "SIR_model_result.png")
        peak, day = peak_information(sir_result["I"])
        lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number():.4f}; "
                     f"peak infected = {peak:.2f} on day {day}")
        validations.append(check_result_consistency(sir_result, sir_model.N, name="SIR"))

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    peak, day = peak_information(seir_result["I"])
    final_size = seir_model.N - seir_result["S"][-1]
    summary_lines = [
        "SEIR model summary",
        "==================",
        f"Population N: {seir_model.N}",
        f"Simulated days: {seir_model.days}",
        f"Basic reproduction number R0: {seir_result['R0_basic']:.4f}",
        f"Peak infectious count: {peak:.2f} on day {day}",
        f"Final epidemic size: {final_size:.2f}",
        "",
    ]
    write_text_file(PROCESSED_DIR / "seir_summary.txt", "\n".join(summary_lines))
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.4f}; peak infectious = {peak:.2f} "
                 f"on day {day}; final size = {final_size:.2f}")
    validations.append(check_result_consistency(seir_result, seir_model.N, name="SEIR"))
    return {"lines": lines, "validations": validations}


def run_real_data(params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Load the Hubei data, export S/E/I/R, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.error("Real-data pipeline skipped: %s could not be loaded", RAW_DATA_FILE)
        return None
    for message in processor.match_log:
        logger.info("Match log: %s", message)

    validations = check_input_integrity(processor.raw_data)
    est_cfg = params["estimation"]
    processor.compute_compartments(HUBEI_POPULATION, int(est_cfg["incubation_days"]))
    processor.export_compartments(PROCESSED_DIR)
    observed = processor.get_observed_arrays()
    num_days = len(observed["dates"])

    estimator = ParameterEstimator(est_cfg["method"], float(est_cfg["tolerance"]),
                                   int(est_cfg["max_iterations"]))
    fits = estimator.estimate_all(observed, HUBEI_POPULATION)
    write_estimation_report(RESULTS_DIR / "parameter_estimation.txt", fits,
                            HUBEI_POPULATION, est_cfg["method"], num_days)

    comparisons = compute_accuracy(
        observed["cumulative_confirmed"],
        {name: fit.predicted_cumulative for name, fit in fits.items()})
    notes = ["Observed series: cumulative confirmed cases; predictions are fitted curves."]
    write_model_comparison(comparisons, RESULTS_DIR / "model_comparison.txt", notes)

    estimation_lines = []
    for fit in fits.values():
        params_text = ", ".join(f"{k}={v:.5g}" for k, v in fit.parameters.items())
        estimation_lines.append(f"{fit.model_name}: {params_text}; "
                                f"RMSE = {fit.rmse_cumulative:.2f}")
    accuracy_lines = [f"{c.model_name}: MSE = {c.mse:.2f}, MAE = {c.mae:.2f}"
                      for c in comparisons]
    if comparisons:
        best = min(comparisons, key=lambda c: c.mse)
        accuracy_lines.append(f"Conclusion: {best.model_name} gives the smallest prediction error.")
    return {"estimation_lines": estimation_lines, "accuracy_lines": accuracy_lines,
            "validations": validations}


def run_isolation(params: Dict[str, Any]) -> Dict[str, Any]:
    """Compare the seven-state isolation model with and without isolation."""
    cfg = params["isolation_seir"]
    model = IsolationSEIRModel(cfg)
    model.solve_ode()
    baseline = IsolationSEIRModel(dict(cfg, q=0.0, alpha=0.0, deltaI=0.0, deltaH=0.0))
    baseline.solve_ode()
    plot_isolation_comparison(model.time, baseline, model,
                              IMAGES_DIR / "isolation_comparison.png")
    base_peak = baseline.peak_infected()
    iso_peak = model.peak_infected()
    reduction = 100.0 * (1.0 - iso_peak / base_peak) if base_peak > 0 else 0.0
    lines = [
        f"Peak infectious without isolation = {base_peak:.1f}",
        f"Peak infectious with isolation = {iso_peak:.1f}",
        f"Reduction of the infectious peak = {reduction:.2f}%",
        f"Isolated susceptibles at day {model.days} = {model.Sq[-1]:.1f}",
        f"Isolated exposed at day {model.days} = {model.Eq[-1]:.1f}",
    ]
    validations = [check_result_consistency(
        {"S": model.S, "E": model.E, "I": model.I, "Sq": model.Sq,
         "Eq": model.Eq, "H": model.H, "R": model.R},
        model.N, name="isolation SEIR")]
    return {"lines": lines, "reduction": reduction, "validations": validations}


def run_spatial(params: Dict[str, Any]) -> Dict[str, Any]:
    """Run the spatial Brownian model, save frames/time series and compare strategies."""
    cfg = params["spatial"]
    model = SpatialBrownianModel(cfg)
    interval = max(1, int(cfg.get("frame_interval", 10)))
    frame_days = list(range(0, model.days + 1, interval))
    result = model.run_simulation(snapshot_days=frame_days)
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = plot_spatial_frames(result["snapshots"], model.grid_size, FRAMES_DIR)
    strategies = compare_isolation_strategies(cfg, default_isolation_strategies())

    lines = [
        f"Individuals: {model.num_individuals}; grid {model.grid_size:g}x{model.grid_size:g}",
        f"Final counts: S={result['S'][-1]:.0f}, E={result['E'][-1]:.0f}, "
        f"I={result['I'][-1]:.0f}, R={result['R'][-1]:.0f}",
        f"Animation frames saved: {len(frames)}",
    ]
    for name, outcome in strategies.items():
        lines.append(f"Strategy {name}: peak infectious = {outcome['peak_infected']:.0f}, "
                     f"final size = {outcome['final_size']:.0f}, "
                     f"max isolated = {outcome['max_isolated']:.0f}")
    validations = [check_result_consistency(
        {"S": result["S"], "E": result["E"], "I": result["I"], "R": result["R"]},
        model.num_individuals, name="spatial model")]
    return {"lines": lines, "validations": validations, "strategies": strategies}


def run_analysis(params: Dict[str, Any]) -> Dict[str, Any]:
    """Sensitivity analysis and latent-period comparison on the SEIR model."""
    seir_cfg = params["seir"]
    sens_cfg = params["sensitivity"]
    rows = sensitivity_analysis(seir_cfg, sens_cfg["parameters"], sens_cfg["variations"])
    write_sensitivity_csv(rows, RESULTS_DIR / "sensitivity_analysis.csv")
    write_sensitivity_summary(rows, RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent_rows = latent_period_comparison(seir_cfg, RESULTS_DIR / "latent_period_comparison.txt")

    baseline = rows[0]
    lines = [
        f"Sensitivity baseline peak infected = {baseline.peak_infected:.2f}",
        f"Parameters analysed: {', '.join(sens_cfg['parameters'])}",
    ]
    if len(latent_rows) == 2:
        lines.append(f"Latent-period study: peak without E-infectiousness = "
                     f"{latent_rows[0].peak_infected:.2f}, with = "
                     f"{latent_rows[1].peak_infected:.2f}")
    return {"lines": lines}


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Markov chain epidemic models with Brownian motion extension.")
    parser.add_argument("--config", type=Path, default=PARAMETER_FILE,
                        help="JSON file with model parameters")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point; returns 0 when every step succeeded, 1 otherwise."""
    args = _parse_args(argv)
    setup_logging(log_file=None)
    params = load_parameters(args.config)

    project = Project(backup_enabled=bool(params.get("backup_enabled", True)))
    project.prepare()
    if project.backup_enabled and OUTPUT_DIR.exists():
        backup_directory(OUTPUT_DIR, BACKUP_DIR)

    failures: List[str] = []
    validations: List[ValidationResult] = []

    classic = _guarded("classic models", failures, run_classic_models, params)
    real = _guarded("real-data pipeline", failures, run_real_data, params)
    isolation = _guarded("isolation model", failures, run_isolation, params)
    spatial = None
    if args.skip_spatial:
        logger.info("Spatial simulation skipped by command-line option")
    else:
        spatial = _guarded("spatial model", failures, run_spatial, params)
    analysis = _guarded("sensitivity and comparison", failures, run_analysis, params)

    for block in (classic, real, isolation, spatial):
        if block and block.get("validations"):
            validations.extend(block["validations"])
    validations.extend(check_parameter_validity(
        {k: v for k, v in params["seir"].items() if isinstance(v, (int, float))}))

    sections = []
    if classic:
        sections.append(("1. Model fit assessment", classic["lines"]))
    if real:
        sections.append(("2. Parameter estimation results", real["estimation_lines"]))
        sections.append(("3. Prediction accuracy analysis", real["accuracy_lines"]))
    else:
        sections.append(("2. Parameter estimation results",
                         ["Real data could not be loaded; see the log."]))
    if analysis:
        sections.append(("4. Sensitivity analysis results", analysis["lines"]))
    sections.append(("5. Model comparison conclusions",
                     real["accuracy_lines"][-1:] if real and real["accuracy_lines"] else []))
    if isolation:
        sections.append(("6. Isolation effect", isolation["lines"]))
    if spatial:
        sections.append(("7. Spatial Brownian simulation", spatial["lines"]))
    sections.append(("8. Validation checks",
                     [f"[{'PASS' if v.passed else 'FAIL'}] {v.check_type}: {v.message}"
                      for v in validations]))
    if failures:
        sections.append(("9. Failed steps", failures))
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)

    if failures:
        logger.error("Completed with failed steps: %s", ", ".join(failures))
        return 1
    logger.info("All steps completed; outputs are in %s", OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
