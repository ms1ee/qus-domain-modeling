"""Main entry point: runs all models, data analyses and writes the outputs.

Usage:
    python src/main.py [--config path/to/config.json]
"""

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import load_config, save_config  # noqa: E402
from data_processing import DataProcessor, write_text_file  # noqa: E402
from model_evaluation import (evaluate_model_predictions,  # noqa: E402
                              run_latent_period_comparison,
                              run_sensitivity_analysis,
                              write_model_comparison)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (ParameterEstimator,  # noqa: E402
                                  simulate_fitted, write_estimation_report)
from visualization import (plot_isolation_comparison, plot_real_fit,  # noqa: E402
                           plot_seir_result, plot_si_result, plot_sir_result,
                           plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("epidemic")


def build_paths(root, cfg):
    """Return the directory layout used by the program."""
    output = root / "output"
    images = output / "images"
    return {
        "raw": root / cfg["data"]["raw_path"],
        "config": root / "config",
        "images": images,
        "frames": images / "spatial_spread_frames",
        "data": output / "data",
        "results": output / "results",
        "reports": output / "reports",
    }


def ensure_directories(paths):
    """Create every output directory."""
    for key, directory in paths.items():
        if key != "raw":
            directory.mkdir(parents=True, exist_ok=True)


def _iso_dict(model):
    """Collect the solution arrays of an IsolationSEIRModel."""
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}


def format_seir_summary(result):
    """Text summary of an SEIR simulation."""
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious = {result['I'].max():.2f} on day {int(np.argmax(result['I']))}",
        f"Final susceptible = {result['S'][-1]:.2f}",
        f"Final recovered = {result['R'][-1]:.2f}",
        f"Days simulated = {len(result['time']) - 1}",
    ]
    return "\n".join(lines) + "\n"


def run_basic_models(cfg, paths, results):
    """SI, SIR and SEIR simulations with their figures."""
    images = paths["images"]
    si = SIModel(cfg["si"]).run_simulation()
    plot_si_result(si, images / "SI_model_result.png")

    sir_model = SIRModel(cfg["sir"])
    sir = sir_model.run_simulation()
    plot_sir_result(sir, images / "SIR_model_result.png")
    results["sir_R0"] = sir_model.basic_reproduction_number()

    seir = SEIRModel(cfg["seir"]).run_simulation()
    plot_seir_result(seir, images / "SEIR_model_result.png")
    write_text_file(paths["data"] / "seir_summary.txt", format_seir_summary(seir))
    results["seir"] = {
        "R0_basic": seir["R0_basic"],
        "peak_I": float(seir["I"].max()),
        "peak_day": int(np.argmax(seir["I"])),
        "final_R": float(seir["R"][-1]),
    }


def run_real_data(cfg, paths, results):
    """Load real data, write processed files, estimate parameters and compare models."""
    data_cfg = cfg["data"]
    population = data_cfg["population"]
    processor = DataProcessor()
    if not processor.load_raw_data(paths["raw"]):
        logger.warning("Real data could not be loaded; skipping data-driven analysis")
        results["real_data"] = None
        return

    daily = processor.compute_daily_values(population)
    processor.save_processed(daily, paths["data"])
    s_obs = daily["S"].to_numpy(dtype=float)
    e_obs = daily["E"].to_numpy(dtype=float)
    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    _ = s_obs  # S is derived from N and cumulative cases; kept for the processed files

    estimator = ParameterEstimator(population)
    fits = {
        "SI": estimator.fit_si(i_obs),
        "SIR": estimator.fit_sir(i_obs, r_obs),
        "SEIR": estimator.fit_seir(e_obs, i_obs, r_obs),
    }
    write_estimation_report(paths["results"] / "parameter_estimation.txt",
                            fits, population, len(i_obs))

    evaluation = evaluate_model_predictions(
        estimator, {"E": e_obs, "I": i_obs, "R": r_obs}, data_cfg["split_ratio"])
    write_model_comparison(paths["results"] / "model_comparison.txt", evaluation)

    predictions = {}
    for name in ("SI", "SIR", "SEIR"):
        sim = simulate_fitted(name, fits[name]["params"], population,
                              fits[name]["initial"], len(i_obs) - 1, estimator.dt)
        predictions[name] = sim["I"]
    plot_real_fit(i_obs, predictions, paths["images"] / "real_data_fit.png")

    results["real_data"] = {
        "n_days": len(i_obs),
        "fits": fits,
        "evaluation": evaluation,
        "issues": list(processor.validation_issues),
    }


def run_isolation_model(cfg, paths, results):
    """Isolation SEIR model with and without isolation measures."""
    after = IsolationSEIRModel(cfg["isolation"])
    after.solve_ode()
    before_cfg = dict(cfg["isolation"])
    before_cfg["q"] = 0.0
    before_cfg["lambda_val"] = 0.0
    before = IsolationSEIRModel(before_cfg)
    before.solve_ode()
    plot_isolation_comparison(_iso_dict(before), _iso_dict(after),
                              paths["images"] / "isolation_comparison.png")
    results["isolation"] = {
        "peak_I_before": float(before.I.max()),
        "peak_I_after": float(after.I.max()),
        "final_R_before": float(before.R[-1]),
        "final_R_after": float(after.R[-1]),
    }


def run_spatial_model(cfg, paths, results):
    """Spatial Brownian simulation with frames, time series and isolation analysis."""
    spatial_cfg = dict(cfg["spatial"])
    frame_interval = max(int(spatial_cfg.pop("frame_interval", 5)), 1)

    model = SpatialBrownianModel(spatial_cfg)
    history = model.run_simulation(record_frames=True)
    plot_spatial_timeseries(history, paths["images"] / "spatial_brownian_timeseries.png")
    frames = [snap for idx, snap in enumerate(model.snapshots) if idx % frame_interval == 0]
    save_spatial_frames(frames, model.grid_size, paths["frames"])

    no_iso = SpatialBrownianModel(dict(spatial_cfg, isolation_enabled=False))
    history_no_iso = no_iso.run_simulation()
    results["spatial"] = {
        "peak_I_isolation": float(history["I"].max()),
        "peak_I_no_isolation": float(history_no_iso["I"].max()),
        "final_R_isolation": float(history["R"][-1]),
        "final_R_no_isolation": float(history_no_iso["R"][-1]),
        "frames": len(frames),
    }


def run_sensitivity(cfg, paths, results):
    """SEIR parameter sensitivity analysis."""
    _, elasticities = run_sensitivity_analysis(
        cfg["seir"], cfg["sensitivity"]["multipliers"],
        paths["results"] / "sensitivity_analysis.csv",
        paths["results"] / "sensitivity_analysis_summary.txt")
    results["sensitivity"] = elasticities


def run_latent_comparison(cfg, paths, results):
    """Comparison of models with and without incubation-period infectiousness."""
    rows = run_latent_period_comparison(
        cfg["seir"], cfg["latent_period"]["epsilon_values"],
        paths["results"] / "latent_period_comparison.txt")
    results["latent"] = rows


def _fmt(value, spec=".2f"):
    """Format a number safely, returning 'n/a' for missing values."""
    if value is None:
        return "n/a"
    try:
        return format(float(value), spec)
    except (TypeError, ValueError):
        return str(value)


def write_analysis_summary(path, results):
    """Write the brief analysis report."""
    lines = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Classic models")
    lines.append(f"   SIR basic reproduction number R0 = {_fmt(results.get('sir_R0'), '.4f')}")
    seir = results.get("seir")
    if seir:
        lines.append(f"   SEIR R0 = {_fmt(seir['R0_basic'], '.4f')}, peak infectious = "
                     f"{_fmt(seir['peak_I'])} on day {seir['peak_day']}, "
                     f"final recovered = {_fmt(seir['final_R'])}")
    lines.append("")

    lines.append("2. Real data: model fit and parameter estimation")
    real = results.get("real_data")
    if not real:
        lines.append("   Not available (raw data could not be loaded or processed).")
    else:
        lines.append(f"   Observation days = {real['n_days']}")
        for name, fit in real["fits"].items():
            params = ", ".join(f"{p}={v:.5g}" for p, v in fit["params"].items())
            lines.append(f"   {name}: {params}; in-sample MSE={fit['mse']:.2f}, "
                         f"MAE={fit['mae']:.2f}")
        lines.append("")
        lines.append("3. Prediction accuracy")
        for row in real["evaluation"]["rows"]:
            lines.append(f"   {row['model']}: out-of-sample MSE={row['out_sample_mse']:.2f}, "
                         f"MAE={row['out_sample_mae']:.2f}")
        finite = [r for r in real["evaluation"]["rows"] if np.isfinite(r["out_sample_mse"])]
        if finite:
            best = min(finite, key=lambda r: r["out_sample_mse"])
            lines.append(f"   Best predictive model: {best['model']}")
        for issue in real.get("issues", []):
            lines.append(f"   Data note: {issue}")
    lines.append("")

    lines.append("4. Sensitivity analysis (elasticities of SEIR outputs)")
    sens = results.get("sensitivity")
    if sens:
        for param, values in sens.items():
            lines.append(f"   {param}: peak_infected={_fmt(values['peak_infected'], '.3f')}, "
                         f"final_recovered={_fmt(values['final_recovered'], '.3f')}")
    else:
        lines.append("   Not available.")
    lines.append("")

    lines.append("5. Isolation effects")
    iso = results.get("isolation")
    if iso:
        lines.append(f"   Isolation SEIR peak infectious: {_fmt(iso['peak_I_before'])} "
                     f"(no isolation) vs {_fmt(iso['peak_I_after'])} (with isolation)")
    sp = results.get("spatial")
    if sp:
        lines.append(f"   Spatial model peak infectious: {_fmt(sp['peak_I_no_isolation'], '.1f')} "
                     f"(no isolation) vs {_fmt(sp['peak_I_isolation'], '.1f')} (with isolation)")
    lines.append("")

    lines.append("6. Model comparison conclusions")
    latent = results.get("latent")
    if latent:
        ref, last = latent[0], latent[-1]
        lines.append(f"   Latent infectiousness epsilon={last['epsilon']:g} changes peak infectious "
                     f"from {_fmt(ref['peak_infected'])} to {_fmt(last['peak_infected'])} "
                     f"and final recovered from {_fmt(ref['final_recovered'])} to "
                     f"{_fmt(last['final_recovered'])}.")
    errors = results.get("errors", [])
    if errors:
        lines.append("")
        lines.append("Stages with errors:")
        lines.extend(f"   - {message}" for message in errors)
    return write_text_file(path, "\n".join(lines) + "\n")


def run_stage(name, func, args, results):
    """Run one analysis stage, recording failures without stopping the program."""
    try:
        func(*args)
        return True
    except Exception as exc:  # keep going so that other outputs are still produced
        logger.exception("Stage '%s' failed", name)
        results.setdefault("errors", []).append(f"{name}: {exc}")
        return False


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Infectious disease model suite")
    parser.add_argument("--config", default=None,
                        help="optional JSON configuration file overriding the defaults")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point. Returns 0 on completion."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_args(argv)
    cfg = load_config(args.config)

    paths = build_paths(PROJECT_ROOT, cfg)
    ensure_directories(paths)
    save_config(cfg, paths["config"] / "model_config.json")

    results = {}
    stages = [
        ("basic models", run_basic_models, (cfg, paths, results)),
        ("real data", run_real_data, (cfg, paths, results)),
        ("isolation model", run_isolation_model, (cfg, paths, results)),
        ("spatial model", run_spatial_model, (cfg, paths, results)),
        ("sensitivity analysis", run_sensitivity, (cfg, paths, results)),
        ("latent period comparison", run_latent_comparison, (cfg, paths, results)),
    ]
    for name, func, stage_args in stages:
        run_stage(name, func, stage_args, results)

    try:
        write_analysis_summary(paths["reports"] / "analysis_summary.txt", results)
    except OSError as exc:
        logger.error("Cannot write analysis summary: %s", exc)
    logger.info("Run finished; outputs written to %s", PROJECT_ROOT / "output")
    return 0


if __name__ == "__main__":
    sys.exit(main())
