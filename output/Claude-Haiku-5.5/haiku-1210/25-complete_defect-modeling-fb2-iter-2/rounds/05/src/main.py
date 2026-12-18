"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py

Each step is isolated: a failing step is logged and the remaining steps still
run. The exit status is 0 only if every step succeeded.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_period,
    evaluate_predictions,
    write_latent_period_comparison,
    write_model_comparison,
)
from models._common import check_number
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (
    EstimationResult,
    ParameterEstimator,
    params_as_dict,
    write_estimation_report,
)
from report import write_analysis_summary
from sensitivity import (
    run_seir_sensitivity,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from settings import (
    HUBEI_POPULATION,
    IMAGES_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    ensure_output_dirs,
    resolve_configuration,
    write_configuration,
)
from validation import (
    check_dataset_integrity,
    check_result_consistency,
)
from visualization import (
    SpatialFrameRecorder,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")


def _run_step(name: str, function: Callable[..., Any], *args: Any) -> Tuple[bool, Any]:
    """Run one pipeline step; return (success, result) and log failures."""
    logger.info("=== %s ===", name)
    try:
        return True, function(*args)
    except Exception:  # keep going with the remaining steps
        logger.exception("step '%s' failed", name)
        return False, None


def _write_seir_summary(model: SEIRModel, result: Dict[str, object], path) -> None:
    """Write a short text summary of the SEIR run to the data directory."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infectious))
    lines = [
        "SEIR model summary",
        "==================",
        f"Population N: {model.N}",
        f"beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}",
        f"Simulation length: {model.days} days",
        f"Basic reproduction number R0 = beta/gamma: {result['R0_basic']:.6g}",
        f"Peak infectious: {infectious[peak_index]:.6g} at day {peak_index}",
        f"Final recovered: {float(np.asarray(result['R'])[-1]):.6g}",
        f"Final susceptible: {float(np.asarray(result['S'])[-1]):.6g}",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def run_classic_models(configs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Run SI, SIR and SEIR simulations and draw their figures (PRD 2.1)."""
    si_model = SIModel(configs["SI"])
    si_result = si_model.run_simulation()
    issues = check_result_consistency(si_result, ["S", "I"], total=si_model.N)
    _log_issues("SI", issues)
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(configs["SIR"])
    sir_result = sir_model.run_simulation()
    logger.info("SIR basic reproduction number R0 = %.4g", sir_model.basic_reproduction_number)
    issues = check_result_consistency(sir_result, ["S", "I", "R"], total=sir_model.N)
    _log_issues("SIR", issues)
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")

    seir_model = SEIRModel(configs["SEIR"])
    seir_result = seir_model.run_simulation()
    issues = check_result_consistency(seir_result, ["S", "E", "I", "R"], total=seir_model.N)
    _log_issues("SEIR", issues)
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    _write_seir_summary(seir_model, seir_result, PROCESSED_DATA_DIR / "seir_summary.txt")
    return {"SI": si_result, "SIR": sir_result, "SEIR": seir_result}


def _log_issues(name: str, issues) -> None:
    """Log consistency or validation issues without stopping the run."""
    for issue in issues:
        logger.warning("%s consistency check: %s", name, issue)


def run_data_pipeline() -> Optional[pd.DataFrame]:
    """Load the Excel data, validate it and write the daily S/E/I/R files (PRD 2.2)."""
    processor = DataProcessor(population=HUBEI_POPULATION)
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.error("could not load %s; data-driven steps are skipped", RAW_DATA_FILE)
        return None
    for issue in check_dataset_integrity(
        processor.raw_data, source_columns=processor.column_count
    ):
        logger.warning("data integrity: %s", issue)
    processed = processor.preprocess()
    for note in processor.cleaning_notes:
        logger.warning("data cleaning: %s", note)
    processor.save_processed(PROCESSED_DATA_DIR)
    return processed


def run_parameter_estimation(processed: pd.DataFrame) -> Dict[str, EstimationResult]:
    """Fit SI, SIR and SEIR models to the processed data (PRD 2.2)."""
    tolerance = 1e-8
    estimator = ParameterEstimator(algorithm="least_squares", convergence_tolerance=tolerance)
    results = estimator.estimate_all(processed, HUBEI_POPULATION)
    write_estimation_report(
        results,
        RESULTS_DIR / "parameter_estimation.txt",
        algorithm=estimator.algorithm,
        tolerance=tolerance,
    )
    return results


def run_model_comparison(
    processed: pd.DataFrame, fits: Dict[str, EstimationResult]
) -> list:
    """Compare prediction errors of the fitted models (PRD 2.5)."""
    observed = processed["cumulative_confirmed"].to_numpy(dtype=float)
    predictions = {name: result.predicted["cumulative"] for name, result in fits.items()}
    evaluations = evaluate_predictions(observed, predictions)
    write_model_comparison(evaluations, RESULTS_DIR / "model_comparison.txt")
    return evaluations


def run_latent_period_comparison(
    processed: pd.DataFrame, fits: Dict[str, EstimationResult]
) -> Dict[str, Dict[str, float]]:
    """Compare SEIR runs with and without latent-period infectiousness (PRD 2.5)."""
    params = params_as_dict(fits["SEIR"])
    first = processed.iloc[0]
    e0 = int(round(float(first["E"])))
    i0 = max(int(round(float(first["I"]))), 1)
    r0 = int(round(float(first["R"])))
    observed = processed["cumulative_confirmed"].to_numpy(dtype=float)
    base = {
        "N": HUBEI_POPULATION,
        "beta": params["beta"],
        "sigma": params["sigma"],
        "gamma": params["gamma"],
        "S0": HUBEI_POPULATION - e0 - i0 - r0,
        "E0": e0,
        "I0": i0,
        "R0": r0,
        "days": len(processed) - 1,
        "dt": 0.1,
    }
    comparison = compare_latent_period(base, observed=observed)
    write_latent_period_comparison(comparison, RESULTS_DIR / "latent_period_comparison.txt")
    return comparison


def run_isolation_study(configs: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
    """Compare the seven-state model with and without isolation (PRD 2.3)."""
    isolation_cfg = configs["ISOLATION"]
    baseline_cfg = dict(isolation_cfg, q=0.0, lambda_val=0.0, gamma=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(isolation_cfg)
    isolated.solve_ode()
    _log_issues(
        "isolation baseline",
        [] if baseline.max_mass_error < 1.0 else ["population not conserved"],
    )
    _log_issues(
        "isolation",
        [] if isolated.max_mass_error < 1.0 else ["population not conserved"],
    )
    plot_isolation_comparison(baseline, isolated, IMAGES_DIR / "isolation_comparison.png")

    peak_base = float(np.max(baseline.I))
    peak_iso = float(np.max(isolated.I))
    cum_base = float(baseline.cumulative_infected()[-1])
    cum_iso = float(isolated.cumulative_infected()[-1])
    reduction = 100.0 * (peak_base - peak_iso) / peak_base if peak_base > 0 else 0.0
    return {
        "peak_infectious_without_isolation": peak_base,
        "peak_infectious_with_isolation": peak_iso,
        "cumulative_infected_without_isolation": cum_base,
        "cumulative_infected_with_isolation": cum_iso,
        "peak_reduction_percent": reduction,
    }


def run_spatial_study(configs: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
    """Run the spatial Brownian model with and without isolation (PRD 2.4)."""
    spatial_cfg = configs["SPATIAL"]
    no_isolation_cfg = dict(spatial_cfg, v1=0.0, v2=0.0)
    baseline = SpatialBrownianModel(no_isolation_cfg).run_simulation()

    recorder = SpatialFrameRecorder(
        SPATIAL_FRAMES_DIR,
        grid_size=float(spatial_cfg["grid_size"]),
        interval=5,
    )
    isolated_model = SpatialBrownianModel(spatial_cfg)
    isolated = isolated_model.run_simulation(frame_callback=recorder)
    logger.info("saved %d spatial frames", len(recorder.frames))

    population = float(isolated_model.num_individuals)
    issues = check_result_consistency(
        isolated, ["S", "E", "I", "R"], total=population
    )
    _log_issues("spatial", issues)
    plot_spatial_timeseries(
        {"without isolation": baseline, "with isolation": isolated},
        IMAGES_DIR / "spatial_brownian_timeseries.png",
    )

    peak_base = float(np.max(baseline["I"]))
    peak_iso = float(np.max(isolated["I"]))
    cum_base = population - float(baseline["S"][-1])
    cum_iso = population - float(isolated["S"][-1])
    reduction = 100.0 * (peak_base - peak_iso) / peak_base if peak_base > 0 else 0.0
    return {
        "peak_infectious_without_isolation": peak_base,
        "peak_infectious_with_isolation": peak_iso,
        "cumulative_infected_without_isolation": cum_base,
        "cumulative_infected_with_isolation": cum_iso,
        "peak_reduction_percent": reduction,
        "frames_saved": float(len(recorder.frames)),
    }


def run_sensitivity_analysis(configs: Dict[str, Dict[str, Any]]) -> list:
    """Run the SEIR sensitivity analysis and write CSV and summary (PRD 2.5)."""
    frame = run_seir_sensitivity(configs["SEIR"])
    write_sensitivity_csv(frame, RESULTS_DIR / "sensitivity_analysis.csv")
    return write_sensitivity_summary(frame, RESULTS_DIR / "sensitivity_analysis_summary.txt")


def write_report(
    fits: Optional[Dict[str, EstimationResult]],
    evaluations: Optional[list],
    sensitivity_lines: Optional[list],
    isolation: Optional[Dict[str, float]],
    spatial: Optional[Dict[str, float]],
    latent: Optional[Dict[str, Dict[str, float]]],
    processed: Optional[pd.DataFrame],
) -> None:
    """Write the analysis summary (PRD 2.6)."""
    data_notes = None
    if processed is not None:
        data_notes = [f"rows processed: {len(processed)}"]
    write_analysis_summary(
        REPORTS_DIR / "analysis_summary.txt",
        estimation=fits,
        evaluations=evaluations,
        sensitivity_lines=sensitivity_lines,
        isolation=isolation,
        spatial=spatial,
        latent=latent,
        data_notes=data_notes,
    )


def main() -> int:
    """Run the full project pipeline. Returns the process exit status."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    ensure_output_dirs()
    configs = resolve_configuration()
    write_configuration(configs)

    failures = 0

    ok, _ = _run_step("classic models", run_classic_models, configs)
    failures += not ok

    ok, processed = _run_step("data pipeline", run_data_pipeline)
    failures += not ok

    fits = None
    evaluations = None
    latent = None
    if processed is not None:
        ok, fits = _run_step("parameter estimation", run_parameter_estimation, processed)
        failures += not ok
        if fits:
            ok, evaluations = _run_step("model comparison", run_model_comparison, processed, fits)
            failures += not ok
            ok, latent = _run_step(
                "latent period comparison", run_latent_period_comparison, processed, fits
            )
            failures += not ok
    else:
        logger.warning("data-driven steps skipped because no data was loaded")

    ok, isolation = _run_step("isolation study", run_isolation_study, configs)
    failures += not ok

    ok, spatial = _run_step("spatial study", run_spatial_study, configs)
    failures += not ok

    ok, sensitivity_lines = _run_step("sensitivity analysis", run_sensitivity_analysis, configs)
    failures += not ok

    ok, _ = _run_step(
        "analysis report",
        write_report,
        fits,
        evaluations,
        sensitivity_lines,
        isolation,
        spatial,
        latent,
        processed,
    )
    failures += not ok

    if failures:
        logger.error("finished with %d failed step(s)", failures)
        return 1
    logger.info("all steps completed; outputs are in %s", PROCESSED_DATA_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
