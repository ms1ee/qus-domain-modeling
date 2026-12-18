"""Main entry point: runs every module of the study and writes all outputs.

Usage (from the project root):
    python src/main.py
"""

from __future__ import annotations

import logging
import sys

import numpy as np
import pandas as pd

import config
import visualization
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    compare_models,
    run_sensitivity_analysis,
    summarize_epidemic,
    write_model_comparison,
)
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir, write_estimation_report
from reporting import write_analysis_summary, write_lines
from validation import check_result_consistency

logger = logging.getLogger("main")


def run_basic_models(report: dict) -> None:
    """SI, SIR and SEIR simulations with their figures (PRD 2.1)."""
    lines = report.setdefault("Basic compartment models", [])

    si_model = SIModel()
    si_result = si_model.run_simulation()
    visualization.plot_si_model(si_result, config.IMAGE_DIR / "SI_model_result.png")
    lines.append(f"SI: infectious at day {si_model.simulation_days} = {si_result['I'][-1]:.2f}")

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    visualization.plot_sir_model(
        sir_result, config.IMAGE_DIR / "SIR_model_result.png", sir_model.basic_reproduction_number
    )
    lines.append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
        f"peak I = {sir_result['I'].max():.2f}, final R = {sir_result['R'][-1]:.2f}"
    )

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    visualization.plot_seir_model(seir_result, config.IMAGE_DIR / "SEIR_model_result.png")
    for issue in check_result_consistency(seir_result, seir_model.N):
        logger.warning("SEIR consistency: %s", issue)
    summary = summarize_epidemic(seir_result, seir_model.N)
    seir_lines = [
        "SEIR model summary (PRD parameters)",
        f"N={seir_model.N}, beta={seir_model.beta}, sigma={seir_model.sigma}, "
        f"gamma={seir_model.gamma}, days={seir_model.simulation_days}",
        f"R0_basic = beta/gamma = {seir_result['R0_basic']:.4f}",
        f"Peak infectious = {summary['peak_I']:.4f} on day {summary['peak_day']}",
        f"Final removed = {summary['final_R']:.4f}",
        f"Total infected = {summary['total_infected']:.4f}",
    ]
    write_lines(config.PROCESSED_DATA_DIR / "seir_summary.txt", seir_lines)
    lines.append(f"SEIR: R0_basic = {seir_result['R0_basic']:.3f}, "
                 f"peak I = {summary['peak_I']:.2f}")


def run_real_data_preprocessing(report: dict):
    """Load the Excel data and write s.txt, i.txt, r.txt, e.txt (PRD 2.2)."""
    lines = report.setdefault("Real data preprocessing", [])
    processor = DataProcessor()
    if not processor.load_raw_data(config.EXCEL_PATH):
        lines.append("Data file could not be loaded; real-data analysis skipped.")
        return None
    series = processor.compute_seir_series(config.HUBEI_POPULATION)
    processor.write_standard_files(config.PROCESSED_DATA_DIR, series)
    lines.append(f"Rows used: {len(series['date'])}; period {series['date'][0]} to {series['date'][-1]}")
    lines.append(f"Final active infectious I = {series['I'][-1]:.0f}, "
                 f"final removed R = {series['R'][-1]:.0f}")
    return series


def run_parameter_estimation(series: dict, report: dict):
    """Fit SIR and SEIR to the data and write the estimation report (PRD 2.2)."""
    lines = report.setdefault("Parameter estimation", [])
    population = config.HUBEI_POPULATION
    sir_fit = fit_sir(population, series["I"], series["R"])
    seir_fit = fit_seir(population, series["I"], series["R"])
    write_estimation_report(
        [sir_fit, seir_fit], config.RESULTS_DIR / "parameter_estimation.txt", population
    )
    for fit in (sir_fit, seir_fit):
        params = ", ".join(f"{p.name}={p.fitted_value:.4f}" for p in fit.parameters)
        lines.append(f"{fit.model}: {params}; RMSE={fit.rmse:.2f}; converged={fit.converged}")
    return sir_fit, seir_fit


def run_model_comparison(series: dict, fits, report: dict) -> None:
    """Compare prediction accuracy of the fitted models (PRD 2.5)."""
    lines = report.setdefault("Model comparison", [])
    predictions = {fit.model: (fit.predicted_I, fit.predicted_R) for fit in fits}
    rows = compare_models(series["I"], series["R"], predictions)
    conclusion = write_model_comparison(rows, config.RESULTS_DIR / "model_comparison.txt")
    for row in rows:
        lines.append(f"{row['model']}: MSE_total={row['MSE_total']:.4f}, "
                     f"MAE_total={row['MAE_total']:.4f}")
    lines.append(conclusion)


def _isolation_arrays(model: IsolationSEIRModel) -> dict:
    """Collect solved isolation-model arrays for plotting."""
    arrays = {key: getattr(model, key) for key in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    arrays["time"] = np.arange(len(model.I), dtype=float)
    return arrays


def run_isolation_study(report: dict) -> None:
    """Isolation SEIR with and without isolation measures (PRD 2.3)."""
    lines = report.setdefault("Isolation mechanism (seven-state SEIR)", [])
    isolated = IsolationSEIRModel(dict(ISOLATION_DEFAULTS))
    isolated.solve_ode()
    baseline = IsolationSEIRModel(dict(ISOLATION_DEFAULTS, q=0.0, alpha=0.0))
    baseline.solve_ode()

    base_arrays = _isolation_arrays(baseline)
    iso_arrays = _isolation_arrays(isolated)
    visualization.plot_isolation_comparison(
        base_arrays, iso_arrays, config.IMAGE_DIR / "isolation_comparison.png"
    )
    for issue in check_result_consistency(iso_arrays, isolated.N):
        logger.warning("Isolation model consistency: %s", issue)

    base_peak = float(np.max(baseline.I))
    iso_peak = float(np.max(isolated.I))
    base_total = float(isolated.N - baseline.S[-1] - baseline.Sq[-1])
    iso_total = float(isolated.N - isolated.S[-1] - isolated.Sq[-1])
    lines.append(f"Peak infectious without isolation = {base_peak:.2f}")
    lines.append(f"Peak infectious with isolation    = {iso_peak:.2f}")
    lines.append(f"Ever infected without isolation   = {base_total:.2f}")
    lines.append(f"Ever infected with isolation      = {iso_total:.2f}")
    lines.append(
        f"Isolation reduces peak infectious by {100 * (1 - iso_peak / max(base_peak, 1e-12)):.2f}%"
    )


def run_spatial_study(report: dict) -> None:
    """Spatial Brownian simulations for each isolation strategy (PRD 2.4)."""
    lines = report.setdefault("Spatial Brownian model", [])
    records_by_strategy = {}
    rows = []
    for name, strategy in config.ISOLATION_STRATEGIES.items():
        model_config = {
            "v1": strategy["exposed_isolation_rate"],
            "v2": strategy["infectious_isolation_rate"],
            "isolation_duration": strategy["isolation_duration_days"],
        }
        model = SpatialBrownianModel(model_config)
        is_full = name == config.FULL_ISOLATION_KEY
        records = model.run_simulation(record_snapshots=is_full)
        records_by_strategy[name] = records
        if is_full:
            frames = visualization.save_spatial_frames(
                model.snapshots, config.SPATIAL_FRAME_DIR, model.grid_size
            )
            lines.append(f"Animation frames written: {len(frames)}")
        rows.append(
            {
                "strategy": name,
                "exposed_isolation_rate": strategy["exposed_isolation_rate"],
                "infectious_isolation_rate": strategy["infectious_isolation_rate"],
                "isolation_duration_days": strategy["isolation_duration_days"],
                "peak_infectious": float(records["I"].max()),
                "peak_day": int(np.argmax(records["I"])),
                "final_recovered": float(records["R"][-1]),
                "total_infected": float(model.num_individuals - records["S"][-1]),
            }
        )

    baseline_peak = rows[0]["peak_infectious"]
    for row in rows:
        row["peak_reduction_vs_no_isolation"] = (
            1.0 - row["peak_infectious"] / baseline_peak if baseline_peak > 0 else float("nan")
        )
        lines.append(
            f"{row['strategy']}: peak I={row['peak_infectious']:.0f} (day {row['peak_day']}), "
            f"total infected={row['total_infected']:.0f}, "
            f"peak reduction={row['peak_reduction_vs_no_isolation']:.2%}"
        )
    pd.DataFrame(rows).to_csv(config.RESULTS_DIR / "spatial_isolation_strategies.csv", index=False)
    visualization.plot_spatial_timeseries(
        records_by_strategy, config.IMAGE_DIR / "spatial_brownian_timeseries.png"
    )


def run_sensitivity(report: dict) -> None:
    """Parameter sensitivity of the SEIR model (PRD 2.5)."""
    lines = report.setdefault("Sensitivity analysis", [])
    base = dict(SEIR_DEFAULTS)
    # The PRD default beta (0.03) gives R0 = 0.3, which cannot sustain an outbreak;
    # the sensitivity study therefore uses a supercritical scenario (R0 = 3).
    base.update({"beta": 0.3, "I0": 10.0})
    _, summary_lines = run_sensitivity_analysis(
        base,
        ("beta", "sigma", "gamma"),
        config.RESULTS_DIR / "sensitivity_analysis.csv",
        config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    lines.extend(summary_lines)


def run_latent_comparison(report: dict) -> None:
    """Infectiousness during the incubation period (PRD 2.5)."""
    lines = report.setdefault("Latent-period infectiousness", [])
    base = dict(SEIR_DEFAULTS)
    base.update({"beta": 0.3, "I0": 10.0})
    rows = compare_latent_infectiousness(base, config.RESULTS_DIR / "latent_period_comparison.txt")
    lines.append(
        f"Peak infectious: without latent infectiousness = {rows[0]['peak_I']:.2f}, "
        f"with = {rows[-1]['peak_I']:.2f}"
    )


def _safe(label: str, func, failures: list, *args):
    """Run one pipeline step; log and record failures without stopping the program."""
    try:
        result = func(*args)
        logger.info("%s finished", label)
        return result
    except Exception:  # keep the pipeline going and report at the end
        logger.exception("%s failed", label)
        failures.append(label)
        return None


def main(argv=None) -> int:
    """Run the complete study. Returns 0 on full success, 1 if any step failed."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        config.ensure_output_dirs()
        config.save_json(
            config.build_configuration_snapshot(),
            config.CONFIG_DIR / "model_parameters.json",
        )
    except OSError:
        logger.exception("Cannot create output directories or configuration file")
        return 1

    report = {}
    failures = []
    _safe("Basic compartment models", run_basic_models, failures, report)
    series = _safe("Real data preprocessing", run_real_data_preprocessing, failures, report)
    if series is not None:
        fits = _safe("Parameter estimation", run_parameter_estimation, failures, series, report)
        if fits is not None:
            _safe("Model comparison", run_model_comparison, failures, series, fits, report)
    _safe("Isolation mechanism study", run_isolation_study, failures, report)
    _safe("Spatial Brownian study", run_spatial_study, failures, report)
    _safe("Sensitivity analysis", run_sensitivity, failures, report)
    _safe("Latent-period comparison", run_latent_comparison, failures, report)

    try:
        write_analysis_summary(config.REPORT_DIR / "analysis_summary.txt", report)
    except OSError:
        logger.exception("Cannot write the analysis summary")
        failures.append("Analysis summary")

    if failures:
        logger.error("Completed with failures: %s", ", ".join(failures))
        return 1
    logger.info("All steps completed; outputs are in %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
