"""Main entry point: runs all models, the data pipeline, analyses and reports.

Usage (from the project root):
    python src/main.py [--config config.json] [--data data/epidemic_data.xlsx]
                       [--output output]
"""

import argparse
import datetime
import logging
import os
import sys

import numpy as np

from config import DEFAULT_CONFIG, load_config, save_config
from data_processing import DataProcessor
from io_utils import write_text
from model_comparison import (
    build_comparison_rows,
    epidemic_metrics,
    run_latent_period_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (
    ParameterEstimator,
    simulate_seir,
    simulate_si,
    simulate_sir,
    write_estimation_report,
)
import plotting
from sensitivity_analysis import SensitivityAnalysis

logger = logging.getLogger("epidemic")


def build_directories(output_root):
    """Create the output directory structure and return the important paths."""
    paths = {
        "root": output_root,
        "images": os.path.join(output_root, "images"),
        "frames": os.path.join(output_root, "images", "spatial_spread_frames"),
        "data": os.path.join(output_root, "data"),
        "results": os.path.join(output_root, "results"),
        "reports": os.path.join(output_root, "reports"),
    }
    for key in ("images", "frames", "data", "results", "reports"):
        os.makedirs(paths[key], exist_ok=True)
    return paths


def run_safely(label, function, *args, **kwargs):
    """Run one pipeline stage; log and swallow exceptions so later stages still run."""
    try:
        logger.info("=== %s ===", label)
        return function(*args, **kwargs)
    except Exception as exc:  # the program must not crash on a single stage
        logger.error("%s failed: %s", label, exc, exc_info=logger.isEnabledFor(logging.DEBUG))
        return None


def run_boundary_checks():
    """Demonstrate that unusual parameter values are rejected without crashing."""
    cases = [
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
        ("inconsistent initial population", {"S0": 10}),
    ]
    for label, override in cases:
        config = dict(DEFAULT_CONFIG["sir"])
        config.update(override)
        try:
            SIRModel(config).run_simulation()
            logger.info("Boundary case '%s' was accepted", label)
        except ValueError as exc:
            logger.warning("Boundary case '%s' rejected: %s", label, exc)


def run_si(config, paths):
    """SI model with the PRD parameters."""
    result = SIModel(config).run_simulation()
    plotting.plot_si(result, os.path.join(paths["images"], "SI_model_result.png"))
    return result


def run_sir(config, paths):
    """SIR model with the PRD parameters."""
    model = SIRModel(config)
    result = model.run_simulation()
    plotting.plot_sir(result, os.path.join(paths["images"], "SIR_model_result.png"),
                      title=f"SIR model (R0 = {model.basic_reproduction_number:.2f})")
    return {"result": result, "R0": model.basic_reproduction_number}


def run_seir(config, paths):
    """SEIR model and its summary file."""
    result = SEIRModel(config).run_simulation()
    plotting.plot_seir(result, os.path.join(paths["images"], "SEIR_model_result.png"))
    metrics = epidemic_metrics(result)
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Simulated days: {len(result['time']) - 1}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious: {metrics['peak_infectious']:.2f} on day {metrics['peak_day']}",
        f"Final epidemic size: {metrics['final_size']:.2f}",
        f"Final recovered: {metrics['final_recovered']:.2f}",
    ]
    write_text(os.path.join(paths["data"], "seir_summary.txt"), lines)
    return result


def run_isolation(config, paths):
    """Isolation SEIR model compared against a baseline without isolation."""
    isolated_model = IsolationSEIRModel(config)
    isolated_model.solve_ode()
    baseline_config = dict(config)
    baseline_config.update({"q": 0.0, "alpha": 0.0, "lambda_val": 0.0, "deltaH": 0.0})
    baseline_model = IsolationSEIRModel(baseline_config)
    baseline_model.solve_ode()
    plotting.plot_isolation_comparison(
        baseline_model.as_dict(), isolated_model.as_dict(),
        os.path.join(paths["images"], "isolation_comparison.png"))
    return {
        "peak_I_baseline": float(np.max(baseline_model.I)),
        "peak_I_isolation": float(np.max(isolated_model.I)),
        "final_R_baseline": float(baseline_model.R[-1]),
        "final_R_isolation": float(isolated_model.R[-1]),
    }


def run_spatial(spatial_config, strategies, paths):
    """Spatial Brownian model for each isolation strategy."""
    runs = {}
    summaries = []
    primary_model = None
    for strategy in strategies:
        config = dict(spatial_config)
        config.update({
            "v1": strategy["v1"],
            "v2": strategy["v2"],
            "isolation_duration": strategy["isolation_duration"],
        })
        model = SpatialBrownianModel(config)
        result = model.run_simulation()
        runs[strategy["name"]] = result
        summaries.append({
            "name": strategy["name"],
            "peak_I": float(np.max(result["I"])),
            "peak_day": int(np.argmax(result["I"])),
            "final_R": float(result["R"][-1]),
            "total_infected": float(result["R"][-1] + result["I"][-1] + result["E"][-1]),
        })
        primary_model = model
    plotting.plot_spatial_timeseries(
        runs, os.path.join(paths["images"], "spatial_brownian_timeseries.png"))
    if primary_model is not None and primary_model.snapshots:
        frames = plotting.save_spatial_frames(primary_model.snapshots,
                                              spatial_config["grid_size"], paths["frames"])
        logger.info("Saved %d spatial frames", len(frames))
    return summaries


def run_data_pipeline(config, paths, report):
    """Load Hubei data, derive daily S, E, I, R and write the processed files."""
    processor = DataProcessor()
    data_path = config["paths"]["data"]
    if not processor.load_raw_data(data_path):
        report["data_note"] = f"data file {data_path} could not be loaded"
        return None
    report["column_matching"] = list(processor.match_log)
    daily = processor.compute_daily_seir(config["data"]["population"],
                                         int(config["data"]["incubation_days"]))
    processor.save_processed_series(daily, paths["data"])
    report["data_note"] = (f"{data_path}, {len(daily)} daily records, "
                           f"population N = {config['data']['population']}")
    return daily


def run_estimation_and_comparison(daily, config, paths, report):
    """Fit SI, SIR and SEIR models, compute prediction errors and write reports."""
    population = float(config["data"]["population"])
    observed_i = daily["I"].to_numpy(dtype=float)
    observed_r = daily["R"].to_numpy(dtype=float)
    observed_e = daily["E"].to_numpy(dtype=float)
    estimator = ParameterEstimator(**config["estimation"])
    results = [
        estimator.estimate_si(observed_i, population),
        estimator.estimate_sir(observed_i, observed_r, population),
        estimator.estimate_seir(observed_i, observed_r, observed_e, population),
    ]
    write_estimation_report(results, os.path.join(paths["results"], "parameter_estimation.txt"),
                            report.get("data_note", ""))
    fitted = {r.model_name: r.fitted_parameters for r in results}
    n_days = observed_i.size
    i0 = max(float(observed_i[0]), 1.0)
    r0 = max(float(observed_r[0]), 0.0)
    e0 = max(float(observed_e[0]), 0.0)
    predictions = {
        "SI": {"I": simulate_si(fitted["SI"]["beta"], population, i0, n_days)["I"]},
        "SIR": simulate_sir(fitted["SIR"]["beta"], fitted["SIR"]["gamma"],
                            population, i0, r0, n_days),
        "SEIR": simulate_seir(fitted["SEIR"]["beta"], fitted["SEIR"]["sigma"],
                              fitted["SEIR"]["gamma"], population, e0, i0, r0, n_days),
    }
    rows = build_comparison_rows({"I": observed_i, "R": observed_r}, predictions)
    write_model_comparison(rows, os.path.join(paths["results"], "model_comparison.txt"))
    report["estimation"] = results
    report["comparison_rows"] = rows
    return results


def run_sensitivity(seir_config, sens_config, paths):
    """One-at-a-time sensitivity analysis written to CSV and a summary file."""
    analysis = SensitivityAnalysis(**sens_config)
    frame = analysis.run(seir_config)
    lines = analysis.summarize(frame)
    analysis.save(frame, os.path.join(paths["results"], "sensitivity_analysis.csv"),
                  os.path.join(paths["results"], "sensitivity_analysis_summary.txt"), lines)
    return lines


def write_analysis_report(paths, report):
    """Write the brief analysis summary covering all analyses that were run."""
    lines = [
        "Analysis summary",
        "Generated: " + datetime.datetime.now().isoformat(timespec="seconds"),
        "=" * 60,
        "",
        "1. Model fit assessment",
    ]
    lines.append(f"   Data: {report.get('data_note', 'not available')}")
    for item in report.get("column_matching", []):
        lines.append(f"   column matching: {item}")
    for key in ("SI", "SIR", "SEIR"):
        if key in report.get("model_lines", {}):
            lines.append("   " + report["model_lines"][key])
    lines.append("")
    lines.append("2. Parameter estimation results")
    for result in report.get("estimation", []):
        params = ", ".join(f"{n}={result.fitted_parameters[n]:.5g}"
                           for n in result.parameter_names)
        lines.append(f"   {result.model_name}: {params}; RMSE={result.estimation_error:.4g}")
    lines.append("")
    lines.append("3. Prediction accuracy analysis")
    for row in report.get("comparison_rows", []):
        lines.append(f"   {row['model']} {row['variable']}: MSE={row['mse']:.4g}, MAE={row['mae']:.4g}")
    lines.append("")
    lines.append("4. Sensitivity analysis results")
    for item in report.get("sensitivity_lines", []):
        lines.append("   " + item)
    lines.append("")
    lines.append("5. Isolation and spatial analysis")
    for item in report.get("isolation_lines", []):
        lines.append("   " + item)
    for row in report.get("spatial_rows", []):
        lines.append(f"   spatial [{row['name']}]: peak I={row['peak_I']:.1f} on day "
                     f"{row['peak_day']}, total infected={row['total_infected']:.1f}")
    lines.append("")
    lines.append("6. Model comparison conclusions")
    rows = report.get("comparison_rows", [])
    if rows:
        best = min((r for r in rows if r["variable"] == "I"), key=lambda r: r["mse"],
                   default=None)
        if best:
            lines.append(f"   Lowest infectious-count MSE: {best['model']} "
                         f"(MSE={best['mse']:.4g}).")
    lines.append("   Models with recovery dynamics (SIR, SEIR) are expected to describe "
                 "the observed curve better than the SI model, which has no recovery.")
    lines.append("   Infectiousness during the latent period increases the basic "
                 "reproduction number and the peak of the epidemic.")
    write_text(os.path.join(paths["reports"], "analysis_summary.txt"), lines)


def parse_arguments(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian epidemic models")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--data", default=None, help="Path to epidemic_data.xlsx")
    parser.add_argument("--output", default=None, help="Output directory")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_arguments(argv)
    config = load_config(args.config)
    if args.data:
        config["paths"]["data"] = args.data
    if args.output:
        config["paths"]["output"] = args.output
    paths = build_directories(config["paths"]["output"])
    save_config(config, os.path.join(paths["root"], "config_used.json"))
    report = {}

    run_boundary_checks()
    run_safely("SI model", run_si, config["si"], paths)
    sir_info = run_safely("SIR model", run_sir, config["sir"], paths)
    if sir_info:
        report["model_lines"] = {"SIR": f"SIR basic reproduction number R0 = {sir_info['R0']:.4f}"}
    run_safely("SEIR model", run_seir, config["seir"], paths)
    isolation = run_safely("Isolation SEIR", run_isolation, config["isolation"], paths)
    if isolation:
        report["isolation_lines"] = [
            f"peak infectious: {isolation['peak_I_baseline']:.1f} without isolation vs "
            f"{isolation['peak_I_isolation']:.1f} with isolation",
            f"final recovered: {isolation['final_R_baseline']:.1f} without isolation vs "
            f"{isolation['final_R_isolation']:.1f} with isolation",
        ]
    spatial_rows = run_safely("Spatial Brownian model", run_spatial,
                              config["spatial"], config["isolation_strategies"], paths)
    report["spatial_rows"] = spatial_rows or []

    daily = run_safely("Data pipeline", run_data_pipeline, config, paths, report)
    if daily is not None:
        run_safely("Parameter estimation and comparison", run_estimation_and_comparison,
                   daily, config, paths, report)
    else:
        report.setdefault("data_note", "data pipeline did not run")

    run_safely("Latent period comparison", run_latent_period_comparison,
               config["seir"], os.path.join(paths["results"], "latent_period_comparison.txt"))
    sensitivity_lines = run_safely("Sensitivity analysis", run_sensitivity,
                                   config["seir"], config["sensitivity"], paths)
    report["sensitivity_lines"] = sensitivity_lines or ["sensitivity analysis not available"]
    run_safely("Analysis report", write_analysis_report, paths, report)
    logger.info("All outputs written to %s", os.path.abspath(paths["root"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
