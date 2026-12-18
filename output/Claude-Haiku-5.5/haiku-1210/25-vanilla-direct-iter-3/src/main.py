"""Main entry point: runs all models, data modelling, evaluation and writes outputs.

Usage (from the project root):
    python src/main.py [--data data/epidemic_data.xlsx] [--skip-spatial]
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import model_evaluation as ev  # noqa: E402
import parameter_estimation as pe  # noqa: E402
import report  # noqa: E402
import visualization as viz  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS  # noqa: E402

LOGGER = logging.getLogger("main")


def _peak(values, time_axis):
    """Return (peak value, day of peak) of a series."""
    idx = int(values.argmax())
    return float(values[idx]), float(time_axis[idx])


def run_basic_models():
    """Run SI, SIR and SEIR models and write their figures."""
    lines = []
    si_res = SIModel().run_simulation()
    viz.plot_si_result(si_res, config.IMAGES_DIR / "SI_model_result.png")
    lines.append(f"SI: final S={si_res['S'][-1]:.2f}, final I={si_res['I'][-1]:.2f} "
                 f"(beta*r={SI_DEFAULTS['beta'] * SI_DEFAULTS['r']:.3f})")

    sir_model = SIRModel()
    sir_res = sir_model.run_simulation()
    viz.plot_sir_result(sir_res, config.IMAGES_DIR / "SIR_model_result.png")
    peak_i, peak_day = _peak(sir_res["I"], sir_res["time"])
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
                 f"peak I={peak_i:.2f} at day {peak_day:.0f}, final R={sir_res['R'][-1]:.2f}")

    seir_model = SEIRModel()
    seir_res = seir_model.run_simulation()
    viz.plot_seir_result(seir_res, config.IMAGES_DIR / "SEIR_model_result.png")
    report.write_seir_summary(seir_res, seir_model.N, config.PROCESSED_DATA_DIR / "seir_summary.txt")
    peak_i, peak_day = _peak(seir_res["I"], seir_res["time"])
    lines.append(f"SEIR: R0 = {seir_res['R0_basic']:.3f}, peak I={peak_i:.2f} at day {peak_day:.0f}, "
                 f"final S={seir_res['S'][-1]:.2f}")
    return {"lines": lines}


def run_data_pipeline(data_path):
    """Load real data, compute S/E/I/R, export files, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        LOGGER.error("Could not load data from %s; data-driven modules skipped", data_path)
        return None
    series = processor.compute_seir_series()
    processor.save_processed_data(config.PROCESSED_DATA_DIR)
    processor.write_match_log()

    estimates = pe.estimate_all(series, config.HUBEI_POPULATION)
    report.write_parameter_estimation(estimates, config.RESULTS_DIR / "parameter_estimation.txt")
    comparison = ev.compare_models(series, estimates)
    report.write_model_comparison(comparison, config.RESULTS_DIR / "model_comparison.txt")

    lines = [f"Rows used: {len(series['I'])}, column mapping accuracy: {processor.mapping_accuracy:.0%}"]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates.get(name, {})
        if "error" in est:
            lines.append(f"{name}: fit failed ({est['error']})")
            continue
        values = ", ".join(f"{k}={v:.5f}" for k, v in est["values"].items())
        lines.append(f"{name}: {values}")
    for row in comparison["rows"]:
        lines.append(f"{row['model']}: MSE={row['MSE']:.4f}, MAE={row['MAE']:.4f}, status={row['status']}")
    lines.append(f"Best model by MSE: {comparison['best']}")
    lines.append("Data validation messages:")
    lines += [f"  - {msg}" for msg in processor.validation_messages] or ["  - none"]
    return {"lines": lines}


def run_isolation():
    """Compare the seven-state isolation model with and without isolation."""
    results = ev.compare_isolation()
    viz.plot_isolation_comparison(results, config.IMAGES_DIR / "isolation_comparison.png")
    before = results["without_isolation"]
    after = results["with_isolation"]
    reduction = 100.0 * (1.0 - after["peak_I"] / before["peak_I"]) if before["peak_I"] > 0 else 0.0
    lines = [
        f"Peak infectious without isolation: {before['peak_I']:.2f} (day {before['peak_day']:.0f})",
        f"Peak infectious with isolation:    {after['peak_I']:.2f} (day {after['peak_day']:.0f})",
        f"Peak reduction: {reduction:.2f}%",
        f"Final cumulative infections without/with isolation: "
        f"{before['final_cumulative_infected']:.0f} / {after['final_cumulative_infected']:.0f}",
    ]
    return {"lines": lines}


def run_spatial():
    """Run the spatial Brownian model for each isolation strategy and write outputs."""
    rows, models = ev.spatial_strategy_analysis()
    best = models["combined_isolation"]
    viz.plot_spatial_timeseries(best.history, config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    viz.save_spatial_frames(best.frames, config.SPATIAL_FRAMES_DIR, best.grid_size)
    lines = []
    for row in rows:
        lines.append(
            f"{row['strategy']:<26} peak infectious={row['peak_infectious']:.1f} "
            f"(day {row['peak_day']:.0f}), peak isolated={row['peak_isolated']:.1f}, "
            f"ever infected={row['final_ever_infected']:.0f}"
        )
    base = next(r for r in rows if r["strategy"] == "no_isolation")
    for row in rows:
        if base["peak_infectious"] > 0:
            red = 100.0 * (1.0 - row["peak_infectious"] / base["peak_infectious"])
            lines.append(f"  inhibition of peak by {row['strategy']}: {red:.1f}%")
    return {"lines": lines}


def run_evaluation():
    """Sensitivity analysis and latent-period comparison."""
    df, elasticities = ev.sensitivity_analysis()
    report.write_csv(df, config.RESULTS_DIR / "sensitivity_analysis.csv")
    report.write_sensitivity_summary(elasticities, config.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent_rows = ev.latent_period_comparison()
    report.write_latent_comparison(latent_rows, config.RESULTS_DIR / "latent_period_comparison.txt")

    lines = [f"{p}: peak elasticity={v['peak_infectious']:+.3f}, R0 elasticity={v['R0_basic']:+.3f}"
             for p, v in elasticities.items()]
    for row in latent_rows:
        lines.append(f"{row['scenario']}: peak I={row['peak_infectious']:.1f}, "
                     f"final size={row['final_size']:.1f}")
    return {"lines": lines}


def _stage(name, func, *args):
    """Run one pipeline stage; log and continue on failure."""
    try:
        return func(*args)
    except Exception as exc:  # keep the remaining stages running
        LOGGER.exception("Stage '%s' failed: %s", name, exc)
        return {"lines": [f"FAILED: {exc}"]}


def build_config_snapshot():
    """Collect default parameters of every model for the JSON configuration file."""
    return {
        "si": SI_DEFAULTS,
        "sir": SIR_DEFAULTS,
        "seir": SEIR_DEFAULTS,
        "isolation_seir": ISO_DEFAULTS,
        "spatial": SPATIAL_DEFAULTS,
        "population_hubei": config.HUBEI_POPULATION,
        "latent_days": config.LATENT_DAYS,
    }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Infectious disease Markov/Brownian models.")
    parser.add_argument("--data", default=str(config.RAW_DATA_FILE), help="Path to the Excel data file")
    parser.add_argument("--skip-spatial", action="store_true", help="Skip the spatial Brownian model")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.ensure_directories()
    config.save_json(build_config_snapshot(), config.MODEL_CONFIG_FILE)

    start = time.time()
    sections = []
    stages = [
        ("Classic models (SI, SIR, SEIR)", _stage, "basic", run_basic_models),
        ("Real data modelling and verification", _stage, "data", run_data_pipeline, args.data),
        ("Isolation SEIR model", _stage, "isolation", run_isolation),
    ]
    if not args.skip_spatial:
        stages.append(("Brownian spatial transmission", _stage, "spatial", run_spatial))
    stages.append(("Sensitivity and latent-period analysis", _stage, "evaluation", run_evaluation))

    for heading, func, name, *extra in stages:
        result = func(name, *extra)
        if result is None:
            result = {"lines": ["Skipped: input data could not be loaded"]}
        sections.append((heading, result["lines"]))
        LOGGER.info("%s finished", heading)

    sections.append(("Run information", [
        f"Output directory: {config.OUTPUT_DIR}",
        f"Elapsed time: {time.time() - start:.1f} s",
        f"Working directory: {os.getcwd()}",
    ]))
    report.write_analysis_summary(sections, config.REPORTS_DIR / "analysis_summary.txt")
    LOGGER.info("All outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
