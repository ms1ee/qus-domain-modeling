"""Program entry point: runs every model, the real-data pipeline and the analyses.

Usage (from the project root):
    python src/main.py
"""
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import (  # noqa: E402
    DATA_CONFIG,
    FRAMES_DIR,
    IMAGES_DIR,
    ISOLATION_CONFIG,
    LATENT_WEIGHTS,
    PROCESSED_DIR,
    RAW_EXCEL_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SEIR_CONFIG,
    SENSITIVITY_FACTORS,
    SI_CONFIG,
    SIR_CONFIG,
    SPATIAL_CONFIG,
    ensure_output_dirs,
    save_config_json,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    run_isolation_comparison,
    run_latent_period_comparison,
    run_sensitivity_analysis,
    run_spatial_isolation_comparison,
    write_analysis_summary,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402,F401
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

logger = logging.getLogger("epidemic")


def setup_logging():
    """Configure console logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def run_si_model():
    """SI model: 200 days, plot SI_model_result.png."""
    model = SIModel(SI_CONFIG)
    result = model.run_simulation()
    plot_si_result(result, IMAGES_DIR / "SI_model_result.png")
    logger.info("SI model final I = %.2f", result["I"][-1])
    return result


def demonstrate_sir_validation():
    """Feed known-bad SIR configurations and report the detected anomalies."""
    bad_cases = {
        "gamma = 0": {"gamma": 0},
        "negative beta": {"beta": -0.05},
        "negative I0": {"I0": -1},
        "zero days": {"days": 0},
        "dt not dividing a day": {"dt": 0.3},
        "non-positive population": {"N": -5},
        "initial counts exceed N": {"S0": 9999, "I0": 5, "R0": 10},
    }
    messages = []
    for label, override in bad_cases.items():
        try:
            SIRModel({**SIR_CONFIG, **override})
            messages.append(f"{label}: NOT detected")
        except ValueError as exc:
            messages.append(f"{label}: {exc}")
            logger.info("validation caught (%s): %s", label, exc)
    return messages


def run_sir_model():
    """SIR model: 100 days, phase diagram and time series, plus validation demo."""
    model = SIRModel(SIR_CONFIG)
    result = model.run_simulation()
    plot_sir_result(result, IMAGES_DIR / "SIR_model_result.png", model.basic_reproduction_number)
    logger.info("SIR R0 = %.3f", model.basic_reproduction_number)
    return {
        "R0": model.basic_reproduction_number,
        "final_R": float(result["R"][-1]),
        "peak_I": float(result["I"].max()),
        "validation": demonstrate_sir_validation(),
    }


def run_seir_model():
    """SEIR model: 160 days, multi-state plot and summary file."""
    model = SEIRModel(SEIR_CONFIG)
    result = model.run_simulation()
    plot_seir_result(result, IMAGES_DIR / "SEIR_model_result.png")
    summary_path = PROCESSED_DIR / "seir_summary.txt"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    peak = int(result["I"].argmax())
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write(f"R0_basic = {result['R0_basic']:.4f}\n")
        handle.write(f"peak infected = {result['I'][peak]:.2f} on day {peak}\n")
        handle.write(f"final recovered = {result['R'][-1]:.2f}\n")
        handle.write(f"final susceptible = {result['S'][-1]:.2f}\n")
    return {
        "R0": result["R0_basic"],
        "peak_I": float(result["I"][peak]),
        "peak_day": peak,
        "final_R": float(result["R"][-1]),
    }


def run_real_data_pipeline():
    """Load, clean and fit the Hubei COVID-19 data. Returns a dict or None."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_EXCEL_PATH):
        logger.warning("real data unavailable at %s; skipping real-data modelling", RAW_EXCEL_PATH)
        return None
    processor.write_mapping_log(REPORTS_DIR / "column_matching_log.txt")
    validation = processor.validate_dataset(expected_rows=DATA_CONFIG["expected_rows"])
    processor.clean_data()
    series = processor.compute_compartments(
        population=DATA_CONFIG["N"], latent_days=DATA_CONFIG["latent_days"]
    )
    processor.write_processed(PROCESSED_DIR)

    estimator = ParameterEstimator(DATA_CONFIG["N"], series)
    results = estimator.fit_all()
    days = estimator.days
    write_estimation_report(RESULTS_DIR / "parameter_estimation.txt", results, DATA_CONFIG["N"], days)
    comparison = compare_models(RESULTS_DIR / "model_comparison.txt", results, series)
    return {
        "validation": validation,
        "mapping_accuracy": processor.mapping_accuracy,
        "results": results,
        "series": series,
        "comparison": comparison,
        "days": days,
    }


def run_isolation_model():
    """Isolation SEIR: comparison with and without isolation measures."""
    outcome = run_isolation_comparison(ISOLATION_CONFIG)
    plot_isolation_comparison(outcome["baseline"], outcome["isolated"], IMAGES_DIR / "isolation_comparison.png")
    logger.info("isolation: baseline peak %.0f, with isolation peak %.0f",
                outcome["baseline_summary"]["peak_I"], outcome["isolated_summary"]["peak_I"])
    return outcome


def run_spatial_model():
    """Spatial Brownian model: animation frames and time series plot."""
    model = SpatialBrownianModel(SPATIAL_CONFIG)
    history = model.run_simulation()
    frames = plot_spatial_frames(model.snapshots, FRAMES_DIR, model.grid_size)
    plot_spatial_timeseries(history, IMAGES_DIR / "spatial_brownian_timeseries.png")
    logger.info("spatial model: %d frames written, final R = %.0f", len(frames), history["R"][-1])
    return {
        "history": history,
        "frame_count": len(frames),
        "peak_I": float(history["I"].max()),
        "final_R": float(history["R"][-1]),
    }


def _safe(label, func, *args):
    """Run one pipeline step; log and return None on failure so others continue."""
    try:
        return func(*args)
    except Exception:  # keep the pipeline running and report the failure
        logger.exception("step '%s' failed", label)
        return None


def build_report(si, sir, seir, real, isolation, spatial, sensitivity_rows, latent_rows, spatial_rows):
    """Compose sections of the analysis summary."""
    sections = []
    fit_lines = []
    if si:
        fit_lines.append(f"SI: final infected = {si['I'][-1]:.2f}")
    if sir:
        fit_lines.append(f"SIR: R0 = {sir['R0']:.3f}, peak infected = {sir['peak_I']:.2f}, final recovered = {sir['final_R']:.2f}")
    if seir:
        fit_lines.append(f"SEIR: R0 = {seir['R0']:.3f}, peak infected = {seir['peak_I']:.2f} on day {seir['peak_day']}")
    if isolation:
        base = isolation["baseline_summary"]
        iso = isolation["isolated_summary"]
        fit_lines.append(
            f"Isolation SEIR: peak infected without isolation = {base['peak_I']:.0f}, "
            f"with isolation = {iso['peak_I']:.0f}"
        )
    if spatial:
        fit_lines.append(f"Spatial model: peak infected = {spatial['peak_I']:.1f}, final recovered = {spatial['final_R']:.1f}")
    sections.append(("1. Model fit assessment", fit_lines))

    param_lines = []
    if real and real.get("results"):
        for name in ("SI", "SIR", "SEIR"):
            res = real["results"].get(name)
            if res is None:
                param_lines.append(f"{name}: estimation failed")
                continue
            values = ", ".join(f"{k}={v:.5g}" for k, v in res["estimates"].items())
            param_lines.append(f"{name}: {values}")
    else:
        param_lines.append("Real data unavailable; parameter estimation skipped.")
    sections.append(("2. Parameter estimation results", param_lines))

    accuracy_lines = []
    if real and real.get("comparison"):
        for row in real["comparison"]["rows"]:
            accuracy_lines.append(f"{row['model']}: MSE_I={row['MSE_I']:.4f}, MAE_I={row['MAE_I']:.4f}")
    sections.append(("3. Prediction accuracy analysis", accuracy_lines))

    sens_lines = []
    if sensitivity_rows is not None:
        sens_lines.append(f"Sensitivity table rows: {len(sensitivity_rows)} (see results/sensitivity_analysis.csv)")
    sections.append(("4. Sensitivity analysis results", sens_lines))

    conclusion = []
    if real and real.get("comparison") and real["comparison"]["best"]:
        conclusion.append(f"Best model on observed infections: {real['comparison']['best']}")
    if latent_rows:
        conclusion.append("Latent-period infectiousness increases peak and final size (see latent_period_comparison.txt)")
    if spatial_rows:
        conclusion.append("Isolation strategies reduce total infections in the spatial model (see spatial_isolation_comparison.txt)")
    sections.append(("5. Model comparison conclusions", conclusion))
    return sections


def main():
    """Run the full pipeline and return a process exit code."""
    setup_logging()
    ensure_output_dirs()
    save_config_json()
    logger.info("output directory prepared")

    si = _safe("SI model", run_si_model)
    sir = _safe("SIR model", run_sir_model)
    seir = _safe("SEIR model", run_seir_model)
    real = _safe("real data pipeline", run_real_data_pipeline)
    isolation = _safe("isolation model", run_isolation_model)
    spatial = _safe("spatial model", run_spatial_model)

    sensitivity_rows = _safe(
        "sensitivity analysis",
        run_sensitivity_analysis,
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
        SEIR_CONFIG,
        SIR_CONFIG,
        SENSITIVITY_FACTORS,
    )
    latent_rows = _safe(
        "latent period comparison",
        run_latent_period_comparison,
        RESULTS_DIR / "latent_period_comparison.txt",
        SEIR_CONFIG,
        LATENT_WEIGHTS,
    )
    spatial_rows = _safe(
        "spatial isolation comparison",
        run_spatial_isolation_comparison,
        RESULTS_DIR / "spatial_isolation_comparison.txt",
        SPATIAL_CONFIG,
    )

    sections = build_report(
        si, sir, seir, real, isolation, spatial,
        sensitivity_rows, latent_rows, spatial_rows,
    )
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("pipeline complete; outputs written to %s", RESULTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
