"""Command-line entry point: runs every analysis and writes all outputs.

Usage (from the project root):
    python src/main.py [--output-dir output] [--data-file data/epidemic_data.xlsx]
                       [--config overrides.json] [--seed 2024] [--frame-interval 5]
"""

from __future__ import annotations

import argparse
import logging
import random
import sys
from pathlib import Path

import numpy as np

from config import (CONFIG_DIR, DEFAULT_OUTPUT_DIR, RAW_DATA_FILE,
                    default_model_configs, ensure_output_dirs, load_json_config,
                    merge_configs, save_json_config)
from data_processing import DataProcessor
from model_evaluation import (evaluate_prediction, latent_period_comparison,
                              peak_metrics, run_sensitivity_analysis,
                              write_latent_period_comparison,
                              write_model_comparison, write_sensitivity_outputs)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_parameter_estimation
from reporting import write_analysis_summary, write_lines
from validation import validate_model_output
from visualization import (plot_isolation_comparison, plot_seir_model,
                           plot_si_model, plot_sir_model,
                           plot_spatial_timeseries, save_spatial_frame)

LOGGER = logging.getLogger("epidemic")


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion infectious disease modelling.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR),
                        help="root directory for all outputs")
    parser.add_argument("--data-file", default=str(RAW_DATA_FILE),
                        help="Hubei COVID-19 Excel file")
    parser.add_argument("--config", default=None,
                        help="optional JSON file overriding default parameters")
    parser.add_argument("--seed", type=int, default=2024, help="random seed")
    parser.add_argument("--frame-interval", type=int, default=5,
                        help="days between spatial animation frames")
    return parser.parse_args(argv)


def _peak(series):
    """Return (peak value, peak day) of a 1-D series."""
    index = int(np.argmax(series))
    return float(series[index]), index


def write_seir_summary(path, model: SEIRModel, output: dict):
    """Write the key quantities of the SEIR run to a text file."""
    metrics = peak_metrics(output)
    lines = [
        "SEIR model summary",
        "=" * 30,
        f"Population N: {model.N}",
        f"beta: {model.beta}, sigma: {model.sigma}, gamma: {model.gamma}",
        f"Basic reproduction number R0 = beta/gamma: {output['R0_basic']:.6f}",
        f"Peak infectious: {metrics['peak_infected']:.4f} on day {metrics['peak_day']}",
        f"Final susceptible: {output['S'][-1]:.4f}",
        f"Final recovered: {output['R'][-1]:.4f}",
    ]
    return write_lines(path, lines)


def run_classic_models(cfgs, dirs):
    """SI, SIR and SEIR simulations with plots and a SEIR summary."""
    lines = []
    si_model = SIModel(cfgs["SI"])
    si_out = si_model.run_simulation()
    plot_si_model(si_out, dirs["images"] / "SI_model_result.png")
    lines.append(f"SI: final infectious = {si_out['I'][-1]:.2f} after {si_model.days} days")
    issues = validate_model_output(si_out, si_model.N, keys=("S", "I"))
    lines.append("SI validation: " + ("passed" if not issues else "; ".join(issues)))

    sir_model = SIRModel(cfgs["SIR"])
    sir_out = sir_model.run_simulation()
    plot_sir_model(sir_out, dirs["images"] / "SIR_model_result.png")
    peak, day = _peak(sir_out["I"])
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.4f}")
    lines.append(f"SIR: peak infectious = {peak:.2f} on day {day}; "
                 f"final recovered = {sir_out['R'][-1]:.2f}")
    issues = validate_model_output(sir_out, sir_model.N, keys=("S", "I", "R"))
    lines.append("SIR validation: " + ("passed" if not issues else "; ".join(issues)))

    seir_model = SEIRModel(cfgs["SEIR"])
    seir_out = seir_model.run_simulation()
    plot_seir_model(seir_out, dirs["images"] / "SEIR_model_result.png")
    write_seir_summary(dirs["data"] / "seir_summary.txt", seir_model, seir_out)
    peak, day = _peak(seir_out["I"])
    lines.append(f"SEIR: R0 = {seir_out['R0_basic']:.4f}; peak infectious = {peak:.2f} "
                 f"on day {day}")
    issues = validate_model_output(seir_out, seir_model.N)
    lines.append("SEIR validation: " + ("passed" if not issues else "; ".join(issues)))
    return lines


def run_real_data_analysis(cfgs, dirs, data_file):
    """Load Hubei data, derive compartments, fit models, and compare them."""
    est = cfgs["ESTIMATION"]
    population = float(est["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(data_file):
        raise RuntimeError(f"cannot load raw data from {data_file}")
    frame = processor.compute_compartments(population, int(est["incubation_days"]))
    written = processor.write_compartment_files(frame, dirs["data"])
    observed = processor.observed_series()
    lines = [
        f"Loaded {len(processor.raw_data)} records from {data_file}",
        "Compartment files written: " + ", ".join(p.name for p in written),
    ]

    tolerance = float(est["convergence_tolerance"])
    primary = ParameterEstimator(est["algorithm"], tolerance)
    sir_fit = primary.fit_sir(population, observed)
    seir_fit = primary.fit_seir(population, observed)
    cross_check = ParameterEstimator("nelder_mead", tolerance).fit_sir(population, observed)
    write_parameter_estimation(
        dirs["results"] / "parameter_estimation.txt",
        [sir_fit, seir_fit, cross_check],
        {"population": population, "observations": len(observed["I"]),
         "primary algorithm": est["algorithm"]})
    for fit in (sir_fit, seir_fit, cross_check):
        params = ", ".join(f"{e.parameter_name}={e.estimated_value:.4g}" for e in fit.estimates)
        lines.append(f"{fit.model_name} ({fit.algorithm}): {params}; RMSE={fit.rmse:.2f}; "
                     f"converged={fit.converged}")

    evaluations = [
        evaluate_prediction("SIR", observed, sir_fit.predicted),
        evaluate_prediction("SEIR", observed, seir_fit.predicted),
    ]
    notes = ["Errors are in-sample, computed on the infectious (I) and recovered (R) series."]
    write_model_comparison(dirs["results"] / "model_comparison.txt", evaluations, notes)
    for ev in evaluations:
        lines.append(f"{ev.model_name}: MSE={ev.mse:.4g}, MAE={ev.mae:.4g}")
    best = min(evaluations, key=lambda e: e.mse)
    lines.append(f"Best-fitting model by MSE: {best.model_name}")
    return lines


def run_isolation_analysis(cfgs, dirs):
    """Compare the seven-state isolation model with and without isolation."""
    cfg = cfgs["ISOLATION_SEIR"]
    with_iso = IsolationSEIRModel(cfg)
    with_iso.solve_ode()
    without_cfg = dict(cfg)
    without_cfg["q"] = 0.0
    without_cfg["alpha"] = 0.0
    without_iso = IsolationSEIRModel(without_cfg)
    without_iso.solve_ode()
    plot_isolation_comparison(
        with_iso.time,
        {"I": without_iso.I, "R": without_iso.R},
        {"I": with_iso.I, "R": with_iso.R},
        dirs["images"] / "isolation_comparison.png")
    peak_with, day_with = _peak(with_iso.I)
    peak_without, day_without = _peak(without_iso.I)
    lines = [
        f"Peak infectious without isolation: {peak_without:.2f} on day {day_without}",
        f"Peak infectious with isolation: {peak_with:.2f} on day {day_with}",
        f"Reduction in peak: {peak_without - peak_with:.2f}",
        f"Final recovered without/with isolation: {without_iso.R[-1]:.2f} / {with_iso.R[-1]:.2f}",
    ]
    total = with_iso.S + with_iso.E + with_iso.I + with_iso.Sq + with_iso.Eq \
        + with_iso.H + with_iso.R
    max_dev = float(np.max(np.abs(total - cfg["N"])))
    lines.append(f"Population conservation max deviation: {max_dev:.3g}")
    return lines


def run_spatial_analysis(cfgs, dirs, frame_interval):
    """Spatial Brownian simulation with and without isolation strategies."""
    if frame_interval <= 0:
        raise ValueError("frame interval must be a positive integer")
    base = cfgs["SPATIAL"]
    with_iso = SpatialBrownianModel(base).run_simulation(snapshot_interval=frame_interval)
    without_cfg = dict(base)
    without_cfg["v1"] = 0.0
    without_cfg["v2"] = 0.0
    without_iso = SpatialBrownianModel(without_cfg).run_simulation()

    plot_spatial_timeseries(
        {"with isolation": with_iso, "without isolation": without_iso},
        dirs["images"] / "spatial_brownian_timeseries.png")
    for index, snapshot in enumerate(with_iso["snapshots"]):
        save_spatial_frame(snapshot, base["grid_size"],
                           dirs["frames"] / f"frame_{index}.png")

    peak_with, day_with = _peak(with_iso["I"])
    peak_without, day_without = _peak(without_iso["I"])
    return [
        f"Frames written: {len(with_iso['snapshots'])} (every {frame_interval} days)",
        f"Peak infectious with isolation: {peak_with:.1f} on day {day_with}",
        f"Peak infectious without isolation: {peak_without:.1f} on day {day_without}",
        f"Total recovered with / without isolation: {with_iso['R'][-1]:.0f} / "
        f"{without_iso['R'][-1]:.0f}",
        f"Individuals in isolation at peak (with isolation): "
        f"{int(with_iso['isolated'][day_with])}",
    ]


def run_sensitivity(cfgs, dirs):
    """Sensitivity of SEIR outputs to +/- perturbations of beta, sigma, gamma."""
    perturbation = float(cfgs["SENSITIVITY"]["perturbation"])
    scenarios = {"PRD_base": cfgs["SEIR"], "supercritical": {**cfgs["SEIR"], "beta": 0.3}}
    frames = []
    import pandas as pd
    for name, cfg in scenarios.items():
        table = run_sensitivity_analysis(cfg, perturbation)
        table.insert(0, "scenario", name)
        frames.append(table)
    full = pd.concat(frames, ignore_index=True)
    write_sensitivity_outputs(full, dirs["results"] / "sensitivity_analysis.csv",
                              dirs["results"] / "sensitivity_analysis_summary.txt")
    return [f"Sensitivity scenarios: {', '.join(scenarios)}",
            f"Perturbation ratio: +/-{perturbation:.2f}",
            f"Rows written: {len(full)}"]


def run_latent_period(cfgs, dirs):
    """Compare SEIR outputs with and without infectiousness in incubation."""
    scenarios = {"PRD_base": cfgs["SEIR"], "supercritical": {**cfgs["SEIR"], "beta": 0.3}}
    comparisons = latent_period_comparison(scenarios, epsilon_with=1.0)
    write_latent_period_comparison(dirs["results"] / "latent_period_comparison.txt",
                                   comparisons)
    return [f"[{c.scenario}] with_infectiousness={c.with_infectiousness}: "
            f"peak={c.peak_infected:.2f}" for c in comparisons]


def _run_step(title, func, sections, statuses, *args):
    """Run one analysis stage, recording its status and report lines."""
    try:
        lines = func(*args)
        statuses.append((title, "OK"))
    except Exception as exc:  # keep going so that other stages still run
        LOGGER.exception("stage '%s' failed", title)
        lines = [f"Stage failed: {exc}"]
        statuses.append((title, f"FAILED ({exc})"))
    sections.append((title, lines))


def build_configs(override_path):
    """Default parameters, optionally overridden by a JSON file."""
    cfgs = default_model_configs()
    if override_path:
        cfgs = merge_configs(cfgs, load_json_config(override_path))
    return cfgs


def main(argv=None) -> int:
    """Run the full analysis pipeline. Returns a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    if args.frame_interval <= 0:
        LOGGER.error("--frame-interval must be positive")
        return 1
    try:
        cfgs = build_configs(args.config)
    except ValueError as exc:
        LOGGER.error("configuration error: %s", exc)
        return 1
    dirs = ensure_output_dirs(args.output_dir)
    try:
        save_json_config(cfgs, CONFIG_DIR / "model_configs.json")
    except OSError as exc:
        LOGGER.warning("could not save configuration file: %s", exc)

    random.seed(args.seed)
    np.random.seed(args.seed)

    sections, statuses = [], []
    _run_step("Classic models (SI, SIR, SEIR)", run_classic_models, sections, statuses,
              cfgs, dirs)
    _run_step("Real data modelling and verification", run_real_data_analysis,
              sections, statuses, cfgs, dirs, args.data_file)
    _run_step("Isolation SEIR model", run_isolation_analysis, sections, statuses,
              cfgs, dirs)
    _run_step("Spatial Brownian model", run_spatial_analysis, sections, statuses,
              cfgs, dirs, args.frame_interval)
    _run_step("Sensitivity analysis", run_sensitivity, sections, statuses, cfgs, dirs)
    _run_step("Latent period comparison", run_latent_period, sections, statuses,
              cfgs, dirs)

    report_sections = [("Run status", [f"{title}: {status}" for title, status in statuses])]
    report_sections.extend(sections)
    write_analysis_summary(dirs["reports"] / "analysis_summary.txt", report_sections)
    LOGGER.info("analysis complete; outputs in %s", dirs["root"])
    return 0 if all(status == "OK" for _, status in statuses) else 2


if __name__ == "__main__":
    sys.exit(main())
