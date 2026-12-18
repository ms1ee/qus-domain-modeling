"""Main entry point: runs every module of the PRD and writes all outputs.

Usage (from the project root):
    python src/main.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import data_processing  # noqa: E402
import model_evaluation  # noqa: E402
import parameter_estimation  # noqa: E402
import plotting  # noqa: E402
from file_utils import write_lines  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from report import write_analysis_report  # noqa: E402

logger = logging.getLogger("epidemic")


def _run_step(name: str, func, *args, **kwargs):
    """Run one pipeline step; a failure is logged and the program continues."""
    logger.info("=== %s ===", name)
    try:
        return func(*args, **kwargs)
    except Exception:  # keep the remaining modules running
        logger.exception("Step '%s' failed", name)
        return None


def run_si() -> Dict[str, object]:
    model = SIModel(config.SI_CONFIG)
    result = model.run_simulation()
    plotting.plot_si(result, config.IMAGES_DIR / "SI_model_result.png")
    return result


def run_sir() -> Dict[str, object]:
    model = SIRModel(config.SIR_CONFIG)
    result = model.run_simulation()
    plotting.plot_sir(
        result, config.IMAGES_DIR / "SIR_model_result.png", model.basic_reproduction_number
    )
    logger.info("SIR basic reproduction number R0 = %.4f", model.basic_reproduction_number)

    # Edge case: gamma = 0 is valid and reduces the SIR model to the SI model.
    edge_model = SIRModel(dict(config.SIR_CONFIG, gamma=0.0))
    edge_model.run_simulation()
    logger.info("gamma=0 edge case handled; R0 = %s", edge_model.basic_reproduction_number)

    # Demonstrate the parameter anomaly detection with invalid inputs.
    invalid_cases = [
        {"beta": -0.05},
        {"gamma": -0.1},
        {"N": 0},
        {"S0": 9000.0},
        {"days": 0},
        {"dt": 2.0},
    ]
    for override in invalid_cases:
        try:
            SIRModel(dict(config.SIR_CONFIG, **override))
            logger.warning("invalid SIR parameters %s were not detected", override)
        except ValueError as exc:
            logger.info("Rejected SIR parameters %s: %s", override, exc)
    return result


def run_seir() -> Dict[str, object]:
    model = SEIRModel(config.SEIR_CONFIG)
    result = model.run_simulation()
    plotting.plot_seir(result, config.IMAGES_DIR / "SEIR_model_result.png")
    stats = model_evaluation.summarize_trajectory(result, model.N)
    lines = [
        "SEIR model summary",
        "=" * 20,
        f"Basic reproduction number R0: {model.basic_reproduction_number:.4f}",
        f"Peak infectious: {stats['peak_infectious']:.4f} on day {stats['peak_day']:.0f}",
        f"Final epidemic size: {stats['final_size']:.4f}",
    ]
    write_lines(config.PROCESSED_DATA_DIR / "seir_summary.txt", lines)
    return result


def run_data_pipeline() -> Optional[Dict[str, object]]:
    processor = data_processing.DataProcessor()
    if not processor.load_raw_data(config.EPIDEMIC_EXCEL_PATH):
        logger.error("Real-data modelling skipped: data could not be loaded")
        processor.write_mapping_log(config.PROCESSED_DATA_DIR / "column_mapping_log.txt")
        return None
    processor.save_raw_csv(config.PROCESSED_DATA_DIR / "raw_epidemic_data.csv")
    processed = processor.compute_compartments(
        population=config.POPULATION_HUBEI, incubation_days=config.INCUBATION_DAYS
    )
    processor.write_standard_files(processed, config.PROCESSED_DATA_DIR)
    processor.write_mapping_log(config.PROCESSED_DATA_DIR / "column_mapping_log.txt")
    logger.info("Column mapping accuracy: %.0f%%", processor.mapping_accuracy * 100)
    return {"processor": processor, "processed": processed}


def run_estimation(processed) -> tuple:
    population = float(config.POPULATION_HUBEI)
    observed_e = processed["E"].to_numpy(dtype=float)
    observed_i = processed["I"].to_numpy(dtype=float)
    observed_r = processed["R"].to_numpy(dtype=float)
    dt = float(config.SIR_CONFIG["dt"])
    sir_fit = parameter_estimation.fit_sir(observed_i, observed_r, population, dt=dt)
    seir_fit = parameter_estimation.fit_seir(
        observed_e, observed_i, observed_r, population, dt=dt
    )
    parameter_estimation.write_estimation_report(
        [sir_fit, seir_fit], config.RESULTS_DIR / "parameter_estimation.txt"
    )
    return sir_fit, seir_fit


def run_model_comparison(processed, sir_fit, seir_fit) -> List[object]:
    observed_i = processed["I"].to_numpy(dtype=float)
    observed_r = processed["R"].to_numpy(dtype=float)
    predictions = {"SIR": sir_fit.predicted, "SEIR": seir_fit.predicted}
    return model_evaluation.compare_models(
        observed_i, observed_r, predictions, config.RESULTS_DIR / "model_comparison.txt"
    )


def run_sensitivity():
    return model_evaluation.run_sensitivity_analysis(
        config.SEIR_CONFIG,
        output_csv=config.RESULTS_DIR / "sensitivity_analysis.csv",
        summary_path=config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )


def run_latent_period():
    return model_evaluation.latent_period_comparison(
        config.SEIR_CONFIG, config.RESULTS_DIR / "latent_period_comparison.txt"
    )


def run_isolation() -> Dict[str, float]:
    isolated_model = IsolationSEIRModel(config.ISOLATION_CONFIG)
    isolated_model.solve_ode()
    baseline_config = dict(
        config.ISOLATION_CONFIG, q=0.0, lambda_val=0.0, alpha=0.0, deltaH=0.0
    )
    baseline_model = IsolationSEIRModel(baseline_config)
    baseline_model.solve_ode()

    baseline = {
        "time": baseline_model.time, "I": baseline_model.I,
        "S": baseline_model.S, "R": baseline_model.R,
    }
    isolated = {
        "time": isolated_model.time, "I": isolated_model.I, "S": isolated_model.S,
        "R": isolated_model.R, "Sq": isolated_model.Sq, "Eq": isolated_model.Eq,
        "H": isolated_model.H,
    }
    plotting.plot_isolation_comparison(
        baseline, isolated, config.IMAGES_DIR / "isolation_comparison.png"
    )
    population = float(config.ISOLATION_CONFIG["N"])
    summary = {
        "peak_I_without_isolation": float(baseline_model.I.max()),
        "peak_I_with_isolation": float(isolated_model.I.max()),
        "total_infected_without_isolation": float(population - baseline_model.S[-1]),
        "total_infected_with_isolation": float(population - isolated_model.S[-1]),
        "isolated_susceptible_at_end": float(isolated_model.Sq[-1]),
        "isolated_exposed_at_end": float(isolated_model.Eq[-1]),
    }
    lines = ["Isolation mechanism comparison (7-state SEIR)", "=" * 46]
    lines.extend(f"{key}: {value:.4f}" for key, value in summary.items())
    write_lines(config.RESULTS_DIR / "isolation_effect.txt", lines)
    return summary


def run_spatial() -> Dict[str, object]:
    model = SpatialBrownianModel(config.SPATIAL_CONFIG)
    result = model.run_simulation(record_frames_every=10)
    plotting.plot_spatial_timeseries(
        result, config.IMAGES_DIR / "spatial_brownian_timeseries.png"
    )
    plotting.save_spatial_frames(
        result["frames"], config.SPATIAL_FRAMES_DIR, config.SPATIAL_CONFIG["grid_size"]
    )

    no_isolation_config = dict(config.SPATIAL_CONFIG, v1=0.0, v2=0.0)
    no_isolation = SpatialBrownianModel(no_isolation_config).run_simulation()
    population = float(config.SPATIAL_CONFIG["num_individuals"])
    summary = {
        "total_infected_with_isolation": population - float(result["S"][-1]),
        "total_infected_without_isolation": population - float(no_isolation["S"][-1]),
        "peak_infectious_with_isolation": float(result["I"].max()),
        "peak_infectious_without_isolation": float(no_isolation["I"].max()),
        "max_isolated_with_isolation": float(result["isolated"].max()),
    }
    lines = ["Spatial model isolation effect", "=" * 30]
    lines.extend(f"{key}: {value:.4f}" for key, value in summary.items())
    write_lines(config.RESULTS_DIR / "spatial_isolation_effect.txt", lines)
    return summary


def build_report_sections(
    data_info, si_result, sir_result, seir_result, fits, comparison, sensitivity,
    latent, isolation_summary, spatial_summary,
) -> Dict[str, List[str]]:
    """Collect human-readable report sections from the step results."""
    sections: Dict[str, List[str]] = {}
    if data_info:
        processor = data_info["processor"]
        sections["Data validation"] = [
            f"Column mapping accuracy: {processor.mapping_accuracy:.0%}",
            *[f"Mapping: {m.source_column} -> {m.standard_field} ({m.match_method})"
              for m in processor.column_mappings],
            *(processor.validation_issues or ["No integrity issues detected."]),
        ]
    else:
        sections["Data validation"] = ["Real data could not be loaded."]

    fit_lines = []
    if si_result is not None:
        fit_lines.append("SI model: deterministic run completed (no data fit).")
    if sir_result is not None:
        fit_lines.append("SIR model: validated and simulated (R0 = beta/gamma).")
    if seir_result is not None:
        fit_lines.append("SEIR model: simulated with PRD parameters.")
    sections["Model fit assessment"] = fit_lines or ["No model results available."]

    if fits:
        sir_fit, seir_fit = fits
        est_lines = []
        for fit in (sir_fit, seir_fit):
            est_lines.append(f"{fit.model_name} ({fit.method}), MSE={fit.mse:.4g}")
            est_lines.extend(
                f"  {e.parameter_name} = {e.fitted_value:.6g} (SE {e.error:.4g})"
                for e in fit.estimates
            )
        sections["Parameter estimation results"] = est_lines
    else:
        sections["Parameter estimation results"] = ["Estimation skipped."]

    if comparison:
        sections["Prediction accuracy analysis"] = [
            f"{m.model_name}: MSE={m.mse:.4f}, MAE={m.mae:.4f}" for m in comparison
        ]
        best = min(comparison, key=lambda item: item.mse)
        sections["Model comparison conclusions"] = [
            f"Best model by MSE: {best.model_name}",
            "See results/model_comparison.txt for details.",
        ]
    else:
        sections["Prediction accuracy analysis"] = ["Prediction comparison skipped."]
        sections["Model comparison conclusions"] = ["Model comparison skipped."]

    if sensitivity is not None:
        sections["Sensitivity analysis results"] = [
            "Sensitivity analysis written to results/sensitivity_analysis.csv",
            "Summary in results/sensitivity_analysis_summary.txt",
        ]
    else:
        sections["Sensitivity analysis results"] = ["Sensitivity analysis skipped."]

    iso_lines = []
    if latent:
        for label, stats in latent.items():
            iso_lines.append(f"Latent period [{label}]: final size={stats['final_size']:.2f}")
    if isolation_summary:
        iso_lines.append(
            f"Isolation: peak I {isolation_summary['peak_I_without_isolation']:.1f} -> "
            f"{isolation_summary['peak_I_with_isolation']:.1f}"
        )
    if spatial_summary:
        iso_lines.append(
            f"Spatial: total infected with isolation "
            f"{spatial_summary['total_infected_with_isolation']:.0f} vs without "
            f"{spatial_summary['total_infected_without_isolation']:.0f}"
        )
    sections["Isolation and spatial analysis"] = iso_lines or ["No isolation analysis."]
    return sections


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the full pipeline; returns 0 on completion."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.ensure_output_dirs()
    config.save_json_config(config.CONFIG_DIR / "model_parameters.json", config.ALL_CONFIGS)

    si_result = _run_step("SI model", run_si)
    sir_result = _run_step("SIR model", run_sir)
    seir_result = _run_step("SEIR model", run_seir)

    data_info = _run_step("data pipeline", run_data_pipeline)
    fits = None
    comparison = None
    if data_info:
        fits = _run_step("parameter estimation", run_estimation, data_info["processed"])
        if fits:
            comparison = _run_step(
                "model comparison", run_model_comparison, data_info["processed"], *fits
            )

    sensitivity = _run_step("sensitivity analysis", run_sensitivity)
    latent = _run_step("latent period comparison", run_latent_period)
    isolation_summary = _run_step("isolation model", run_isolation)
    spatial_summary = _run_step("spatial model", run_spatial)

    sections = build_report_sections(
        data_info, si_result, sir_result, seir_result, fits, comparison,
        sensitivity, latent, isolation_summary, spatial_summary,
    )
    _run_step(
        "analysis report",
        write_analysis_report,
        config.REPORTS_DIR / "analysis_summary.txt",
        "Analysis summary: Markov chain epidemic models and Brownian motion",
        sections,
    )
    logger.info("All steps finished; outputs are in %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
