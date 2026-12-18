"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py [--config config/model_params.json]
                       [--output-dir output] [--data-path data/epidemic_data.xlsx]
"""

import argparse
import logging
import os
import sys

import numpy as np

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import load_config, save_config, validate_config  # noqa: E402
from data_processing import DataProcessor, save_compartment_files  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_all, write_estimation_report  # noqa: E402
from utils import ensure_dirs, setup_logging, write_text  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

PROJECT_ROOT = os.path.dirname(_SRC_DIR)
logger = logging.getLogger("main")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--output-dir", default=None, help="output directory")
    parser.add_argument("--data-path", default=None, help="Excel file with COVID-19 data")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def resolve_path(path):
    """Interpret relative paths relative to the project root."""
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)


def build_layout(output_dir):
    """Return the directory layout of the output tree (see PRD section 5.5)."""
    layout = {"base": output_dir}
    layout["images"] = os.path.join(output_dir, "images")
    layout["frames"] = os.path.join(layout["images"], "spatial_spread_frames")
    for name in ("data", "results", "reports", "config", "backup"):
        layout[name] = os.path.join(output_dir, name)
    return layout


def _fmt(value):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)


def _isolation_arrays(model):
    return {
        "time": model.time, "S": model.S, "E": model.E, "I": model.I,
        "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
    }


# ---------------------------------------------------------------- stages

def run_si(config, layout, summary):
    """SI model simulation and plot."""
    model = SIModel(config["si"])
    result = model.run_simulation()
    plot_si(result, os.path.join(layout["images"], "SI_model_result.png"))
    summary["si"] = {
        "peak_I": float(result["I"].max()),
        "final_S": float(result["S"][-1]),
        "final_I": float(result["I"][-1]),
    }
    logger.info("SI model: final I = %.1f", summary["si"]["final_I"])


def run_sir(config, layout, summary):
    """SIR simulation, plots, and handling of unusual parameter values."""
    sir_cfg = config["sir"]
    try:
        model = SIRModel(sir_cfg)
        result = model.run_simulation()
    except ValueError as exc:
        logger.error("SIR configuration rejected: %s", exc)
        summary["sir"] = {"error": str(exc)}
        return
    plot_sir(result, os.path.join(layout["images"], "SIR_model_result.png"),
             model.beta, model.gamma)

    edge_log = []
    for override in ({"gamma": 0.0}, {"beta": -0.05}):
        try:
            SIRModel(dict(sir_cfg, **override)).run_simulation()
            edge_log.append(f"accepted {override}")
        except ValueError as exc:
            edge_log.append(f"rejected {override}: {exc}")
            logger.warning("Unusual SIR parameters handled: %s", exc)

    summary["sir"] = {
        "R0": model.basic_reproduction_number,
        "peak_I": float(result["I"].max()),
        "final_R": float(result["R"][-1]),
        "edge_cases": edge_log,
    }


def run_seir(config, layout, summary):
    """SEIR simulation, plot and summary file."""
    model = SEIRModel(config["seir"])
    result = model.run_simulation()
    plot_seir(result, os.path.join(layout["images"], "SEIR_model_result.png"))
    peak_index = int(np.argmax(result["I"]))
    summary["seir"] = {
        "R0_basic": result["R0_basic"],
        "peak_I": float(result["I"][peak_index]),
        "peak_day": peak_index,
        "final_R": float(result["R"][-1]),
    }
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"N = {model.N:g}, beta = {model.beta}, sigma = {model.sigma}, "
        f"gamma = {model.gamma}, r = {model.r}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious: {summary['seir']['peak_I']:.1f} on day {peak_index}",
        f"Final recovered: {summary['seir']['final_R']:.1f}",
        f"Final susceptible: {float(result['S'][-1]):.1f}",
    ]
    write_text(os.path.join(layout["data"], "seir_summary.txt"),
               "\n".join(lines) + "\n", layout["backup"])


def run_data_pipeline(config, layout, summary):
    """Load real data, derive S/E/I/R, estimate parameters and compare models."""
    processor = DataProcessor()
    raw_path = resolve_path(config["paths"]["raw_data"])
    if not processor.load_raw_data(raw_path):
        logger.error("Real-data pipeline skipped: could not load %s", raw_path)
        summary["data"] = {"loaded": False}
        return
    for message in processor.validate_raw_data():
        logger.info("Validation: %s", message)

    population = float(config["data"]["population"])
    latent_days = int(config["data"]["latent_days"])
    compartments = processor.compute_seir_series(population, latent_days)
    save_compartment_files(compartments, layout["data"], layout["backup"])

    estimates = estimate_all(compartments, population)
    write_estimation_report(estimates, os.path.join(layout["results"], "parameter_estimation.txt"),
                            layout["backup"])
    comparison = compare_models(compartments, estimates, population,
                                os.path.join(layout["results"], "model_comparison.txt"),
                                layout["backup"])
    summary["data"] = {
        "loaded": True,
        "rows": len(compartments),
        "match_log": processor.match_log,
        "validation": processor.validate_raw_data(),
        "estimates": estimates,
        "comparison": comparison,
    }


def run_isolation(config, layout, summary):
    """Seven-state isolation model with and without isolation measures."""
    base = dict(config["isolation"])
    after = IsolationSEIRModel(base)
    after.solve_ode()
    before = IsolationSEIRModel(dict(base, q=0.0, alpha=0.0))
    before.solve_ode()

    plot_isolation_comparison(_isolation_arrays(before), _isolation_arrays(after),
                              after.N, os.path.join(layout["images"], "isolation_comparison.png"))
    peak_before = float(before.I.max())
    peak_after = float(after.I.max())
    infected_before = float(before.N - before.S[-1] - before.Sq[-1])
    infected_after = float(after.N - after.S[-1] - after.Sq[-1])
    reduction = 100.0 * (peak_before - peak_after) / peak_before if peak_before > 0 else 0.0
    summary["isolation"] = {
        "peak_before": peak_before,
        "peak_after": peak_after,
        "reduction_percent": reduction,
        "infected_before": infected_before,
        "infected_after": infected_after,
    }


def run_spatial(config, layout, summary):
    """Spatial Brownian-motion model with and without isolation, plus frames."""
    base = dict(config["spatial"])
    frame_interval = max(1, int(base.get("frame_interval", 5)))
    with_iso = SpatialBrownianModel(base).run_simulation()
    without_iso = SpatialBrownianModel(dict(base, v1=0.0, v2=0.0)).run_simulation()

    plot_spatial_timeseries(with_iso, without_iso,
                            os.path.join(layout["images"], "spatial_brownian_timeseries.png"))
    frames = with_iso["snapshots"][::frame_interval]
    save_spatial_frames(frames, layout["frames"], base["grid_size"])

    summary["spatial"] = {
        "peak_I_isolation": float(with_iso["I"].max()),
        "peak_day_isolation": int(np.argmax(with_iso["I"])),
        "peak_I_no_isolation": float(without_iso["I"].max()),
        "peak_day_no_isolation": int(np.argmax(without_iso["I"])),
        "final_R_isolation": float(with_iso["R"][-1]),
        "final_R_no_isolation": float(without_iso["R"][-1]),
        "frames": len(frames),
    }


def run_evaluation(config, layout, summary):
    """Sensitivity analysis and latent-period infectiousness comparison."""
    factors = config["sensitivity"]["factors"]
    elasticities = sensitivity_analysis(
        config["sir"], config["seir"], factors,
        os.path.join(layout["results"], "sensitivity_analysis.csv"),
        os.path.join(layout["results"], "sensitivity_analysis_summary.txt"),
        layout["backup"])
    latent = latent_period_comparison(
        config["seir"], config["latent_comparison"]["latent_infectiousness"],
        os.path.join(layout["results"], "latent_period_comparison.txt"),
        layout["backup"])
    summary["sensitivity"] = elasticities
    summary["latent"] = latent


def write_analysis_summary(summary, path, backup_dir=None):
    """Assemble the brief analysis report (output/reports/analysis_summary.txt)."""
    data = summary.get("data") or {}
    estimates = data.get("estimates", {})
    comparison = data.get("comparison", {})
    lines = [
        "Analysis summary: Markov chain infectious disease models with Brownian motion",
        "=" * 78,
        "",
        "1. Model fit assessment (simulated dynamics)",
    ]
    simple = (("SI", "si"), ("SIR", "sir"), ("SEIR", "seir"))
    for name, key in simple:
        block = summary.get(key, {})
        if not block:
            lines.append(f"   {name}: no result")
        elif "error" in block:
            lines.append(f"   {name}: not run ({block['error']})")
        else:
            lines.append(f"   {name}: peak infectious = {_fmt(block.get('peak_I'))}, "
                         f"final recovered/susceptible = "
                         f"{_fmt(block.get('final_R', block.get('final_S')))}")
    if data.get("loaded"):
        lines.append("   Fit to Hubei data (RMSE on active cases):")
        for name in ("SI", "SIR", "SEIR"):
            est = estimates.get(name, {})
            if "rmse_I" in est:
                lines.append(f"     {name}: RMSE(I) = {est['rmse_I']:.2f}")
            elif "error" in est:
                lines.append(f"     {name}: fit failed ({est['error']})")
    else:
        lines.append("   Real-data validation skipped (data not loaded).")

    lines += ["", "2. Parameter estimation results"]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates.get(name, {})
        if "error" in est:
            lines.append(f"   {name}: failed ({est['error']})")
        elif est:
            values = ", ".join(
                f"{p} = {est[p]:.4g} +/- {est[p + '_se']:.3g}" for p in est["parameter_names"])
            lines.append(f"   {name}: {values}")
    if not estimates:
        lines.append("   not available")

    lines += ["", "3. Prediction accuracy analysis"]
    for model_name, series in comparison.items():
        for compartment, values in series.items():
            lines.append(f"   {model_name} {compartment}: MSE = {values['mse']:.4e}, "
                         f"MAE = {values['mae']:.4f}")
    if not comparison:
        lines.append("   not available")

    lines += ["", "4. Sensitivity analysis"]
    sensitivity = summary.get("sensitivity", {})
    if sensitivity:
        ranked = sorted(
            sensitivity.items(),
            key=lambda item: abs(item[1]["peak_infected"])
            if np.isfinite(item[1]["peak_infected"]) else -1.0,
            reverse=True)
        for name, entry in ranked:
            lines.append(f"   {name}: peak elasticity = {entry['peak_infected']:.3f}, "
                         f"final-size elasticity = {entry['final_recovered']:.3f}")
    else:
        lines.append("   not available")

    lines += ["", "5. Isolation measures (seven-state model)"]
    iso = summary.get("isolation")
    if iso:
        lines.append(f"   Peak infectious: {iso['peak_before']:.1f} without isolation, "
                     f"{iso['peak_after']:.1f} with isolation "
                     f"(reduction {iso['reduction_percent']:.2f}%)")
        lines.append(f"   Cumulative infections: {iso['infected_before']:.1f} without, "
                     f"{iso['infected_after']:.1f} with isolation")
    else:
        lines.append("   not available")

    lines += ["", "6. Spatial Brownian-motion model"]
    spatial = summary.get("spatial")
    if spatial:
        lines.append(f"   Peak infectious with isolation: {spatial['peak_I_isolation']:.0f} "
                     f"(day {spatial['peak_day_isolation']})")
        lines.append(f"   Peak infectious without isolation: "
                     f"{spatial['peak_I_no_isolation']:.0f} "
                     f"(day {spatial['peak_day_no_isolation']})")
        lines.append(f"   Final recovered: {spatial['final_R_isolation']:.0f} with, "
                     f"{spatial['final_R_no_isolation']:.0f} without isolation")
    else:
        lines.append("   not available")

    lines += ["", "7. Latent-period infectiousness"]
    latent = summary.get("latent")
    if latent:
        lines.append(f"   R0: {latent['baseline']['R0']:.3f} (baseline) vs "
                     f"{latent['with_latent']['R0']:.3f} (with latent transmission)")
        lines.append(f"   Total infections: {latent['baseline']['total_infected']:.0f} vs "
                     f"{latent['with_latent']['total_infected']:.0f}")
    else:
        lines.append("   not available")

    lines += ["", "8. Model comparison conclusions"]
    ranking = []
    for model_name, series in comparison.items():
        if "I" in series:
            ranking.append((series["I"]["mae"], model_name))
    if ranking:
        best = min(ranking)[1]
        lines.append(f"   Best fit to active cases (lowest MAE): {best}.")
    if iso:
        verdict = "effective" if iso["reduction_percent"] > 0 else "not effective"
        lines.append(f"   Isolation measures are {verdict} in the seven-state model.")
    if spatial:
        verdict = ("reduces" if spatial["peak_I_isolation"] < spatial["peak_I_no_isolation"]
                   else "does not reduce")
        lines.append(f"   Isolation in the spatial model {verdict} the peak infection count.")
    if latent:
        lines.append("   Infectiousness during the latent period increases transmission.")

    errors = summary.get("errors", {})
    lines += ["", "9. Warnings and errors"]
    if errors:
        for stage, message in errors.items():
            lines.append(f"   {stage}: {message}")
    else:
        lines.append("   none")
    write_text(path, "\n".join(lines) + "\n", backup_dir)
    return path


def run_stage(name, func, config, layout, summary):
    """Run one pipeline stage; failures are logged and recorded, not fatal."""
    logger.info("=== Stage: %s ===", name)
    try:
        func(config, layout, summary)
    except Exception as exc:  # keep later stages running
        logger.exception("Stage '%s' failed: %s", name, exc)
        summary.setdefault("errors", {})[name] = str(exc)


def main(argv=None):
    args = parse_args(argv)
    setup_logging(args.log_level)

    config_path = args.config or os.path.join(PROJECT_ROOT, "config", "model_params.json")
    config = load_config(config_path)
    if args.data_path:
        config["paths"]["raw_data"] = args.data_path
    if args.output_dir:
        config["paths"]["output_dir"] = args.output_dir
    for issue in validate_config(config):
        logger.warning("Configuration issue: %s", issue)

    layout = build_layout(resolve_path(config["paths"]["output_dir"]))
    ensure_dirs(list(layout.values()))
    try:
        save_config(config, os.path.join(layout["config"], "model_params.json"))
    except OSError as exc:
        logger.error("Could not save configuration copy: %s", exc)

    summary = {"errors": {}}
    stages = (
        ("si", run_si),
        ("sir", run_sir),
        ("seir", run_seir),
        ("data", run_data_pipeline),
        ("isolation", run_isolation),
        ("spatial", run_spatial),
        ("evaluation", run_evaluation),
    )
    for name, func in stages:
        run_stage(name, func, config, layout, summary)

    try:
        write_analysis_summary(summary, os.path.join(layout["reports"], "analysis_summary.txt"),
                               layout["backup"])
    except OSError as exc:
        logger.error("Could not write analysis summary: %s", exc)
        summary["errors"]["report"] = str(exc)

    logger.info("Finished. Outputs are in %s", layout["base"])
    return 0 if not summary["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
