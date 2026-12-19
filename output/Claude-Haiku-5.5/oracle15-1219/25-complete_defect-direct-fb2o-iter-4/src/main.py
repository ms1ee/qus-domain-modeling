"""Main entry point: runs every model, the data pipeline, the spatial
simulation and the evaluation stages, then writes the analysis report.

Usage:
    python src/main.py [--config path/to/config.json] [--skip-spatial]
"""

import argparse
import logging
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import numpy as np  # noqa: E402

from config import (FRAME_DIR, IMAGE_DIR, PROCESSED_DIR,  # noqa: E402
                    RAW_DATA_FILE, REPORT_DIR, RESULT_DIR, load_config,
                    ensure_output_dirs)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_models,  # noqa: E402
                              latent_period_comparison,
                              sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (fit_seir, fit_sir,  # noqa: E402
                                  predict_seir, predict_sir,
                                  write_estimation_report)
from reporting import write_analysis_summary  # noqa: E402
from validation import check_result_consistency  # noqa: E402
from visualization import (plot_fit, plot_isolation_comparison,  # noqa
                           plot_seir, plot_si, plot_sir,
                           plot_spatial_timeseries, save_spatial_frames)

LOGGER = logging.getLogger("epidemic")


def setup_logging(level="INFO"):
    """Configure console logging."""
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(message)s")


def _run_stage(name, func, *args):
    """Run one pipeline stage; failures are logged and do not stop others.

    Returns (succeeded, return_value).
    """
    LOGGER.info("== %s ==", name)
    try:
        return True, func(*args)
    except Exception as exc:  # keep producing the remaining outputs
        LOGGER.exception("stage '%s' failed: %s", name, exc)
        return False, None


def run_classic_models(cfg):
    """SI, SIR and SEIR simulations with their figures."""
    lines = []
    si_model = SIModel(cfg["si"])
    si_result = si_model.run_simulation()
    plot_si(si_result, IMAGE_DIR / "SI_model_result.png")
    lines.append(f"SI model ({si_model.days} days): final S = "
                 f"{si_result['S'][-1]:.2f}, final I = "
                 f"{si_result['I'][-1]:.2f}")

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    issues = check_result_consistency(sir_result, ("S", "I", "R"),
                                      sir_model.N)
    plot_sir(sir_result, sir_model.basic_reproduction_number,
             IMAGE_DIR / "SIR_model_result.png")
    lines.append(f"SIR model ({sir_model.days} days): R0 = beta/gamma = "
                 f"{sir_model.basic_reproduction_number:.3f}, peak I = "
                 f"{sir_result['I'].max():.2f}, final R = "
                 f"{sir_result['R'][-1]:.2f}")
    lines.extend(f"  consistency issue: {msg}" for msg in issues)

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    issues = check_result_consistency(seir_result, ("S", "E", "I", "R"),
                                      seir_model.N)
    plot_seir(seir_result, IMAGE_DIR / "SEIR_model_result.png")
    lines.append(f"SEIR model ({seir_model.days} days): R0 = "
                 f"{seir_result['R0_basic']:.3f}, peak I = "
                 f"{seir_result['I'].max():.2f}, final R = "
                 f"{seir_result['R'][-1]:.2f}")
    lines.extend(f"  consistency issue: {msg}" for msg in issues)

    summary_path = PROCESSED_DIR / "seir_summary.txt"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("\n".join(
        ["SEIR simulation summary"] + lines[-1:]) + "\n", encoding="utf-8")
    return lines


def run_data_pipeline(cfg):
    """Load the Hubei data, derive S/E/I/R, estimate parameters."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        raise RuntimeError(f"could not load {RAW_DATA_FILE}")
    population = cfg["data"]["population"]
    series = processor.compute_compartments(
        population, cfg["data"]["latent_days"])
    processor.save_processed_data(series, PROCESSED_DIR)
    lines = [f"Rows loaded: {len(processor.raw_data)}",
             f"Columns mapped: {processor.column_map}"]
    lines.extend(f"Data check: {msg}" for msg in processor.messages)
    sir_fit = fit_sir(series, population)
    seir_fit = fit_seir(series, population)
    write_estimation_report(RESULT_DIR / "parameter_estimation.txt",
                            sir_fit, seir_fit)
    lines.append(f"SIR fit: beta={sir_fit['beta']:.5g}, "
                 f"gamma={sir_fit['gamma']:.5g}, R0={sir_fit['R0']:.4g}")
    lines.append(f"SEIR fit: beta={seir_fit['beta']:.5g}, "
                 f"sigma={seir_fit['sigma']:.5g}, "
                 f"gamma={seir_fit['gamma']:.5g}, R0={seir_fit['R0']:.4g}")
    return {"series": series, "sir_fit": sir_fit, "seir_fit": seir_fit,
            "lines": lines}


def run_isolation(cfg):
    """Seven-compartment isolation model with and without isolation."""
    iso_cfg = cfg["isolation"]
    after = IsolationSEIRModel(iso_cfg)
    after.solve_ode()
    before = IsolationSEIRModel(dict(iso_cfg, q=0.0))
    before.solve_ode()
    before_res = {"time": before.time, "E": before.E, "I": before.I,
                  "H": before.H}
    after_res = {"time": after.time, "E": after.E, "I": after.I,
                 "H": after.H}
    plot_isolation_comparison(before_res, after_res,
                              IMAGE_DIR / "isolation_comparison.png")
    total_before = before.N - before.S[-1] - before.Sq[-1]
    total_after = after.N - after.S[-1] - after.Sq[-1]
    reduction = 100.0 * (1.0 - total_after / total_before) \
        if total_before > 0 else float("nan")
    return [
        f"Peak I without isolation: {before.I.max():.2f}",
        f"Peak I with isolation: {after.I.max():.2f}",
        f"Total ever infected without isolation: {total_before:.2f}",
        f"Total ever infected with isolation: {total_after:.2f}",
        f"Reduction of total infections: {reduction:.3f}%",
    ]


def run_spatial(cfg):
    """Brownian-motion spatial simulation with and without isolation."""
    spatial_cfg = cfg["spatial"]
    grid = int(spatial_cfg["grid_size"])
    with_model = SpatialBrownianModel(dict(spatial_cfg,
                                           isolation_enabled=True))
    with_res = with_model.run_simulation(record_frames=True)
    without_model = SpatialBrownianModel(dict(spatial_cfg,
                                              isolation_enabled=False))
    without_res = without_model.run_simulation()
    frames = save_spatial_frames(with_res["frames"], grid, FRAME_DIR)
    plot_spatial_timeseries(with_res, without_res,
                            IMAGE_DIR / "spatial_brownian_timeseries.png")
    population = with_model.num_individuals
    total_on = population - with_res["S"][-1]
    total_off = population - without_res["S"][-1]
    peak_on = float(np.max(with_res["E"] + with_res["I"]))
    peak_off = float(np.max(without_res["E"] + without_res["I"]))
    reduction = 100.0 * (1.0 - total_on / total_off) if total_off > 0 \
        else float("nan")
    issues = check_result_consistency(with_res, ("S", "E", "I", "R"),
                                      population)
    lines = [
        f"Individuals: {population}, grid {grid}x{grid}, "
        f"days {with_model.days}",
        f"Frames written: {len(frames)} to {FRAME_DIR}",
        f"Peak E+I with isolation: {peak_on:.1f}",
        f"Peak E+I without isolation: {peak_off:.1f}",
        f"Total infected with isolation: {total_on:.1f}",
        f"Total infected without isolation: {total_off:.1f}",
        f"Reduction of total infections by isolation: {reduction:.2f}%",
    ]
    lines.extend(f"consistency issue: {msg}" for msg in issues)
    return lines


def run_evaluation(cfg, pipeline):
    """Model comparison, sensitivity and latent-period analyses."""
    series = pipeline["series"]
    population = pipeline["series"]["N"]
    eval_cfg = cfg["evaluation"]
    comparison = compare_models(series, population, pipeline["sir_fit"],
                                pipeline["seir_fit"],
                                RESULT_DIR / "model_comparison.txt")
    sens_lines = sensitivity_analysis(
        cfg["seir"], eval_cfg["sensitivity_factors"], eval_cfg["high_beta"],
        RESULT_DIR / "sensitivity_analysis.csv",
        RESULT_DIR / "sensitivity_analysis_summary.txt")
    latent_period_comparison(cfg["seir"], eval_cfg["high_beta"],
                             RESULT_DIR / "latent_period_comparison.txt")
    sir_pred = predict_sir(pipeline["sir_fit"]["beta"],
                           pipeline["sir_fit"]["gamma"], population,
                           series["I"][0], series["R"][0],
                           len(series["I"]) - 1)
    seir_pred = predict_seir(pipeline["seir_fit"]["beta"],
                             pipeline["seir_fit"]["sigma"],
                             pipeline["seir_fit"]["gamma"], population,
                             series["E"][0], series["I"][0],
                             series["R"][0], len(series["I"]) - 1)
    plot_fit(series, sir_pred, seir_pred, IMAGE_DIR / "real_data_fit.png")
    return {"comparison": comparison, "sensitivity": sens_lines}


def build_report(sections):
    """Write output/reports/analysis_summary.txt."""
    return write_analysis_summary(REPORT_DIR / "analysis_summary.txt",
                                  sections)


def run_pipeline(args):
    """Execute all stages and return a process exit code."""
    cfg = load_config(args.config)
    ensure_output_dirs()
    np.random.seed(int(cfg.get("random_seed", 42)))
    sections = []
    failures = []

    ok, classic_lines = _run_stage("classic models", run_classic_models,
                                   cfg)
    if ok:
        sections.append(("Classic infectious disease models",
                         classic_lines))
    else:
        failures.append("classic models")

    ok, pipeline = _run_stage("data pipeline", run_data_pipeline, cfg)
    if ok:
        sections.append(("Real data preprocessing and parameter estimation",
                         pipeline["lines"]))
    else:
        failures.append("data pipeline")

    ok, iso_lines = _run_stage("isolation model", run_isolation, cfg)
    if ok:
        sections.append(("Isolation mechanism SEIR model", iso_lines))
    else:
        failures.append("isolation model")

    if not args.skip_spatial:
        ok, spatial_lines = _run_stage("spatial model", run_spatial, cfg)
        if ok:
            sections.append(("Brownian motion spatial model",
                             spatial_lines))
        else:
            failures.append("spatial model")

    if pipeline is not None:
        ok, evaluation = _run_stage("evaluation", run_evaluation, cfg,
                                    pipeline)
        if ok:
            comparison = evaluation["comparison"]
            sections.append(("Model fit and prediction accuracy",
                             comparison["lines"]))
            sections.append(("Sensitivity analysis", evaluation[
                "sensitivity"]))
            sections.append(("Model comparison conclusions", [
                f"Best model by MSE of active cases: "
                f"{comparison['best_model']}",
                "See output/results/model_comparison.txt for details."]))
        else:
            failures.append("evaluation")
    else:
        failures.append("evaluation (no data)")

    ok, _ = _run_stage("report", build_report, sections)
    if not ok:
        failures.append("report")

    if failures:
        LOGGER.error("completed with failures: %s", ", ".join(failures))
        return 1
    LOGGER.info("all stages completed; outputs in %s", IMAGE_DIR.parent)
    return 0


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Markov chain epidemic models with Brownian motion.")
    parser.add_argument("--config", default=None,
                        help="optional JSON configuration file")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the (slower) spatial Brownian simulation")
    parser.add_argument("--log-level", default="INFO",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point."""
    args = parse_args(argv)
    setup_logging(args.log_level)
    try:
        return run_pipeline(args)
    except (ValueError, OSError) as exc:
        LOGGER.error("configuration error: %s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
