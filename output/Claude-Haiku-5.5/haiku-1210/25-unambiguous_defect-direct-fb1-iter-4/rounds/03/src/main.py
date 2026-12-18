"""Command-line entry point for the epidemic modelling pipeline.

Usage (from any directory)::

    python src/main.py [--config CONFIG.json] [--output DIR]
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

from config import ensure_output_dirs, load_config, resolve_path, save_config
from data_processing import DataProcessor
from model_evaluation import (evaluate_prediction_models, latent_period_comparison,
                              sensitivity_analysis, write_latent_comparison,
                              write_model_comparison, write_sensitivity_outputs)
from models.isolation_seir_model import IsolationSEIRModel
from models.si_model import SIModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_parameters, write_parameter_estimation
import visualization as viz

logger = logging.getLogger("epidemic")


# ------------------------------------------------------------------ stages
def stage_si(cfg, dirs, summary):
    """SI model simulation and plot."""
    result = SIModel(cfg["si"]).run_simulation()
    viz.plot_si_result(result, dirs["images"] / "SI_model_result.png")
    summary["si"] = {"final_S": float(result["S"][-1]), "final_I": float(result["I"][-1])}


def stage_sir(cfg, dirs, summary):
    """SIR model simulation, R0 and plots."""
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    r0 = model.basic_reproduction_number()
    viz.plot_sir_result(result, dirs["images"] / "SIR_model_result.png", basic_r0=r0)
    summary["sir"] = {"R0_basic": r0, "peak_I": float(np.max(result["I"])),
                      "final_R": float(result["R"][-1])}


def stage_seir(cfg, dirs, summary):
    """SEIR model simulation, plot and summary file."""
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    viz.plot_seir_result(result, dirs["images"] / "SEIR_model_result.png")
    peak_index = int(np.argmax(result["I"]))
    summary["seir"] = {"R0_basic": result["R0_basic"],
                       "peak_I": float(result["I"][peak_index]),
                       "peak_day": peak_index,
                       "final_R": float(result["R"][-1])}
    lines = [
        "SEIR model summary",
        "=" * 30,
        f"N = {model.N}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious count = {summary['seir']['peak_I']:.2f} on day {peak_index}",
        f"Final recovered count = {summary['seir']['final_R']:.2f}",
        f"Final susceptible count = {result['S'][-1]:.2f}",
    ]
    (dirs["data"] / "seir_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def stage_isolation(cfg, dirs, summary):
    """Isolation SEIR model with and without isolation measures."""
    iso_cfg = cfg["isolation"]
    isolated = IsolationSEIRModel(iso_cfg).solve_ode()
    baseline = IsolationSEIRModel(dict(iso_cfg, q=0.0, lambda_val=0.0, alpha=0.0)).solve_ode()
    viz.plot_isolation_comparison(baseline, isolated, dirs["images"] / "isolation_comparison.png")

    def ever(res):
        return float((res["E"] + res["Eq"] + res["I"] + res["H"] + res["R"])[-1])

    summary["isolation"] = {
        "peak_I_isolated": float(np.max(isolated["I"])),
        "peak_I_baseline": float(np.max(baseline["I"])),
        "ever_infected_isolated": ever(isolated),
        "ever_infected_baseline": ever(baseline),
    }


def stage_spatial(cfg, dirs, summary):
    """Spatial Brownian model, isolation strategy comparison, plots and frames."""
    spatial_cfg = cfg["spatial"]
    primary = SpatialBrownianModel(spatial_cfg).run_simulation()
    baseline = SpatialBrownianModel(dict(spatial_cfg, v1=0.0, v2=0.0)).run_simulation()
    viz.plot_spatial_timeseries(primary, baseline,
                                dirs["images"] / "spatial_brownian_timeseries.png")
    frames = viz.save_spatial_frames(primary["snapshots"], dirs["frames"],
                                     grid_size=spatial_cfg["grid_size"],
                                     every=spatial_cfg.get("frame_interval", 5))

    strategies = {
        "no isolation": (0.0, 0.0),
        "exposed isolation only": (spatial_cfg["v1"], 0.0),
        "infectious isolation only": (0.0, spatial_cfg["v2"]),
        "both isolation strategies": (spatial_cfg["v1"], spatial_cfg["v2"]),
    }
    strategy_results = {}
    for name, (v1, v2) in strategies.items():
        run = SpatialBrownianModel(dict(spatial_cfg, v1=v1, v2=v2)).run_simulation(
            record_snapshots=False)
        strategy_results[name] = {
            "peak_I": float(np.max(run["I"])),
            "ever_infected": float(run["num"] - run["S"][-1]) if "num" in run
            else float(spatial_cfg["num_individuals"] - run["S"][-1]),
        }

    peak_base = float(np.max(baseline["I"]))
    peak_iso = float(np.max(primary["I"]))
    summary["spatial"] = {
        "peak_I_isolated": peak_iso,
        "peak_I_baseline": peak_base,
        "peak_reduction": (1.0 - peak_iso / peak_base) if peak_base > 0 else float("nan"),
        "ever_infected_isolated": float(spatial_cfg["num_individuals"] - primary["S"][-1]),
        "ever_infected_baseline": float(spatial_cfg["num_individuals"] - baseline["S"][-1]),
        "frames": len(frames),
        "strategies": strategy_results,
    }


def stage_real_data(cfg, dirs, summary):
    """Load real data, derive compartments, estimate parameters and compare models."""
    data_cfg = cfg["data"]
    processor = DataProcessor()
    path = resolve_path(data_cfg["path"])
    if not processor.load_raw_data(path):
        raise RuntimeError(f"could not load data from {path}")
    for line in processor.match_log:
        logger.info("Field match: %s", line)

    population = float(data_cfg["population"])
    compartments = processor.compute_compartments(
        population=population, latent_window=int(data_cfg["latent_window"]))
    processor.save_text_outputs(compartments, dirs["data"])
    issues = processor.check_consistency(compartments, population)

    I_obs = compartments["I"].to_numpy(float)
    R_obs = compartments["R"].to_numpy(float)
    E_obs = compartments["E"].to_numpy(float)

    estimates = estimate_parameters(I_obs, R_obs, E_obs, population)
    write_parameter_estimation(estimates, dirs["results"] / "parameter_estimation.txt")

    comparison = evaluate_prediction_models(I_obs, R_obs, E_obs, population,
                                            train_fraction=float(data_cfg["train_fraction"]))
    write_model_comparison(comparison, dirs["results"] / "model_comparison.txt")

    summary["data"] = {"rows": int(len(compartments)), "issues": issues,
                       "match_log": list(processor.match_log)}
    summary["estimation"] = estimates
    summary["comparison"] = comparison


def stage_sensitivity(cfg, dirs, summary):
    """One-at-a-time sensitivity analysis of the SEIR model."""
    changes = cfg["sensitivity"]["relative_changes"]
    df = sensitivity_analysis(cfg["seir"], changes)
    elasticities = write_sensitivity_outputs(
        df, dirs["results"] / "sensitivity_analysis.csv",
        dirs["results"] / "sensitivity_analysis_summary.txt")
    summary["sensitivity"] = elasticities


def stage_latent(cfg, dirs, summary):
    """Comparison of models with and without incubation-period infectiousness."""
    rows = latent_period_comparison(cfg["seir"])
    write_latent_comparison(rows, dirs["results"] / "latent_period_comparison.txt")
    summary["latent"] = rows


STAGES = [
    ("SI model", stage_si),
    ("SIR model", stage_sir),
    ("SEIR model", stage_seir),
    ("Isolation SEIR model", stage_isolation),
    ("Spatial Brownian model", stage_spatial),
    ("Real data modelling", stage_real_data),
    ("Sensitivity analysis", stage_sensitivity),
    ("Latent period comparison", stage_latent),
]


# ------------------------------------------------------------------ report
def _fmt(value):
    if isinstance(value, (float, np.floating)):
        return f"{float(value):.4g}"
    return str(value)


def write_analysis_report(summary, errors, path):
    """Write the brief analysis report to output/reports/analysis_summary.txt."""
    lines = ["Analysis Summary", "=" * 60, ""]

    def section(title):
        lines.append(title)
        lines.append("-" * len(title))

    section("1. Model fit assessment")
    if "si" in summary:
        lines.append(f"SI: final susceptible {_fmt(summary['si']['final_S'])}, "
                     f"final infectious {_fmt(summary['si']['final_I'])}")
    if "sir" in summary:
        lines.append(f"SIR: R0 = {_fmt(summary['sir']['R0_basic'])}, peak I = "
                     f"{_fmt(summary['sir']['peak_I'])}")
    if "seir" in summary:
        lines.append(f"SEIR: R0 = {_fmt(summary['seir']['R0_basic'])}, peak I = "
                     f"{_fmt(summary['seir']['peak_I'])} on day {summary['seir']['peak_day']}")
    if "data" in summary:
        lines.append(f"Real data rows used: {summary['data']['rows']}; "
                     f"integrity issues: {len(summary['data']['issues'])}")
    lines.append("")

    section("2. Parameter estimation results")
    for name, res in summary.get("estimation", {}).items():
        if "error" in res:
            lines.append(f"{name}: failed ({res['error']})")
        else:
            params = ", ".join(f"{k}={_fmt(v)}" for k, v in res.items()
                               if not k.endswith("_se") and not k.startswith("rmse")
                               and k != "success")
            lines.append(f"{name}: {params}")
    lines.append("")

    section("3. Prediction accuracy analysis")
    comparison = summary.get("comparison", {})
    for name in ("SI", "SIR", "SEIR"):
        entry = comparison.get(name)
        if entry is None:
            continue
        if "error" in entry:
            lines.append(f"{name}: failed ({entry['error']})")
        else:
            lines.append(f"{name}: test MSE(I) = {_fmt(entry['test_mse_I'])}, "
                         f"test MAE(I) = {_fmt(entry['test_mae_I'])}")
    lines.append("")

    section("4. Sensitivity analysis results")
    for param, values in summary.get("sensitivity", {}).items():
        lines.append(f"{param}: peak elasticity {_fmt(values['peak_infected'])}, "
                     f"final-size elasticity {_fmt(values['final_recovered'])}")
    lines.append("")

    section("5. Isolation and spatial results")
    if "isolation" in summary:
        iso = summary["isolation"]
        lines.append(f"Isolation SEIR: peak I {_fmt(iso['peak_I_isolated'])} with isolation "
                     f"vs {_fmt(iso['peak_I_baseline'])} without; ever infected "
                     f"{_fmt(iso['ever_infected_isolated'])} vs "
                     f"{_fmt(iso['ever_infected_baseline'])}")
    if "spatial" in summary:
        sp = summary["spatial"]
        lines.append(f"Spatial model: peak I {_fmt(sp['peak_I_isolated'])} with isolation vs "
                     f"{_fmt(sp['peak_I_baseline'])} without (reduction "
                     f"{_fmt(sp['peak_reduction'])})")
        for name, res in sp["strategies"].items():
            lines.append(f"  - {name}: peak I {_fmt(res['peak_I'])}, "
                         f"ever infected {_fmt(res['ever_infected'])}")
    lines.append("")

    section("6. Model comparison conclusions")
    if "comparison" in comparison and comparison.get("_split_index") is not None:
        lines.append("See results/model_comparison.txt for the detailed error metrics.")
    if "latent" in summary:
        base, last = summary["latent"][0], summary["latent"][-1]
        lines.append(f"Latent-period infectiousness raises peak infection from "
                     f"{_fmt(base['peak_infected'])} to {_fmt(last['peak_infected'])}.")
    lines.append("")

    section("Errors and warnings")
    if errors:
        for name, message in errors:
            lines.append(f"- {name}: {message}")
    else:
        lines.append("No stage reported errors.")
    lines.append("")

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path


# -------------------------------------------------------------------- main
def run_pipeline(config_path=None, output_dir=None):
    """Execute all stages; failures are recorded and do not stop the pipeline."""
    try:
        cfg = load_config(config_path)
    except ValueError as exc:
        logger.error("Configuration problem, using defaults: %s", exc)
        cfg = load_config(None)
    if output_dir is not None:
        cfg["output_dir"] = str(output_dir)

    dirs = ensure_output_dirs(cfg["output_dir"])
    save_config(cfg, dirs["root"] / "config_used.json")

    summary = {}
    errors = []
    for name, stage in STAGES:
        logger.info("Starting stage: %s", name)
        try:
            stage(cfg, dirs, summary)
            logger.info("Finished stage: %s", name)
        except Exception as exc:  # keep the pipeline running and report later
            logger.error("Stage '%s' failed: %s", name, exc)
            logger.debug("Traceback", exc_info=True)
            errors.append((name, str(exc)))

    write_analysis_report(summary, errors, dirs["reports"] / "analysis_summary.txt")
    logger.info("Report written to %s", dirs["reports"] / "analysis_summary.txt")
    return summary, errors


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian epidemic models")
    parser.add_argument("--config", default=None, help="optional JSON configuration file")
    parser.add_argument("--output", default=None, help="output directory (default: output/)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_pipeline(args.config, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
