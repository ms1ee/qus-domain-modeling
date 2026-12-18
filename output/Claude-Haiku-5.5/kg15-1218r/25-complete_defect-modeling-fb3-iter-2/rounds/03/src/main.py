"""Main entry point: runs every model, analysis and output stage.

Usage (from the project root):
    python src/main.py [--config config/model_config.json]

Outputs are written below ``output/`` following the structure in the PRD.
"""

import argparse
import logging
import os
import sys

import numpy as np

# Make sure the modules in src/ can be imported when run as a script.
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_isolation_strategies,
    compare_models,
    latent_period_comparison,
    run_isolation_comparison,
    run_sensitivity_analysis,
    summarize_sensitivity,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_csv,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402,F401
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_parameter_file  # noqa: E402
from report import build_analysis_summary, write_text  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

PROJECT_ROOT = os.path.dirname(SRC_DIR)
ISOLATION_STRATEGIES = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "both_isolations": (1.0 / 5.0, 1.0 / 3.0),
}


def build_paths(root):
    """Return the output directory layout."""
    out = os.path.join(root, "output")
    return {
        "output": out,
        "images": os.path.join(out, "images"),
        "frames": os.path.join(out, "images", "spatial_spread_frames"),
        "data": os.path.join(out, "data"),
        "results": os.path.join(out, "results"),
        "reports": os.path.join(out, "reports"),
        "config": os.path.join(root, "config"),
        "raw": os.path.join(root, "data"),
    }


def _guard(label, func, *args):
    """Run a stage; on failure log the error and return an explanatory text."""
    try:
        return func(*args)
    except Exception as exc:  # keep the pipeline running on stage failures
        logging.error("%s failed: %s", label, exc)
        return f"{label} failed: {exc}"


def run_classic_models(cfg, paths):
    """SI, SIR and SEIR simulations with plots."""
    lines = []
    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si_result(si_result, os.path.join(paths["images"], "SI_model_result.png"))
    lines.append(
        f"SI model: final S={si_result['S'][-1]:.1f}, final I={si_result['I'][-1]:.1f} "
        f"after {len(si_result['S']) - 1} days."
    )

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, os.path.join(paths["images"], "SIR_model_result.png"))
    lines.append(
        f"SIR model: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
        f"peak I={np.max(sir_result['I']):.2f}, final R={sir_result['R'][-1]:.1f}."
    )
    if sir_model.basic_reproduction_number < 1:
        lines.append("R0 < 1: the outbreak decays without a major epidemic.")

    seir_result = SEIRModel(cfg["seir"]).run_simulation()
    plot_seir_result(seir_result, os.path.join(paths["images"], "SEIR_model_result.png"))
    summary_lines = [
        "SEIR model summary",
        f"R0_basic (beta/gamma) = {seir_result['R0_basic']:.4f}",
        f"peak I = {np.max(seir_result['I']):.4f} at day {int(np.argmax(seir_result['I']))}",
        f"final S = {seir_result['S'][-1]:.4f}",
        f"final R = {seir_result['R'][-1]:.4f}",
    ]
    write_text(os.path.join(paths["data"], "seir_summary.txt"), summary_lines)
    lines.extend(summary_lines)
    return "\n".join(lines)


def run_real_data(cfg, paths):
    """Load the Hubei data, write processed files, estimate parameters and compare models."""
    data_cfg = cfg["data"]
    raw_path = os.path.join(PROJECT_ROOT, data_cfg["raw_path"])
    processor = DataProcessor()
    if not processor.load_raw_data(raw_path):
        return "Real data unavailable: " + "; ".join(processor.warnings or ["unknown error"])

    daily = processor.compute_daily_compartments(data_cfg["population"], data_cfg["latent_days"])
    processor.save_daily_files(paths["data"])
    lines = [f"Loaded {len(processor.raw_data)} daily records from {raw_path}."]
    if processor.warnings:
        lines.append("Data warnings: " + "; ".join(processor.warnings))

    e_obs = daily["E"].to_numpy(dtype=float)
    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    population = float(data_cfg["population"])

    sir_estimator = ParameterEstimator(population)
    sir_estimates = sir_estimator.fit_sir(i_obs, r_obs)
    seir_estimator = ParameterEstimator(population)
    seir_estimates = seir_estimator.fit_seir(e_obs, i_obs, r_obs)
    write_parameter_file(
        os.path.join(paths["results"], "parameter_estimation.txt"),
        {
            "SIR": (sir_estimates, sir_estimator.convergenceStatus),
            "SEIR": (seir_estimates, seir_estimator.convergenceStatus),
        },
    )
    for est in sir_estimates + seir_estimates:
        lines.append(f"Estimate {est.parameterName}: {est.fittedValue:.6g} (se {est.error:.3g})")

    days = len(i_obs) - 1
    sir_fit = SIRModel({
        "N": population,
        "beta": sir_estimates[0].fittedValue,
        "gamma": sir_estimates[1].fittedValue,
        "I0": i_obs[0],
        "R0": r_obs[0],
        "days": days,
        "dt": 0.1,
    }).run_simulation()
    seir_fit = SEIRModel({
        "N": population,
        "beta": seir_estimates[0].fittedValue,
        "sigma": seir_estimates[1].fittedValue,
        "gamma": seir_estimates[2].fittedValue,
        "E0": e_obs[0],
        "I0": i_obs[0],
        "R0": r_obs[0],
        "days": days,
        "dt": 0.1,
    }).run_simulation()
    persistence = np.concatenate([[i_obs[0]], i_obs[:-1]])
    comparisons = compare_models(
        i_obs,
        {"SIR (fitted)": sir_fit["I"], "SEIR (fitted)": seir_fit["I"], "persistence": persistence},
    )
    write_model_comparison(
        os.path.join(paths["results"], "model_comparison.txt"),
        comparisons,
        notes=["Errors are computed for the active infectious series I(t)."],
    )
    best = min(comparisons, key=lambda c: c.mse)
    lines.append(f"Best model by MSE: {best.name} (MSE={best.mse:.4g}, MAE={best.mae:.4g}).")
    return "\n".join(lines)


def run_isolation(cfg, paths):
    """Isolation SEIR model with and without isolation measures."""
    with_model, without_model = run_isolation_comparison(cfg["isolation"])
    plot_isolation_comparison(
        with_model, without_model, os.path.join(paths["images"], "isolation_comparison.png")
    )
    peak_with = float(np.max(with_model.I))
    peak_without = float(np.max(without_model.I))
    reduction = 0.0 if peak_without == 0 else 100.0 * (1.0 - peak_with / peak_without)
    return (
        f"Isolation model: peak I without isolation={peak_without:.2f}, "
        f"with isolation={peak_with:.2f} (reduction {reduction:.2f}%). "
        f"Final R without={without_model.R[-1]:.1f}, with={with_model.R[-1]:.1f}."
    )


def run_spatial(cfg, paths):
    """Spatial Brownian model: frames, time series and isolation strategies."""
    spatial_cfg = cfg["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation()
    plot_spatial_timeseries(result, os.path.join(paths["images"], "spatial_brownian_timeseries.png"))
    frames = save_spatial_frames(
        model.snapshots,
        paths["frames"],
        spatial_cfg.get("frame_interval", 5),
        spatial_cfg["grid_size"],
    )
    lines = [
        f"Spatial model: {len(frames)} frame(s) written to {paths['frames']}.",
        f"Peak infectious={np.max(result['I']):.1f}, final R={result['R'][-1]:.1f}.",
        "Isolation strategy comparison:",
    ]
    rows = compare_isolation_strategies(spatial_cfg, ISOLATION_STRATEGIES)
    for row in rows:
        lines.append(
            f"  {row['strategy']}: peak I={row['peak_I']:.1f}, "
            f"total infected={row['total_infected']:.1f}"
        )
    base_total = next((r["total_infected"] for r in rows if r["strategy"] == "no_isolation"), None)
    if base_total:
        best = min(rows, key=lambda r: r["total_infected"])
        lines.append(
            f"Most effective strategy: {best['strategy']} "
            f"(total infected reduced by "
            f"{100.0 * (1.0 - best['total_infected'] / base_total):.1f}%)."
        )
    return "\n".join(lines)


def run_sensitivity(cfg, paths):
    """Sensitivity analysis of SI and SEIR outputs."""
    df = run_sensitivity_analysis(cfg["si"], cfg["seir"], cfg["sensitivity"]["factors"])
    write_sensitivity_csv(df, os.path.join(paths["results"], "sensitivity_analysis.csv"))
    summary = summarize_sensitivity(df)
    write_text(os.path.join(paths["results"], "sensitivity_analysis_summary.txt"), summary)
    return summary


def run_latent(cfg, paths):
    """Latent-period infectiousness comparison."""
    rows = latent_period_comparison(cfg["seir"], cfg["latent"]["beta_values"])
    write_latent_comparison(os.path.join(paths["results"], "latent_period_comparison.txt"), rows)
    return "\n".join(
        f"beta={r.beta}: peak I with={r.withInfectiousnessPeak:.3f}, "
        f"without={r.withoutInfectiousnessPeak:.3f}"
        for r in rows
    )


def parse_args(argv=None):
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic model study pipeline")
    parser.add_argument(
        "--config",
        default=os.path.join(PROJECT_ROOT, "config", "model_config.json"),
        help="path to a JSON configuration file (defaults are used when missing)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Run the complete pipeline and return the process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_args(argv)
    try:
        cfg = load_config(args.config)
    except ValueError as exc:
        logging.error("configuration error: %s", exc)
        return 1

    paths = build_paths(PROJECT_ROOT)
    for key in ("images", "frames", "data", "results", "reports", "config"):
        os.makedirs(paths[key], exist_ok=True)
    save_config(cfg, os.path.join(paths["config"], "model_config.json"))

    sections = [
        ("1. Classic model fit (SI, SIR, SEIR)", _guard("Classic models", run_classic_models, cfg, paths)),
        ("2. Real data modelling and parameter estimation",
         _guard("Real data analysis", run_real_data, cfg, paths)),
        ("3. Isolation SEIR model", _guard("Isolation model", run_isolation, cfg, paths)),
        ("4. Spatial Brownian transmission", _guard("Spatial model", run_spatial, cfg, paths)),
        ("5. Sensitivity analysis", _guard("Sensitivity analysis", run_sensitivity, cfg, paths)),
        ("6. Latent period infectiousness", _guard("Latent comparison", run_latent, cfg, paths)),
    ]
    summary = build_analysis_summary(sections)
    summary += (
        "\n7. Conclusions\n-------------\n"
        "Parameter estimates, prediction errors and isolation effects are reported above. "
        "Under the PRD's frequency-based transmission form, R0 = beta/gamma; values below 1 "
        "imply that the modelled outbreak decays without a major epidemic.\n"
    )
    write_text(os.path.join(paths["reports"], "analysis_summary.txt"), summary)
    logging.info("Analysis complete. Outputs written to %s", paths["output"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
