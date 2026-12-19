"""Main entry point: runs the classic models, the data pipeline, the isolation
and spatial models, the evaluation analyses and writes the analysis report.

Usage:  python src/main.py
"""
from __future__ import annotations

import logging
import sys
from typing import Any, Callable, Dict

import numpy as np

from analysis import (
    evaluate_models,
    latent_period_comparison,
    sensitivity_analysis,
    spatial_isolation_strategies,
)
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator
from reporting import (
    build_analysis_summary,
    write_latent_comparison,
    write_model_comparison,
    write_parameter_estimation,
    write_seir_summary,
    write_sensitivity_summary,
    write_spatial_strategies,
    write_text,
)
from settings import (
    CONFIG_FILE,
    IMAGES_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    ensure_directories,
    load_config,
    save_config,
)
from validation import (
    check_parameters,
    check_population_balance,
    check_raw_table,
    summarize_results,
)
from visualization import (
    plot_isolation_comparison,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")


def setup_logging(level: int = logging.INFO) -> None:
    """Configure console logging for the whole program."""
    logging.basicConfig(level=level,
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


def run_stage(name: str, func: Callable[..., None], config: Dict[str, Any],
              context: Dict[str, Any]) -> None:
    """Run one pipeline stage; failures are logged and recorded, not raised."""
    logger.info("=== Stage: %s ===", name)
    try:
        func(config, context)
    except Exception:  # keep the remaining stages running
        logger.exception("Stage '%s' failed; continuing with the remaining stages", name)
        context.setdefault("failed_stages", []).append(name)


# ---------------------------------------------------------------- stages
def stage_classic_models(config: Dict[str, Any], context: Dict[str, Any]) -> None:
    """SI, SIR and SEIR simulations with plots and the SEIR summary."""
    si_result = SIModel(config["si"]).run_simulation()
    plot_si_model(si_result, IMAGES_DIR / "SI_model_result.png")
    _check_sim(si_result, config["si"]["N"], ("S", "I"), "SI")

    sir_model = SIRModel(config["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, IMAGES_DIR / "SIR_model_result.png")
    _check_sim(sir_result, sir_model.N, ("S", "I", "R"), "SIR")

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DATA_DIR / "seir_summary.txt", seir_result, seir_model)
    _check_sim(seir_result, seir_model.N, ("S", "E", "I", "R"), "SEIR")

    context["classic"] = {
        "sir_R0": sir_model.basic_reproduction_number,
        "seir_R0": float(seir_result["R0_basic"]),
    }

    # Unusual parameter values must be handled without crashing the program.
    edge_notes = []
    for label, overrides in (("zero recovery rate (gamma=0)", {"gamma": 0.0}),
                             ("negative transmission rate (beta=-0.05)", {"beta": -0.05})):
        try:
            SIRModel({**config["sir"], **overrides}).run_simulation()
            edge_notes.append(f"{label}: accepted")
        except ValueError as exc:
            logger.warning("Handled invalid SIR input (%s): %s", label, exc)
            edge_notes.append(f"{label}: rejected with ValueError ({exc})")
    context["edge_cases"] = edge_notes


def stage_data_pipeline(config: Dict[str, Any], context: Dict[str, Any]) -> None:
    """Load the Excel data, derive S/E/I/R, estimate parameters and evaluate."""
    data_cfg = config["data"]
    processor = DataProcessor(population=data_cfg["population"],
                              latent_window=data_cfg["latent_window"])
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.error("Real data unavailable; data-based analyses skipped")
        return
    table = processor.raw_data
    checks = check_raw_table(table, data_cfg["expected_rows"],
                             ("date", "cumulative_confirmed",
                              "cumulative_deaths", "cumulative_recovered"))
    logger.info("Data validation: %s", summarize_results(checks))

    compartments = processor.compute_compartments()
    processor.save_processed(PROCESSED_DATA_DIR)
    population = processor.population
    balance = check_population_balance(compartments, population, tolerance=1e-6,
                                       label="daily data compartments")
    logger.info("Compartment consistency: %s", summarize_results(balance))

    t = np.arange(len(processor.dates), dtype=float)
    est = config["estimation"]
    estimator = ParameterEstimator(method=est["method"], tolerance=est["tolerance"],
                                   max_iterations=est["max_iterations"])
    sir_outcome = estimator.fit_sir(t, compartments["I"], compartments["R"], population)
    seir_outcome = estimator.fit_seir(t, compartments["E"], compartments["I"],
                                      compartments["R"], population)
    write_parameter_estimation(
        RESULTS_DIR / "parameter_estimation.txt", [sir_outcome, seir_outcome],
        data_info={"source": str(RAW_DATA_FILE), "rows": len(t), "population": population},
    )
    evaluations = evaluate_models(t, compartments["I"], compartments["R"],
                                  sir_outcome, seir_outcome, population)
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", evaluations)

    context["data_info"] = {
        "rows": len(t), "source": str(RAW_DATA_FILE),
        "mapping": [f"{m.standard_field_name}<-{m.source_column_name}"
                    for m in processor.field_mappings],
    }
    context["estimation"] = [sir_outcome, seir_outcome]
    context["evaluations"] = evaluations


def stage_isolation(config: Dict[str, Any], context: Dict[str, Any]) -> None:
    """Compare the seven-state model with and without isolation (q = 0 baseline)."""
    iso_cfg = config["isolation"]
    baseline_model = IsolationSEIRModel({**iso_cfg, "q": 0.0})
    baseline_model.solve_ode()
    isolated_model = IsolationSEIRModel(iso_cfg)
    isolated_model.solve_ode()
    baseline = baseline_model.results()
    isolated = isolated_model.results()
    plot_isolation_comparison(baseline, isolated, IMAGES_DIR / "isolation_comparison.png")
    peak_b = float(np.max(baseline["I"]))
    peak_i = float(np.max(isolated["I"]))
    reduction = 100.0 * (peak_b - peak_i) / peak_b if peak_b > 0 else 0.0
    context["isolation"] = {
        "peak_baseline": peak_b, "peak_isolated": peak_i, "reduction_pct": reduction,
        "final_removed_baseline": float(baseline["R"][-1]),
        "final_removed_isolated": float(isolated["R"][-1]),
    }


def stage_spatial(config: Dict[str, Any], context: Dict[str, Any]) -> None:
    """Spatial Brownian simulation, frames, time series and isolation strategies."""
    spatial_cfg = config["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation()
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    plot_spatial_frames(model.frames, SPATIAL_FRAMES_DIR, model.grid_size)
    _check_sim(result, model.population_count, ("S", "E", "I", "R"), "spatial")
    rows = spatial_isolation_strategies(spatial_cfg, config["analysis"]["strategy_seeds"])
    write_spatial_strategies(RESULTS_DIR / "spatial_isolation_strategies.txt", rows)
    context["spatial_rows"] = rows


def stage_evaluation(config: Dict[str, Any], context: Dict[str, Any]) -> None:
    """Sensitivity analysis and latent-period infectiousness comparison."""
    _df, lines = sensitivity_analysis(
        config["seir"], config["sensitivity"]["perturbation_percent"],
        RESULTS_DIR / "sensitivity_analysis.csv")
    write_sensitivity_summary(RESULTS_DIR / "sensitivity_analysis_summary.txt", lines)
    context["sensitivity_lines"] = lines

    rows = latent_period_comparison(config["seir"],
                                    config["latent_comparison"]["latent_infectiousness"])
    write_latent_comparison(RESULTS_DIR / "latent_period_comparison.txt", rows)
    context["latent_rows"] = rows


def stage_report(config: Dict[str, Any], context: Dict[str, Any]) -> None:
    """Write output/reports/analysis_summary.txt."""
    lines = build_analysis_summary(context)
    write_text(REPORTS_DIR / "analysis_summary.txt", lines)


def _check_sim(result: Dict[str, Any], population: float, keys, label: str) -> None:
    """Run consistency checks on a simulation result."""
    arrays = {k: result[k] for k in keys}
    checks = check_population_balance(arrays, float(population), label=label)
    logger.info("%s consistency: %s", label, summarize_results(checks))


def main() -> int:
    """Run the full program. Returns 0 (failed stages are reported in the summary)."""
    setup_logging()
    ensure_directories()
    config = load_config(CONFIG_FILE)
    try:
        save_config(config, CONFIG_FILE)
    except OSError as exc:
        logger.warning("Could not write configuration file: %s", exc)

    param_checks = check_parameters(
        {"beta": config["seir"]["beta"], "sigma": config["seir"]["sigma"],
         "gamma": config["seir"]["gamma"]},
        positive=("sigma", "gamma"), non_negative=("beta",))
    logger.info("SEIR parameter validity: %s", summarize_results(param_checks))

    context: Dict[str, Any] = {"failed_stages": []}
    run_stage("classic models", stage_classic_models, config, context)
    run_stage("data pipeline", stage_data_pipeline, config, context)
    run_stage("isolation SEIR", stage_isolation, config, context)
    run_stage("spatial Brownian model", stage_spatial, config, context)
    run_stage("sensitivity and latent period", stage_evaluation, config, context)
    run_stage("analysis report", stage_report, config, context)
    logger.info("Program finished. Failed stages: %s",
                ", ".join(context["failed_stages"]) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
