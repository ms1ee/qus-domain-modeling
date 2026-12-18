"""Main entry point: runs all models, data analysis and reporting.

Usage (from the project root):
    python src/main.py
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_models, fit_summary_lines,  # noqa: E402
                              run_latent_period_comparison,
                              run_sensitivity_analysis, write_analysis_summary)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import (SpatialBrownianModel,  # noqa: E402
                                           compare_isolation_strategies)
from parameter_estimation import (ParameterEstimator,  # noqa: E402
                                  write_estimation_report)
from visualization import (plot_isolation_comparison, plot_seir_result,  # noqa: E402
                           plot_si_result, plot_sir_result,
                           plot_spatial_frame, plot_spatial_timeseries)

logger = logging.getLogger("epidemic")


def run_stage(name, func, *args):
    """Run one pipeline stage, logging failures without stopping the program."""
    logger.info("=== %s ===", name)
    start = time.perf_counter()
    try:
        output = func(*args)
    except Exception:  # keep going so that other stages still produce output
        logger.exception("stage '%s' failed", name)
        return None
    logger.info("stage '%s' finished in %.2f s", name, time.perf_counter() - start)
    return output


def run_si_stage(cfg):
    """SI model simulation and plot."""
    result = SIModel(cfg["si"]).run_simulation()
    plot_si_result(result, config.IMAGE_DIR / "SI_model_result.png")
    return result


def run_sir_stage(cfg):
    """SIR model simulation, R0 and plots."""
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    logger.info("SIR basic reproduction number R0 = beta/gamma = %.4f",
                model.basic_reproduction_number())
    plot_sir_result(result, config.IMAGE_DIR / "SIR_model_result.png")
    return result


def write_seir_summary(model: SEIRModel, result: dict, path) -> None:
    """Write a short text summary of the SEIR run."""
    infected = result["I"]
    peak_idx = int(np.argmax(infected))
    lines = [
        "SEIR Model Summary", "=" * 40,
        f"Population N: {model.N:.0f}",
        f"beta: {model.beta}", f"r (contact rate): {model.r}",
        f"sigma: {model.sigma}", f"gamma: {model.gamma}",
        f"Basic reproduction number R0 = beta*r/gamma: {result['R0_basic']:.4f}",
        f"Peak infected: {infected[peak_idx]:.2f} on day {int(result['time'][peak_idx])}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Final susceptible: {result['S'][-1]:.2f}",
    ]
    path = config.OUTPUT_DATA_DIR / "seir_summary.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_seir_stage(cfg):
    """SEIR model simulation, summary and plot."""
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    plot_seir_result(result, config.IMAGE_DIR / "SEIR_model_result.png")
    write_seir_summary(model, result, config.OUTPUT_DATA_DIR / "seir_summary.txt")
    return result


def run_isolation_stage(cfg):
    """Improved isolation SEIR with and without isolation measures."""
    iso_cfg = cfg["isolation_seir"]
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()
    baseline_cfg = dict(iso_cfg, q=0.0, alpha=0.0, deltaI=0.0, deltaH=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    iso_dict, base_dict = isolated.to_dict(), baseline.to_dict()
    plot_isolation_comparison(base_dict, iso_dict,
                              config.IMAGE_DIR / "isolation_comparison.png")
    logger.info("peak I without isolation: %.2f, with isolation: %.2f",
                base_dict["I"].max(), iso_dict["I"].max())
    return {"baseline": base_dict, "isolated": iso_dict}


def run_spatial_stage(cfg):
    """Spatial Brownian simulation, animation frames, time series and strategies."""
    sp_cfg = cfg["spatial"]
    model = SpatialBrownianModel(sp_cfg)
    result = model.run_simulation()
    config.FRAME_DIR.mkdir(parents=True, exist_ok=True)
    for snapshot in result["snapshots"]:
        plot_spatial_frame(snapshot, sp_cfg["grid_size"],
                           config.FRAME_DIR / f"frame_{snapshot['day']}.png")
    plot_spatial_timeseries(result, config.IMAGE_DIR / "spatial_brownian_timeseries.png")

    outcomes = compare_isolation_strategies(sp_cfg)
    lines = ["Spatial isolation strategy comparison", "=" * 40]
    for name, outcome in outcomes.items():
        lines.append(f"{name}: peak infected={outcome['peak_infected']:.1f} "
                     f"(day {outcome['peak_day']}), "
                     f"total infected={outcome['total_infected']:.0f}")
    (config.RESULT_DIR / "spatial_isolation_strategies.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    return result


def run_data_stage(cfg):
    """Data preprocessing, parameter estimation and model comparison."""
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        logger.error("real-data analysis skipped: could not load %s", config.RAW_DATA_FILE)
        return None
    est_cfg = cfg["estimation"]
    population = float(est_cfg["population"])
    processor.compute_compartments(population, int(est_cfg["incubation_days"]))
    for issue in processor.check_consistency():
        logger.warning("data consistency: %s", issue)
    for issue in processor.integrity_issues:
        logger.warning("data integrity: %s", issue)
    processor.save_processed_series(config.DATA_DIR)
    processor.save_processed_series(config.OUTPUT_DATA_DIR)

    arrays = processor.get_arrays()
    estimator = ParameterEstimator(est_cfg["method"], est_cfg["max_iterations"],
                                   est_cfg["tolerance"])
    t, E, I, R = arrays["t"], arrays["E"], arrays["I"], arrays["R"]
    reports = [
        estimator.fit_si(t, I, population),
        estimator.fit_sir(t, I, R, population),
        estimator.fit_seir(t, E, I, R, population),
    ]
    write_estimation_report(reports, config.RESULT_DIR / "parameter_estimation.txt")
    rows, conclusion = compare_models(I, reports, config.RESULT_DIR / "model_comparison.txt")
    return {"reports": reports, "rows": rows, "conclusion": conclusion,
            "integrity": processor.integrity_issues}


def run_sensitivity_stage(cfg):
    """Sensitivity analysis of the SEIR model."""
    perturbation = float(cfg["sensitivity"]["perturbation"])
    return run_sensitivity_analysis(cfg["seir"], perturbation,
                                    config.RESULT_DIR / "sensitivity_analysis.csv",
                                    config.RESULT_DIR / "sensitivity_analysis_summary.txt")


def run_latent_stage(cfg):
    """Comparison of models with and without latent-period infectiousness."""
    return run_latent_period_comparison(cfg["seir"], 0.5,
                                        config.RESULT_DIR / "latent_period_comparison.txt")


def build_report(data_outcome, sensitivity_lines, latent_lines) -> None:
    """Assemble and write the analysis summary report."""
    sections = []
    if data_outcome is not None:
        reports = data_outcome["reports"]
        sections.append(("Model fit assessment", fit_summary_lines(reports)))
        param_lines = []
        for report in reports:
            param_lines.append(f"{report.model_name}:")
            for res in report.results:
                param_lines.append(f"  {res.parameter_name} = {res.fitted_value:.6g} "
                                   f"(SE {res.error:.3g})")
        sections.append(("Parameter estimation results", param_lines))
        acc = [f"{row['model']}: MSE={row['mse']:.4f}, MAE={row['mae']:.4f}"
               for row in data_outcome["rows"]]
        sections.append(("Prediction accuracy analysis", acc))
        sections.append(("Model comparison conclusions", data_outcome["conclusion"]))
        if data_outcome["integrity"]:
            sections.append(("Data integrity notes", data_outcome["integrity"]))
    else:
        sections.append(("Real-data analysis", ["skipped: data file unavailable"]))
    if sensitivity_lines:
        sections.append(("Sensitivity analysis results", sensitivity_lines))
    if latent_lines:
        sections.append(("Latent period infectiousness", latent_lines))
    write_analysis_summary(config.REPORT_DIR / "analysis_summary.txt", sections)


def main() -> int:
    """Run the full pipeline; returns a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.ensure_output_dirs()
    try:
        cfg = config.load_config()
    except ValueError as exc:
        logger.error("configuration error (%s); using defaults", exc)
        cfg = config.copy.deepcopy(config.DEFAULT_PARAMETERS)
    try:
        config.save_config(cfg)
    except OSError as exc:
        logger.warning("could not write configuration file: %s", exc)

    run_stage("SI model", run_si_stage, cfg)
    run_stage("SIR model", run_sir_stage, cfg)
    run_stage("SEIR model", run_seir_stage, cfg)
    run_stage("Isolation SEIR model", run_isolation_stage, cfg)
    run_stage("Spatial Brownian model", run_spatial_stage, cfg)
    data_outcome = run_stage("Real data modelling", run_data_stage, cfg)
    sensitivity_lines = run_stage("Sensitivity analysis", run_sensitivity_stage, cfg)
    latent_lines = run_stage("Latent period comparison", run_latent_stage, cfg)
    run_stage("Analysis report", build_report, data_outcome, sensitivity_lines,
              latent_lines)
    logger.info("pipeline finished; outputs in %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
