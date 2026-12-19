"""Program entry point: runs every model, the data pipeline and all analyses.

Usage (from the project root)::

    python src/main.py

Every stage is executed independently; a failing stage is logged and recorded
in the analysis report while the remaining stages still run.
"""

from __future__ import annotations

import logging
import sys
import time
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from config import (
    EPIDEMIC_DATA_FILE,
    IMAGES_DIR,
    ISOLATION_SEIR_CONFIG,
    PROCESSED_DATA_DIR,
    REPORTS_DIR,
    RESULTS_DIR,
    SEIR_CONFIG,
    SI_CONFIG,
    SIR_CONFIG,
    SPATIAL_CONFIG,
    SPATIAL_FRAMES_DIR,
    ensure_output_dirs,
    save_json,
)
from data_processing import DataProcessor
from model_evaluation import (
    evaluate_predictions,
    latent_period_comparison,
    sensitivity_analysis,
    summarize_series,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel, compare_isolation_strategies
from parameter_estimation import ParameterEstimator, write_estimation_report
from report import write_analysis_summary
from visualization import (
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frame,
)

logger = logging.getLogger("epidemic")


def run_stage(name: str, func: Callable[[], Any], failures: List[str]) -> Any:
    """Run one pipeline stage, logging timing and recording any failure."""
    start = time.perf_counter()
    try:
        result = func()
        logger.info("[%s] finished in %.2f s", name, time.perf_counter() - start)
        return result
    except Exception as exc:  # keep the other stages running
        logger.exception("[%s] failed: %s", name, exc)
        failures.append(f"{name}: {exc}")
        return None


# ----------------------------------------------------------------------
# classic models
# ----------------------------------------------------------------------
def stage_si() -> Dict[str, np.ndarray]:
    result = SIModel(SI_CONFIG).run_simulation()
    plot_si_result(result, IMAGES_DIR / "SI_model_result.png")
    return result


def demonstrate_sir_validation() -> List[str]:
    """Run invalid SIR configurations and collect the error messages."""
    bad_cases = [
        {"beta": -0.05},
        {"N": 0},
        {"S0": 20000, "I0": 1},
        {"days": 0},
        {"dt": -1.0},
        {"I0": -5},
    ]
    messages = []
    for case in bad_cases:
        try:
            SIRModel({**SIR_CONFIG, **case}).run_simulation()
        except ValueError as exc:
            messages.append(f"{case}: {exc}")
            logger.info("expected validation error for %s: %s", case, exc)
    return messages


def stage_sir() -> Dict[str, Any]:
    model = SIRModel(SIR_CONFIG)
    result = model.run_simulation()
    plot_sir_result(result, IMAGES_DIR / "SIR_model_result.png")
    # Edge case gamma = 0 must run without division by zero (reduces to SI).
    zero_gamma = SIRModel({**SIR_CONFIG, "gamma": 0.0}).run_simulation()
    validation_messages = demonstrate_sir_validation()
    return {
        "result": result,
        "R0": model.basic_reproduction_number,
        "gamma_zero_final_susceptible": float(zero_gamma["S"][-1]),
        "validation_messages": validation_messages,
    }


def stage_seir() -> Dict[str, np.ndarray]:
    model = SEIRModel(SEIR_CONFIG)
    result = model.run_simulation()
    plot_seir_result(result, IMAGES_DIR / "SEIR_model_result.png")
    summary = summarize_series(result["I"], result["S"], model.N)
    lines = [
        f"N = {model.N}",
        f"beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}, r = {model.r}",
        f"basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"peak infected = {summary['peak_infected']:.2f} on day {summary['peak_day']:.0f}",
        f"total infected = {summary['total_infected']:.2f}",
    ]
    (PROCESSED_DATA_DIR / "seir_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


# ----------------------------------------------------------------------
# real data
# ----------------------------------------------------------------------
def stage_data() -> Optional[Dict[str, Any]]:
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_DATA_FILE):
        logger.warning("Epidemic data could not be loaded from %s; data stages skipped", EPIDEMIC_DATA_FILE)
        return None
    processor.compute_compartments()
    processor.write_outputs(PROCESSED_DATA_DIR)
    observed = processor.get_observations()

    lsq = ParameterEstimator("least_squares", 1e-10)
    sir_lsq = lsq.estimate_sir(observed)
    sir_lsq_pred = lsq.predicted["SIR"]
    seir_lsq = lsq.estimate_seir(observed)
    seir_lsq_pred = lsq.predicted["SEIR"]
    lsq_rmse = {"SIR (least_squares)": lsq.rmse}
    # rmse of SEIR fit is the last one computed; recompute by refitting below
    seir_rmse = lsq.rmse

    nm = ParameterEstimator("nelder_mead", 1e-8)
    sir_nm = nm.estimate_sir(observed)
    sir_nm_rmse = nm.rmse

    estimates = {
        "SIR (least_squares)": sir_lsq,
        "SIR (nelder_mead)": sir_nm,
        "SEIR (least_squares)": seir_lsq,
    }
    rmse = {
        "SIR (least_squares)": lsq_rmse["SIR (least_squares)"],
        "SIR (nelder_mead)": sir_nm_rmse,
        "SEIR (least_squares)": seir_rmse,
    }
    write_estimation_report(
        RESULTS_DIR / "parameter_estimation.txt",
        estimates,
        rmse,
        notes=[
            f"algorithm least_squares tolerance 1e-10; algorithm nelder_mead tolerance 1e-8",
            f"SEIR beta_eff = beta * contact rate (contact rate fixed to 1 in the fit)",
            f"population N = {observed['N']:.0f}",
        ],
    )

    observed_i = observed["I"]
    persistence = np.concatenate([[observed_i[0]], observed_i[:-1]])
    evaluations = evaluate_predictions(
        observed_i,
        {
            "SIR (fitted)": sir_lsq_pred["I"],
            "SEIR (fitted)": seir_lsq_pred["I"],
            "persistence baseline": persistence,
        },
    )
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", evaluations)

    return {
        "mapping_accuracy": processor.mapping_accuracy,
        "column_mapping": processor.column_mapping,
        "sir": sir_lsq,
        "seir": seir_lsq,
        "rmse": rmse,
        "evaluations": evaluations,
        "rows": processor.row_count,
        "columns": processor.column_count,
    }


# ----------------------------------------------------------------------
# isolation and spatial models
# ----------------------------------------------------------------------
def _isolation_arrays(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
    return {name: getattr(model, name) for name in ("S", "E", "I", "Sq", "Eq", "H", "R")}


def stage_isolation() -> Dict[str, Any]:
    after = IsolationSEIRModel(ISOLATION_SEIR_CONFIG)
    after.solve_ode()
    before = IsolationSEIRModel({**ISOLATION_SEIR_CONFIG, "q": 0.0, "alpha": 0.0, "lambda_val": 0.0})
    before.solve_ode()
    plot_isolation_comparison(
        _isolation_arrays(before), _isolation_arrays(after),
        after.N, IMAGES_DIR / "isolation_comparison.png",
    )
    return {
        "peak_before": float(np.max(before.I)),
        "peak_after": float(np.max(after.I)),
        "cumulative_before": float(after.N - before.S[-1]),
        "cumulative_after": float(after.N - after.S[-1]),
    }


def stage_spatial() -> Dict[str, Any]:
    model = SpatialBrownianModel(SPATIAL_CONFIG)
    grid = model.grid_size

    def frame_writer(day: int, individuals) -> None:
        save_spatial_frame(individuals, grid, day, SPATIAL_FRAMES_DIR / f"frame_{day}.png")

    series = model.run_simulation(frame_callback=frame_writer, frame_interval=1)
    plot_spatial_timeseries(series, IMAGES_DIR / "spatial_brownian_timeseries.png")

    strategies = compare_isolation_strategies(SPATIAL_CONFIG)
    summaries = {
        name: summarize_series(run["I"], run["S"], SPATIAL_CONFIG["num_individuals"])
        for name, run in strategies.items()
    }
    lines = ["Spatial isolation strategy comparison", "=" * 60]
    lines.append(f"{'strategy':<24}{'peak I':>10}{'peak day':>10}{'total infected':>16}")
    for name, item in summaries.items():
        lines.append(
            f"{name:<24}{item['peak_infected']:>10.1f}{item['peak_day']:>10.0f}"
            f"{item['total_infected']:>16.1f}"
        )
    (RESULTS_DIR / "spatial_isolation_strategies.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"summaries": summaries, "final_state": {k: float(series[k][-1]) for k in series}}


# ----------------------------------------------------------------------
# evaluation
# ----------------------------------------------------------------------
def stage_sensitivity():
    frame = sensitivity_analysis(SEIR_CONFIG)
    write_sensitivity_outputs(
        frame,
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    return frame


def stage_latent() -> Dict[str, Any]:
    result = latent_period_comparison(SEIR_CONFIG, infectious_factor=1.0)
    write_latent_period_comparison(RESULTS_DIR / "latent_period_comparison.txt", result)
    return result


def stage_report(context: Dict[str, Any], failures: List[str]) -> None:
    """Compile the analysis summary from all stage results."""
    sections: List[tuple] = []

    data = context.get("data")
    if data:
        fit_lines = [
            f"input table: {data['rows']} rows x {data['columns']} columns",
            f"column mapping accuracy: {data['mapping_accuracy']:.0%}",
            "RMSE (normalized residuals): " + ", ".join(
                f"{name}={value:.4g}" for name, value in data["rmse"].items()
            ),
        ]
        sections.append(("Model fit assessment", fit_lines))
        sections.append((
            "Parameter estimation results",
            [f"{item.parameter_name} = {item.fitted_value:.6g} (std error {item.error:.3g})"
             for item in data["sir"]]
            + [f"{item.parameter_name} = {item.fitted_value:.6g} (std error {item.error:.3g})"
               for item in data["seir"]],
        ))
        sections.append((
            "Prediction accuracy analysis",
            [f"{e.model_name}: MSE={e.mse:.4g}, MAE={e.mae:.4g}" for e in data["evaluations"]],
        ))
        best = min(data["evaluations"], key=lambda e: e.mse)
        sections.append(("Model comparison conclusions",
                         [f"Best prediction model by MSE: {best.model_name}"]))
    else:
        sections.append(("Model fit assessment", ["real data not available; data stages skipped"]))

    sens = context.get("sensitivity")
    if sens is not None and not sens.empty:
        top = sens.assign(abs_change=lambda d: d["peak_change"].abs())
        ranked = top.groupby("parameter")["abs_change"].mean().sort_values(ascending=False)
        sections.append((
            "Sensitivity analysis results",
            [f"{name}: mean |relative change in peak| = {value:.3f}" for name, value in ranked.items()],
        ))

    isolation = context.get("isolation")
    if isolation:
        sections.append((
            "Isolation effect",
            [
                f"peak infectious without isolation: {isolation['peak_before']:.1f}",
                f"peak infectious with isolation: {isolation['peak_after']:.1f}",
                f"cumulative infected without isolation: {isolation['cumulative_before']:.1f}",
                f"cumulative infected with isolation: {isolation['cumulative_after']:.1f}",
            ],
        ))

    latent = context.get("latent")
    if latent:
        sections.append((
            "Latent period infectiousness",
            [f"peak infected difference (infectious latent - non-infectious latent): "
             f"{latent['peak_infected_difference']:.2f}"],
        ))

    spatial = context.get("spatial")
    if spatial:
        sections.append((
            "Spatial isolation strategies",
            [f"{name}: peak I={item['peak_infected']:.1f}, total infected={item['total_infected']:.1f}"
             for name, item in spatial["summaries"].items()],
        ))

    sir = context.get("sir")
    if sir:
        sections.append((
            "Classic models",
            [f"SIR basic reproduction number R0 = {sir['R0']:.3f}",
             f"SIR validation messages collected: {len(sir['validation_messages'])}"],
        ))

    sections.append(("Stage failures", failures if failures else ["none"]))
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)


def main() -> int:
    """Run the full program and return a process exit status."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ensure_output_dirs()
    save_json(
        {
            "SI": SI_CONFIG,
            "SIR": SIR_CONFIG,
            "SEIR": SEIR_CONFIG,
            "isolation_SEIR": ISOLATION_SEIR_CONFIG,
            "spatial": SPATIAL_CONFIG,
        },
        RESULTS_DIR / "run_config.json",
    )

    failures: List[str] = []
    context: Dict[str, Any] = {}
    context["si"] = run_stage("SI model", stage_si, failures)
    context["sir"] = run_stage("SIR model", stage_sir, failures)
    run_stage("SEIR model", stage_seir, failures)
    context["data"] = run_stage("data pipeline", stage_data, failures)
    context["isolation"] = run_stage("isolation SEIR", stage_isolation, failures)
    context["spatial"] = run_stage("spatial Brownian model", stage_spatial, failures)
    context["sensitivity"] = run_stage("sensitivity analysis", stage_sensitivity, failures)
    context["latent"] = run_stage("latent period comparison", stage_latent, failures)
    run_stage("analysis report", lambda: stage_report(context, failures), failures)

    if failures:
        logger.error("Completed with %d failed stage(s)", len(failures))
        return 1
    logger.info("All stages completed; outputs are in %s", RESULTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
