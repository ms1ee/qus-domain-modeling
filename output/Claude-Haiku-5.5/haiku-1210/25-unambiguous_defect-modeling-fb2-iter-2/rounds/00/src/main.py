"""Main entry point: runs the complete modelling pipeline and writes all outputs.

Usage:
    python src/main.py [--config config/model_config.json] [--output-dir output]
                       [--raw-data data/epidemic_data.xlsx]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import visualization as viz  # noqa: E402
from config import DEFAULT_CONFIG, load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
    spatial_strategy_comparison,
    summarize_result,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_csv,
    write_sensitivity_summary,
    write_spatial_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from report import write_analysis_summary  # noqa: E402
from validation import (  # noqa: E402
    check_daily_consistency,
    check_parameters,
    check_raw_table,
    format_validation,
)
from validation import ValidationResult  # noqa: E402
from validation import check_input_file  # noqa: E402

logger = logging.getLogger("epidemic")


def build_paths(root, output_dir, raw_data_path):
    """Return the directory and file locations used by the pipeline."""
    out = os.path.join(root, output_dir)
    return {
        "root": root,
        "output": out,
        "images": os.path.join(out, "images"),
        "frames": os.path.join(out, "images", "spatial_spread_frames"),
        "data": os.path.join(out, "data"),
        "results": os.path.join(out, "results"),
        "reports": os.path.join(out, "reports"),
        "raw": os.path.join(root, raw_data_path),
    }


def ensure_directories(paths):
    """Create all output directories."""
    for key in ("images", "frames", "data", "results", "reports"):
        os.makedirs(paths[key], exist_ok=True)


def _guarded(name, func, *args):
    """Run a stage; on failure log the error and return an empty payload."""
    try:
        return func(*args)
    except Exception as exc:  # keep the pipeline running and report the failure
        logger.exception("%s stage failed", name)
        return None, [f"{name} stage failed: {exc}"], []


def stage_classic_models(config, paths):
    """SI, SIR and SEIR simulations with plots."""
    lines = []
    checks = []
    checks.append(check_parameters(config["sir"], {"beta": (0.0, 1e3),
                                                   "gamma": (1e-12, 1e3)}))
    checks = [c for group in checks for c in group]

    try:
        si_model = SIModel(config["si"])
        si_result = si_model.run_simulation()
        viz.plot_si(si_result, os.path.join(paths["images"], "SI_model_result.png"))
        summary = summarize_result(si_result, si_model.N)
        lines.append(f"SI: peak infected {summary['peak_infected']:.1f} on day "
                     f"{summary['peak_day']}; final size {summary['final_size']:.1f}")
    except ValueError as exc:
        logger.error("SI parameter error: %s", exc)
        lines.append(f"SI: parameter error: {exc}")

    try:
        sir_model = SIRModel(config["sir"])
        sir_result = sir_model.run_simulation()
        r0 = sir_model.basic_reproduction_number
        viz.plot_sir(sir_result, os.path.join(paths["images"], "SIR_model_result.png"), r0)
        summary = summarize_result(sir_result, sir_model.N)
        lines.append(f"SIR: R0 = beta/gamma = {r0:.4f}; peak infected "
                     f"{summary['peak_infected']:.1f} on day {summary['peak_day']}; "
                     f"final size {summary['final_size']:.1f}")
    except ValueError as exc:
        logger.error("SIR parameter error: %s", exc)
        lines.append(f"SIR: parameter error: {exc}")

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    viz.plot_seir(seir_result, os.path.join(paths["images"], "SEIR_model_result.png"))
    summary = summarize_result(seir_result, seir_model.N)
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.4f}; peak infected "
                 f"{summary['peak_infected']:.1f} on day {summary['peak_day']}; "
                 f"final size {summary['final_size']:.1f}")
    summary_path = os.path.join(paths["data"], "seir_summary.txt")
    os.makedirs(paths["data"], exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write(f"Basic reproduction number R0: {seir_result['R0_basic']:.4f}\n")
        handle.write(f"Peak infected: {summary['peak_infected']:.1f} "
                     f"(day {summary['peak_day']})\n")
        handle.write(f"Final epidemic size: {summary['final_size']:.1f}\n")
        handle.write(f"Simulated days: {seir_model.days}\n")
    return None, lines, checks


def stage_real_data(config, paths):
    """Load Hubei data, derive S/E/I/R, write processed files and fit models."""
    lines = []
    checks = []
    data_cfg = config["data"]
    population = float(data_cfg["population"])
    checks.append(check_input_file(paths["raw"]))
    processor = DataProcessor()
    if not processor.load_raw_data(paths["raw"]):
        lines.append(f"raw data could not be loaded from {paths['raw']}; stage skipped")
        checks.append(ValidationResult("input_file", False, "raw data not loaded"))
        return (None, None), lines, checks

    lines.append(f"loaded {processor.row_count} rows x {processor.column_count} columns")
    lines.append("column matching log:")
    lines.extend("  " + entry for entry in processor.match_log)
    checks.append(check_raw_table(processor.raw_data))

    daily = processor.compute_daily_values(population, int(data_cfg["latent_days"]))
    checks.append(check_daily_consistency(daily, population))
    processor.save_processed_data(daily, paths["data"])
    lines.append(f"processed series written to {paths['data']} (s, i, r, e .txt)")

    estimator = ParameterEstimator(daily, population)
    estimates = estimator.fit_all()
    write_estimation_report(estimates, population,
                            os.path.join(paths["results"], "parameter_estimation.txt"))
    for name, result in estimates.items():
        values = ", ".join(f"{e.parameter_name}={e.fitted_value:.4g}" for e in result.estimates)
        lines.append(f"{name} fit ({result.method}): {values}; R0={result.basic_reproduction_number:.4f}")
    if not estimates:
        lines.append("no model could be fitted to the data")
    return (daily, estimates), lines, checks


def stage_isolation(config, paths):
    """Seven-state isolation SEIR model with and without isolation."""
    iso_cfg = config["isolation_seir"]
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()
    baseline_cfg = dict(iso_cfg, q=0.0, lambda_val=0.0, alpha=0.0, deltaH=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    def as_dict(model):
        return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
                "R": model.R, "Sq": model.Sq, "Eq": model.Eq, "H": model.H}

    base_dict, iso_dict = as_dict(baseline), as_dict(isolated)
    viz.plot_isolation_comparison(base_dict, iso_dict,
                                  os.path.join(paths["images"], "isolation_comparison.png"))
    population = float(iso_cfg["N"])
    base_peak = float(baseline.I.max())
    iso_peak = float(isolated.I.max())
    base_total = population - baseline.S[-1] - baseline.Sq[-1]
    iso_total = population - isolated.S[-1] - isolated.Sq[-1]
    lines = [
        f"without isolation: peak infected {base_peak:.1f}, total infected {base_total:.1f}",
        f"with isolation:    peak infected {iso_peak:.1f}, total infected {iso_total:.1f}",
        f"peak reduction {100 * (1 - iso_peak / base_peak) if base_peak > 0 else 0.0:.2f}%",
    ]
    return iso_dict, lines, []


def stage_spatial(config, paths):
    """Spatial Brownian model under all isolation strategies."""
    spatial_cfg = config["spatial"]
    rows, runs = spatial_strategy_comparison(spatial_cfg)
    viz.plot_spatial_timeseries(
        {name: run["result"] for name, run in runs.items()},
        os.path.join(paths["images"], "spatial_brownian_timeseries.png"),
    )
    combined = runs["combined_isolation"]
    frames = viz.save_spatial_frames(
        combined["snapshots"], paths["frames"], spatial_cfg["grid_size"],
        stride=int(spatial_cfg.get("frame_stride", 2)),
    )
    write_spatial_comparison(rows, os.path.join(paths["results"],
                                                "spatial_isolation_strategies.csv"))
    lines = [f"{len(frames)} animation frames written to {paths['frames']}"]
    for row in rows:
        lines.append(f"{row['strategy']}: peak infected {row['peak_infected']:.0f} "
                     f"(day {row['peak_day']}), total infected {row['total_infected']:.0f}, "
                     f"peak reduction {row['peak_reduction_percent']:.2f}%")
    return rows, lines, []


def stage_evaluation(config, paths, data_payload):
    """Sensitivity analysis, latent-period comparison and model comparison."""
    lines = []
    seir_cfg = config["seir"]
    pct = float(config["evaluation"]["perturbation_percent"])
    sens_rows = sensitivity_analysis(seir_cfg, pct)
    write_sensitivity_csv(sens_rows, os.path.join(paths["results"], "sensitivity_analysis.csv"))
    indices = write_sensitivity_summary(
        sens_rows, os.path.join(paths["results"], "sensitivity_analysis_summary.txt"))
    for name, value in indices.items():
        lines.append(f"sensitivity index of {name}: {value:.4f}")

    latent_rows = latent_period_comparison(seir_cfg)
    write_latent_comparison(latent_rows,
                            os.path.join(paths["results"], "latent_period_comparison.txt"))
    for row in latent_rows:
        lines.append(f"latent infectiousness={row['infectious_in_latent_period']}: "
                     f"peak {row['peak_infected']:.1f}, total {row['total_infected']:.1f}")

    daily, estimates = data_payload if data_payload else (None, None)
    if daily is not None and estimates:
        comparison_rows = compare_models(estimates, daily)
        best = write_model_comparison(comparison_rows,
                                      os.path.join(paths["results"], "model_comparison.txt"))
        for row in comparison_rows:
            lines.append(f"{row['model']} {row['variable']}: MSE {row['mse']:.4g}, "
                         f"MAE {row['mae']:.4g}, R2 {row['r_squared']:.4f}")
        lines.append(f"best model by average MSE: {best}")
    else:
        lines.append("model comparison skipped (no fitted models)")
    return None, lines, []


def run_pipeline(root, output_dir, config_path, raw_override=None):
    """Execute all stages and write every output artefact.

    Returns:
        int: process exit status (0 on completion).
    """
    if not os.path.isfile(config_path):
        save_config(config_path, DEFAULT_CONFIG)
    config = load_config(config_path)
    if raw_override:
        config["data"]["raw_data_path"] = raw_override
    paths = build_paths(root, output_dir, config["data"]["raw_data_path"])
    ensure_directories(paths)

    classic = _guarded("classic models", stage_classic_models, config, paths)
    data = _guarded("real data", stage_real_data, config, paths)
    isolation = _guarded("isolation model", stage_isolation, config, paths)
    spatial = _guarded("spatial model", stage_spatial, config, paths)
    evaluation = _guarded("evaluation", stage_evaluation, config, paths, data[0])

    checks = classic[2] + data[2] + isolation[2] + spatial[2] + evaluation[2]
    sections = [
        ("1. Classic model simulations (SI, SIR, SEIR)", classic[1]),
        ("2. Real data preprocessing and parameter estimation", data[1]),
        ("3. Isolation SEIR model", isolation[1]),
        ("4. Spatial Brownian model and isolation strategies", spatial[1]),
        ("5. Model evaluation and sensitivity analysis", evaluation[1]),
        ("6. Validation checks", [format_validation(c) for c in checks]),
    ]
    write_analysis_summary(os.path.join(paths["reports"], "analysis_summary.txt"), sections)
    logger.info("pipeline finished; outputs in %s", paths["output"])
    return 0


def parse_arguments(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic model pipeline")
    parser.add_argument("--config", default=os.path.join(PROJECT_ROOT, "config",
                                                         "model_config.json"),
                        help="JSON configuration file")
    parser.add_argument("--output-dir", default="output", help="output directory")
    parser.add_argument("--raw-data", default=None,
                        help="raw Excel data file (relative to the project root)")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_arguments(argv)
    try:
        return run_pipeline(PROJECT_ROOT, args.output_dir, args.config, args.raw_data)
    except OSError as exc:
        logger.error("file system error: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
