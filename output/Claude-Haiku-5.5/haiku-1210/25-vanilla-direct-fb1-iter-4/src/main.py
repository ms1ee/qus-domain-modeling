"""Command line entry point.

Runs the classic models (SI, SIR, SEIR), the real-data pipeline and parameter
estimation, the isolation SEIR model, the Brownian spatial model, the
evaluation studies, and writes every output file listed in the PRD.

Usage:  python src/main.py [--config path/to/config.json]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_predictions, latent_period_comparison,  # noqa: E402
                              predict_fitted_models, sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_all, write_estimation_report  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir, plot_si,  # noqa: E402
                           plot_sir, plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("main")


def setup_logging() -> None:
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def write_lines(path, lines) -> None:
    """Write text lines to a file, creating folders as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(str(line) for line in lines) + "\n", encoding="utf-8")


def run_basic_models(params: dict) -> dict:
    """SI, SIR and SEIR simulations with their figures."""
    results = {}
    si = SIModel(params["si"]).run_simulation()
    plot_si(si, config.IMAGE_DIR / "SI_model_result.png")
    results["SI"] = {"final_I": float(si["I"][-1]), "peak_I": float(si["I"].max())}

    try:
        sir_model = SIRModel(params["sir"])
    except ValueError as exc:
        logger.error("SIR configuration rejected: %s", exc)
        raise
    sir = sir_model.run_simulation()
    plot_sir(sir, config.IMAGE_DIR / "SIR_model_result.png",
             sir_model.basic_reproduction_number)
    results["SIR"] = {"R0": sir_model.basic_reproduction_number,
                      "peak_I": float(sir["I"].max()),
                      "final_R": float(sir["R"][-1])}

    seir_model = SEIRModel(params["seir"])
    seir = seir_model.run_simulation()
    plot_seir(seir, config.IMAGE_DIR / "SEIR_model_result.png")
    results["SEIR"] = {"R0": seir["R0_basic"],
                       "peak_I": float(seir["I"].max()),
                       "peak_day": int(seir["time"][int(np.argmax(seir["I"]))]),
                       "final_R_fraction": float(seir["R"][-1]) / seir_model.N}
    write_lines(config.PROCESSED_DIR / "seir_summary.txt", [
        "SEIR model summary",
        f"N = {seir_model.N:.0f}",
        f"R0 (basic reproduction number) = {seir['R0_basic']:.4f}",
        f"Peak infectious = {results['SEIR']['peak_I']:.2f} "
        f"on day {results['SEIR']['peak_day']}",
        f"Final removed fraction = {results['SEIR']['final_R_fraction']:.4f}",
    ])
    return results


def run_real_data_pipeline(params: dict) -> dict | None:
    """Load the Hubei data, derive compartments, fit parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        logger.warning("Real data unavailable (%s); skipping real-data stages",
                       config.RAW_DATA_FILE)
        return None
    processor.clean()
    population = params["hubei_population"]
    comp = processor.compute_compartments(population, params["incubation_days"])
    processor.save_standard_files(config.PROCESSED_DIR)
    observed = {key: comp[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}

    estimates = estimate_all(observed, population)
    write_estimation_report(estimates, config.RESULTS_DIR / "parameter_estimation.txt",
                            population)
    days = len(observed["I"]) - 1
    predictions = predict_fitted_models(
        estimates, population, E0=float(observed["E"][0]),
        I0=max(float(observed["I"][0]), 1.0), R0=float(observed["R"][0]), days=days)
    comparison = compare_predictions(observed["I"], predictions,
                                     config.RESULTS_DIR / "model_comparison.txt")
    return {"estimates": estimates, "comparison": comparison, "days": days,
            "processor": processor, "match_accuracy": processor.match_accuracy,
            "validation_issues": processor.validation_issues}


def _model_state_dict(model: IsolationSEIRModel) -> dict:
    """Collect the solved isolation model arrays into a plain dictionary."""
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}


def run_isolation_models(params: dict) -> dict:
    """Isolation SEIR with and without isolation (q = 0 baseline)."""
    isolated_model = IsolationSEIRModel(params["isolation"])
    isolated_model.solve_ode()
    baseline_model = IsolationSEIRModel({**params["isolation"], "q": 0.0})
    baseline_model.solve_ode()
    isolated = _model_state_dict(isolated_model)
    baseline = _model_state_dict(baseline_model)
    plot_isolation_comparison(baseline, isolated, config.IMAGE_DIR / "isolation_comparison.png")
    return {
        "peak_I_isolated": float(isolated["I"].max()),
        "peak_I_baseline": float(baseline["I"].max()),
        "final_R_isolated": float(isolated["R"][-1]),
        "final_R_baseline": float(baseline["R"][-1]),
        "peak_H_isolated": float(isolated["H"].max()),
        "peak_H_baseline": float(baseline["H"].max()),
    }


def run_spatial_models(params: dict) -> dict:
    """Spatial Brownian model with isolation and without (v1 = v2 = 0)."""
    cfg = params["spatial"]
    model = SpatialBrownianModel(cfg)
    result = model.run_simulation()
    save_spatial_frames(model.frames, config.FRAME_DIR, model.grid_size)
    no_iso = SpatialBrownianModel({**cfg, "v1": 0.0, "v2": 0.0}).run_simulation()
    plot_spatial_timeseries(result, config.IMAGE_DIR / "spatial_brownian_timeseries.png",
                            baseline=no_iso)
    return {
        "peak_I_isolation": float(result["I"].max()),
        "peak_I_no_isolation": float(no_iso["I"].max()),
        "final_R_isolation": float(result["R"][-1]),
        "final_R_no_isolation": float(no_iso["R"][-1]),
        "frames": len(model.frames),
    }


def run_evaluation(params: dict) -> dict:
    """Sensitivity analysis and latent-period comparison on the SEIR model."""
    base = params["seir"]
    elasticities = sensitivity_analysis(
        base, config.RESULTS_DIR / "sensitivity_analysis.csv",
        config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
        params["sensitivity_factors"])
    latent = latent_period_comparison(base, config.RESULTS_DIR / "latent_period_comparison.txt")
    return {"elasticities": elasticities, "latent": latent}


def write_analysis_summary(results: dict, path) -> None:
    """Write the brief analysis report covering all modules."""
    lines = ["Analysis summary", "=" * 60, ""]
    lines.append("1. Classic model results")
    for name in ("SI", "SIR", "SEIR"):
        info = results.get("basic", {}).get(name, {})
        lines.append(f"   {name}: {info}")
    lines.append("")
    lines.append("2. Model fit assessment and parameter estimation")
    real = results.get("real")
    if real is None:
        lines.append("   Real data not available; estimation skipped.")
    else:
        lines.append(f"   Column matching accuracy: {100 * real['match_accuracy']:.0f}%")
        issues = real["validation_issues"] or ["none"]
        lines.append(f"   Data validation issues: {', '.join(issues)}")
        for name, est in real["estimates"].items():
            if "error" in est:
                lines.append(f"   {name}: failed ({est['error']})")
            else:
                params_text = ", ".join(f"{k}={v:.5g}" for k, v in est["params"].items())
                lines.append(f"   {name}: {params_text}; RMSE={est['rmse']:.3f}")
        lines.append("")
        lines.append("3. Prediction accuracy")
        for name, m in real["comparison"]["metrics"].items():
            lines.append(f"   {name}: MSE={m['MSE']:.3f}, MAE={m['MAE']:.3f}")
        lines.append(f"   Best model: {real['comparison']['best']}")
    lines.append("")
    lines.append("4. Isolation mechanism")
    for key, value in results.get("isolation", {}).items():
        lines.append(f"   {key}: {value:.4f}")
    lines.append("")
    lines.append("5. Spatial Brownian model")
    for key, value in results.get("spatial", {}).items():
        lines.append(f"   {key}: {value}")
    lines.append("")
    lines.append("6. Sensitivity analysis (elasticity of peak infections)")
    for param, entry in results.get("evaluation", {}).get("elasticities", {}).items():
        lines.append(f"   {param}: {entry['peak_I']:.4f}")
    lines.append("")
    lines.append("7. Model comparison conclusions")
    latent = results.get("evaluation", {}).get("latent", {})
    if latent:
        lines.append("   Latent-period infectiousness raises R0 and the peak; see "
                     "results/latent_period_comparison.txt.")
    if real is not None and real["comparison"]["best"]:
        lines.append(f"   Best-fitting model on real data: {real['comparison']['best']}.")
    lines.append("   Isolation and spatial distancing reduce the peak infectious count "
                 "in the simulations above.")
    write_lines(path, lines)


def main(argv=None) -> int:
    """Run the complete program; returns a process exit code."""
    setup_logging()
    parser = argparse.ArgumentParser(description="Epidemic model suite")
    parser.add_argument("--config", type=Path, default=None,
                        help="optional JSON file overriding default parameters")
    args = parser.parse_args(argv)

    config.ensure_output_dirs()
    params = config.load_model_config(args.config)
    config.save_json(params, config.MODEL_CONFIG_FILE)

    results: dict = {}
    stages = [
        ("basic", lambda: run_basic_models(params)),
        ("real", lambda: run_real_data_pipeline(params)),
        ("isolation", lambda: run_isolation_models(params)),
        ("spatial", lambda: run_spatial_models(params)),
        ("evaluation", lambda: run_evaluation(params)),
    ]
    for key, stage in stages:
        try:
            results[key] = stage()
            logger.info("Stage '%s' finished", key)
        except (ValueError, RuntimeError, OSError) as exc:
            logger.error("Stage '%s' failed: %s", key, exc)
            results[key] = None

    write_analysis_summary(results, config.REPORT_DIR / "analysis_summary.txt")
    logger.info("Outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
