"""Main entry point: runs all models, the data pipeline, evaluation and reporting.

Usage (from the project root):
    python src/main.py
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import (  # noqa: E402
    CONFIG_PATH, IMAGES_DIR, PROCESSED_DATA_DIR, RAW_EXCEL_PATH, REPORTS_DIR,
    RESULTS_DIR, SPATIAL_FRAMES_DIR, ensure_output_dirs, load_config, save_config,
    DEFAULT_CONFIG,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    evaluate_models, peak_metrics, run_latent_period_comparison,
    run_sensitivity_analysis, write_latent_period_comparison,
    write_model_comparison, write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from models.validation import check_result_consistency  # noqa: E402
from parameter_estimation import ParameterEstimator  # noqa: E402
from reporting import write_analysis_summary, write_text_lines  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison, plot_seir_model, plot_si_model, plot_sir_model,
    plot_spatial_timeseries, save_spatial_frames,
)

logger = logging.getLogger("epidemic")


def edge_case_demo(sir_config: dict) -> list:
    """Show how invalid SIR inputs are reported without crashing."""
    cases = {
        "gamma = 0 (recovery disabled)": {"gamma": 0},
        "negative beta": {"beta": -0.05},
        "time step out of range": {"dt": 2.0},
        "initial conditions do not sum to N": {"S0": 9000},
        "non-positive days": {"days": 0},
    }
    lines = []
    for label, override in cases.items():
        cfg = dict(sir_config)
        cfg.update(override)
        try:
            model = SIRModel(cfg)
            model.run_simulation()
            lines.append(f"{label}: accepted, R0 = {model.basic_reproduction_number}")
        except ValueError as exc:
            lines.append(f"{label}: rejected -> {exc}")
    return lines


def run_safely(title: str, func, config: dict, summary: list) -> None:
    """Run one pipeline stage; record failures instead of crashing the program."""
    try:
        func(config, summary)
    except Exception as exc:  # noqa: BLE001 - keep other stages running
        logger.exception("%s failed", title)
        summary.append((title, [f"FAILED: {exc}"]))


def run_classic_models(config: dict, summary: list) -> None:
    lines = []
    si_result = SIModel(config["si"]).run_simulation()
    plot_si_model(si_result, IMAGES_DIR / "SI_model_result.png")
    lines.append(f"SI: final infected = {si_result['I'][-1]:.1f}, "
                 f"final susceptible = {si_result['S'][-1]:.1f}")

    sir_model = SIRModel(config["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, IMAGES_DIR / "SIR_model_result.png")
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
                 f"peak infected = {sir_result['I'].max():.1f}")
    lines.append("SIR parameter validation / edge cases:")
    lines.extend("  " + item for item in edge_case_demo(config["sir"]))

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    issues = check_result_consistency(seir_result, ["S", "E", "I", "R"], seir_model.N)
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.3f}, "
                 f"peak infected = {seir_result['I'].max():.1f}")
    lines.append("SEIR consistency: " + ("OK" if not issues else "; ".join(issues)))
    summary_lines = [
        "SEIR model summary",
        f"R0_basic: {seir_result['R0_basic']:.6f}",
        f"peak infected: {seir_result['I'].max():.4f}",
        f"day of peak: {int(seir_result['time'][int(seir_result['I'].argmax())])}",
        f"final recovered: {seir_result['R'][-1]:.4f}",
        f"consistency: {'OK' if not issues else '; '.join(issues)}",
    ]
    write_text_lines(PROCESSED_DATA_DIR / "seir_summary.txt", summary_lines)
    summary.append(("1. Classic models (SI, SIR, SEIR)", lines))


def run_data_pipeline(config: dict, summary: list):
    """Load Hubei data, write processed files and fit parameters."""
    if not RAW_EXCEL_PATH.exists():
        summary.append(("2. Real data modeling", [f"data file not found: {RAW_EXCEL_PATH}"]))
        return None, None
    processor = DataProcessor(population=config["data"]["population"],
                              latent_days=config["data"]["latent_days"])
    if not processor.load_raw_data(RAW_EXCEL_PATH):
        summary.append(("2. Real data modeling", ["failed to load data; see log"]))
        processor.save_mapping_log(RESULTS_DIR / "column_mapping_log.txt")
        return None, None
    processor.save_raw_csv(PROCESSED_DATA_DIR / "raw_data.csv")
    processed = processor.preprocess()
    processor.save_standard_files(processed, PROCESSED_DATA_DIR)
    processor.save_mapping_log(RESULTS_DIR / "column_mapping_log.txt")

    estimator = ParameterEstimator(population=config["data"]["population"])
    estimator.fit_sir(processed)
    estimator.fit_seir(processed)
    estimator.write_report(RESULTS_DIR / "parameter_estimation.txt")

    lines = [
        f"Source: {processor.source_file}",
        f"Rows x columns: {processor.row_count} x {processor.column_count}",
        f"Column mapping accuracy: {processor.mapping_accuracy:.0%}",
        f"Days processed: {len(processed)}",
    ]
    for name in ("SIR", "SEIR"):
        for est in estimator.results.get(name, []):
            lines.append(f"{name} {est.parameterName} = {est.value:.6g} (error {est.error:.3g})")
    summary.append(("2. Real data modeling and parameter estimation", lines))
    return processed, estimator


def run_model_evaluation(config: dict, processed, estimator, summary: list) -> None:
    if processed is None or estimator is None:
        summary.append(("3. Prediction accuracy", ["skipped: no processed data"]))
        return
    sir_params = {e.parameterName: e.value for e in estimator.results["SIR"]}
    seir_params = {e.parameterName: e.value for e in estimator.results["SEIR"]}
    evaluations = evaluate_models(processed, sir_params, seir_params)
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", evaluations)
    lines = [f"{ev.model_name} [{ev.target}]: MSE={ev.mse:.4g}, MAE={ev.mae:.4g}"
             for ev in evaluations]
    summary.append(("3. Prediction accuracy and model comparison", lines))


def run_isolation(config: dict, summary: list) -> None:
    base = dict(config["isolation_seir"])
    after = IsolationSEIRModel(base)
    after.solve_ode()
    before_cfg = dict(base)
    before_cfg["q"] = 0.0
    before = IsolationSEIRModel(before_cfg)
    before.solve_ode()
    plot_isolation_comparison(before.results, after.results,
                              IMAGES_DIR / "isolation_comparison.png")
    lines = []
    for label, model in (("without isolation", before), ("with isolation", after)):
        ever = model.N - model.S[-1] - model.Sq[-1]
        lines.append(f"{label}: peak I = {model.I.max():.1f} on day {int(model.I.argmax())}, "
                     f"cumulative infections = {ever:.1f}")
    summary.append(("4. Isolation SEIR model", lines))


def run_spatial(config: dict, summary: list) -> None:
    spatial_cfg = dict(config["spatial"])
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(snapshot_interval=5)
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(result["snapshots"], SPATIAL_FRAMES_DIR, model.grid_size)

    no_iso_cfg = dict(spatial_cfg)
    no_iso_cfg["enable_isolation"] = False
    no_iso = SpatialBrownianModel(no_iso_cfg).run_simulation()

    lines = [
        f"individuals: {model.num_individuals}, grid: {model.grid_size:.0f}x{model.grid_size:.0f}",
        f"frames saved: {len(frames)} in {SPATIAL_FRAMES_DIR}",
        f"with isolation: peak I = {result['I'].max():.0f}, "
        f"ever infected = {model.num_individuals - result['S'][-1]:.0f}",
        f"without isolation: peak I = {no_iso['I'].max():.0f}, "
        f"ever infected = {model.num_individuals - no_iso['S'][-1]:.0f}",
    ]
    summary.append(("5. Brownian motion spatial transmission", lines))


def run_evaluation_studies(config: dict, summary: list) -> None:
    seir_cfg = dict(config["seir"])
    rows = run_sensitivity_analysis(seir_cfg, config["sensitivity"]["variations"])
    csv_path, summary_path = write_sensitivity_outputs(
        rows, RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt")
    comparisons = run_latent_period_comparison(seir_cfg)
    write_latent_period_comparison(RESULTS_DIR / "latent_period_comparison.txt", comparisons)
    base = peak_metrics(SEIRModel(seir_cfg).run_simulation(), seir_cfg["N"])
    summary.append(("6. Sensitivity and latent-period analysis", [
        f"sensitivity CSV: {csv_path}",
        f"sensitivity summary: {summary_path}",
        f"baseline peak infected: {base['peak_infected']:.2f}",
        f"latent infectious peak change: "
        f"{comparisons[1].peakInfected - comparisons[0].peakInfected:+.2f}",
    ]))


def write_report(summary: list) -> None:
    sections = []
    for title, lines in summary:
        sections.append((title, lines))
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ensure_output_dirs()
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG, CONFIG_PATH)
    config = load_config(CONFIG_PATH)

    summary = []
    run_safely("1. Classic models (SI, SIR, SEIR)", run_classic_models, config, summary)

    processed, estimator = None, None
    try:
        processed, estimator = run_data_pipeline(config, summary)
    except Exception as exc:  # noqa: BLE001
        logger.exception("data pipeline failed")
        summary.append(("2. Real data modeling", [f"FAILED: {exc}"]))
    try:
        run_model_evaluation(config, processed, estimator, summary)
    except Exception as exc:  # noqa: BLE001
        logger.exception("model evaluation failed")
        summary.append(("3. Prediction accuracy", [f"FAILED: {exc}"]))

    run_safely("4. Isolation SEIR model", run_isolation, config, summary)
    run_safely("5. Brownian motion spatial transmission", run_spatial, config, summary)
    run_safely("6. Sensitivity and latent-period analysis", run_evaluation_studies,
               config, summary)

    write_report(summary)
    logger.info("Finished. Outputs written under %s", REPORTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
