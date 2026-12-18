"""Main entry point: runs every model, the real-data pipeline, the isolation and
spatial studies, the evaluation modules, and writes all outputs.

Usage (from the project root):  python src/main.py
"""

import sys
import traceback
from pathlib import Path

import numpy as np

import config as cfg
from data_processing import HUBEI_POPULATION, DataProcessor
from model_evaluation import (
    compare_models,
    latent_period_comparison,
    run_isolation_comparison,
    run_sensitivity_analysis,
    run_spatial_isolation_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401 (documented API)
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.si_model import SIModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_all, write_parameter_estimation
from utils import ensure_dir, get_logger, write_lines
from visualization import (
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = get_logger("main")


def _stage(name, func, *args, **kwargs):
    """Run one pipeline stage; log failures and continue with the others."""
    logger.info("=== %s ===", name)
    try:
        return func(*args, **kwargs)
    except Exception as exc:
        logger.error("stage '%s' failed: %s", name, exc)
        logger.error(traceback.format_exc())
        return None


def run_basic_models():
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(cfg.SI_CONFIG).run_simulation()
    plot_si_model(si_result, cfg.IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(cfg.SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, cfg.IMAGES_DIR / "SIR_model_result.png")
    logger.info("SIR basic reproduction number R0 = %.3f", sir_model.basic_reproduction_number)
    if sir_model.basic_reproduction_number < 1:
        logger.info("R0 < 1: the infection is expected to die out")

    seir_model = SEIRModel(cfg.SEIR_CONFIG)
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, cfg.IMAGES_DIR / "SEIR_model_result.png")
    peak_day = int(np.argmax(seir_result["I"]))
    lines = [
        "SEIR model summary",
        f"N = {seir_model.N}",
        f"basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"peak infectious = {np.max(seir_result['I']):.2f} at day {peak_day}",
        f"final removed R(T) = {seir_result['R'][-1]:.2f}",
        f"final susceptible S(T) = {seir_result['S'][-1]:.2f}",
    ]
    write_lines(cfg.DATA_OUTPUT_DIR / "seir_summary.txt", lines)
    return {"si": si_result, "sir": sir_result, "seir": seir_result, "sir_R0": sir_model.basic_reproduction_number}


def run_parameter_validation_demo():
    """Exercise the SIR parameter validation and edge cases; errors are reported, not raised."""
    cases = {
        "gamma = 0 (valid, SI limit)": {"gamma": 0.0},
        "negative beta": {"beta": -0.05},
        "negative gamma": {"gamma": -0.1},
        "out-of-range beta": {"beta": 1e4},
        "abnormal initial conditions": {"I0": 5},
        "incorrect time step": {"dt": 2.0},
        "incorrect simulation length": {"days": 0},
        "abnormal population": {"N": 0},
    }
    for label, override in cases.items():
        params = dict(cfg.SIR_CONFIG, **override)
        try:
            model = SIRModel(params)
            model.run_simulation()
            logger.info("validation [%s]: accepted (R0 = %s)", label, model.basic_reproduction_number)
        except ValueError as exc:
            logger.warning("validation [%s]: rejected -> %s", label, exc)


def run_data_pipeline():
    """Real-data loading, preprocessing, parameter estimation and model comparison."""
    processor = DataProcessor()
    if not processor.load_raw_data(cfg.EXCEL_DATA_FILE):
        logger.error("real-data pipeline skipped: cannot load %s", cfg.EXCEL_DATA_FILE)
        return None
    processor.save_raw_csv(cfg.DATA_OUTPUT_DIR / "raw_epidemic_data.csv")
    processed = processor.preprocess(HUBEI_POPULATION)
    processor.write_state_files(cfg.DATA_OUTPUT_DIR)

    estimates = estimate_all(processed, HUBEI_POPULATION)
    write_parameter_estimation(
        estimates, cfg.RESULTS_DIR / "parameter_estimation.txt", HUBEI_POPULATION, len(processed)
    )

    observed = {
        "I": processed["I"].to_numpy(dtype=float),
        "R": processed["R"].to_numpy(dtype=float),
    }
    predictions = {name: res["predicted"] for name, res in estimates.items() if "predicted" in res}
    rows = compare_models(observed, predictions)
    write_model_comparison(rows, cfg.RESULTS_DIR / "model_comparison.txt")
    plot_real_data_fit(
        np.arange(len(processed), dtype=float), observed, predictions,
        cfg.IMAGES_DIR / "real_data_fit.png",
    )
    return {
        "processor": processor,
        "processed": processed,
        "estimates": estimates,
        "comparison": rows,
        "match_log": processor.match_log,
        "match_accuracy": processor.match_accuracy,
        "integrity_issues": processor.integrity_issues,
    }


def run_isolation_study():
    """Seven-compartment isolation SEIR model and comparison figure."""
    outcome = run_isolation_comparison(cfg.ISOLATION_CONFIG)
    plot_isolation_comparison(
        outcome["baseline"], outcome["isolated"], cfg.IMAGES_DIR / "isolation_comparison.png"
    )
    return outcome


def run_spatial_study():
    """Spatial Brownian SEIR run with frames, time series and isolation comparison."""
    model = SpatialBrownianModel(cfg.SPATIAL_CONFIG)
    result = model.run_simulation()
    plot_spatial_timeseries(result, cfg.IMAGES_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(result["snapshots"], cfg.SPATIAL_CONFIG["grid_size"], cfg.SPATIAL_FRAMES_DIR)
    stats = run_spatial_isolation_comparison(
        cfg.SPATIAL_CONFIG, seeds=(1, 2), path=cfg.RESULTS_DIR / "spatial_isolation_effect.txt"
    )
    return {"result": result, "isolation_stats": stats}


def run_evaluation():
    """Sensitivity analysis and latent-period comparison."""
    run_sensitivity_analysis(
        cfg.SEIR_CONFIG,
        cfg.RESULTS_DIR / "sensitivity_analysis.csv",
        cfg.RESULTS_DIR / "sensitivity_analysis_summary.txt",
        cfg.SENSITIVITY_PARAMETERS,
        cfg.SENSITIVITY_FACTORS,
    )
    rows = latent_period_comparison(
        cfg.SEIR_CONFIG,
        cfg.RESULTS_DIR / "latent_period_comparison.txt",
        cfg.LATENT_INFECTIOUSNESS_LEVELS,
    )
    return {"latent_rows": rows}


def write_analysis_report(basic, data, isolation, spatial, evaluation):
    """Assemble output/reports/analysis_summary.txt from the stage results."""
    lines = ["ANALYSIS SUMMARY", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    if basic:
        lines.append(f"  SIR basic reproduction number R0 = {basic['sir_R0']:.4f}")
        lines.append(f"  SEIR basic reproduction number R0 = {basic['seir']['R0_basic']:.4f}")
    if data:
        for name, res in data["estimates"].items():
            if "rmse" in res:
                rmse_text = ", ".join(f"{k}={v:.1f}" for k, v in res["rmse"].items())
                lines.append(f"  {name}: converged={res['success']}, RMSE: {rmse_text}")
    else:
        lines.append("  real-data fit not available (data could not be loaded)")
    lines.append("")

    lines.append("2. Parameter estimation results")
    if data:
        for name, res in data["estimates"].items():
            if "params" in res:
                params = ", ".join(f"{k}={v:.5f}" for k, v in res["params"].items())
                lines.append(f"  {name}: {params}")
                if res.get("R0") is not None:
                    lines.append(f"    R0 = {res['R0']:.4f}")
    else:
        lines.append("  not available")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    if data:
        for row in data["comparison"]:
            lines.append(
                f"  {row['model']}: MSE_I={row['MSE_I']:.4f}, MAE_I={row['MAE_I']:.4f}, "
                f"MSE_R={row['MSE_R']:.4f}, MAE_R={row['MAE_R']:.4f}"
            )
        lines.append(f"  field mapping accuracy = {data['match_accuracy']:.0%}")
    else:
        lines.append("  not available")
    lines.append("")

    lines.append("4. Sensitivity analysis")
    lines.append("  see results/sensitivity_analysis_summary.txt for elasticity indices")
    lines.append("")

    lines.append("5. Isolation and spatial effects")
    if isolation:
        s = isolation["summary"]
        lines.append(
            f"  ODE isolation model: peak I {s['baseline_peak_I']:.2f} -> {s['isolated_peak_I']:.2f} "
            f"({s['peak_reduction_pct']:.2f}% reduction)"
        )
    if spatial:
        for label, values in spatial["isolation_stats"].items():
            lines.append(
                f"  spatial {label}: mean peak I = {values['mean_peak_I']:.2f}, "
                f"mean attack rate = {values['mean_attack_rate']:.4f}"
            )
    lines.append("")

    lines.append("6. Model comparison conclusions")
    if data and data["comparison"]:
        valid = [r for r in data["comparison"] if not np.isnan(r["MSE_I"])]
        if valid:
            best = min(valid, key=lambda r: r["MSE_I"])
            lines.append(f"  The {best['model']} model gives the lowest MSE for active infections.")
    if evaluation:
        lines.append("  Latent-period infectiousness increases the peak; see results/latent_period_comparison.txt.")
    lines.append("")
    lines.append("Data quality notes:")
    if data:
        for issue in data["integrity_issues"] or ["no integrity issues detected"]:
            lines.append(f"  - {issue}")
    write_lines(cfg.REPORTS_DIR / "analysis_summary.txt", lines)


def main():
    """Run the complete program."""
    for directory in (
        cfg.IMAGES_DIR,
        cfg.SPATIAL_FRAMES_DIR,
        cfg.DATA_OUTPUT_DIR,
        cfg.RESULTS_DIR,
        cfg.REPORTS_DIR,
        cfg.CONFIG_DIR,
    ):
        ensure_dir(directory)
    cfg.save_parameters_json(cfg.CONFIG_DIR / "model_parameters.json")

    basic = _stage("basic models (SI, SIR, SEIR)", run_basic_models)
    _stage("parameter validation demo", run_parameter_validation_demo)
    data = _stage("real data pipeline", run_data_pipeline)
    isolation = _stage("isolation SEIR study", run_isolation_study)
    spatial = _stage("spatial Brownian study", run_spatial_study)
    evaluation = _stage("evaluation (sensitivity, latent period)", run_evaluation)
    _stage("analysis report", write_analysis_report, basic, data, isolation, spatial, evaluation)
    logger.info("all stages finished; outputs are in %s", cfg.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
