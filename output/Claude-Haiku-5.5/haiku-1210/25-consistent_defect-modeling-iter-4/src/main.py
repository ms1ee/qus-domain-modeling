"""Main entry point: runs all models, the data pipeline, evaluation and reporting.

Usage (from the project root)::

    python src/main.py [--config config.json] [--data data/epidemic_data.xlsx]
                       [--output-dir output] [--skip-spatial] [--skip-data]
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

from config import get_default_config, load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_period,
    evaluate_models,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from models.validation import ParameterValidator  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_results  # noqa: E402
from report import write_analysis_summary  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic")


class OutputDirs:
    """Container of the output sub-directories (see PRD section 5.5)."""

    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.images = os.path.join(self.root, "images")
        self.frames = os.path.join(self.images, "spatial_spread_frames")
        self.data = os.path.join(self.root, "data")
        self.results = os.path.join(self.root, "results")
        self.reports = os.path.join(self.root, "reports")
        self.config = os.path.join(self.root, "config")
        for path in (self.images, self.frames, self.data, self.results,
                     self.reports, self.config):
            os.makedirs(path, exist_ok=True)


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Epidemic model suite")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--data", default=os.path.join(PROJECT_ROOT, "data", "epidemic_data.xlsx"))
    parser.add_argument("--output-dir", default=os.path.join(PROJECT_ROOT, "output"))
    parser.add_argument("--skip-spatial", action="store_true")
    parser.add_argument("--skip-data", action="store_true")
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args(argv)


def demonstrate_validation() -> list:
    """Feed known-bad SIR configurations to the validator and log the messages."""
    base = get_default_config()["sir"]
    bad_cases = [
        ("negative beta", {"beta": -0.05}),
        ("zero days", {"days": 0}),
        ("inconsistent initial conditions", {"S0": 5000}),
        ("negative population", {"N": -10, "S0": 9, "I0": 1}),
        ("invalid time step", {"dt": 0.3}),
    ]
    messages = []
    for label, change in bad_cases:
        cfg = dict(base)
        cfg.update(change)
        try:
            SIRModel(cfg)
            logger.warning("Anomaly '%s' was not detected", label)
        except ValueError as exc:
            messages.append(f"{label}: {exc}")
            logger.info("Detected anomaly (%s): %s", label, exc)
    gamma_zero = SIRModel(dict(base, gamma=0.0))
    logger.info("gamma=0 accepted; R0 = %s (model reduces to SI)",
                gamma_zero.basic_reproduction_number)
    return messages


def run_classic_models(cfg: dict, dirs: OutputDirs) -> dict:
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si(si_result, os.path.join(dirs.images, "SI_model_result.png"))

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, os.path.join(dirs.images, "SIR_model_result.png"))

    seir_result = SEIRModel(cfg["seir"]).run_simulation()
    plot_seir(seir_result, os.path.join(dirs.images, "SEIR_model_result.png"))
    summary = [
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Peak infectious (SEIR): {seir_result['I'].max():.2f} on day {int(np.argmax(seir_result['I']))}",
        f"Final size (SEIR): {cfg['seir']['N'] - seir_result['S'][-1]:.2f}",
        f"SIR basic reproduction number R0 = {sir_model.basic_reproduction_number:.4f}",
    ]
    with open(os.path.join(dirs.data, "seir_summary.txt"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(summary) + "\n")
    messages = demonstrate_validation()
    return {"sir_R0": sir_model.basic_reproduction_number,
            "seir_R0": seir_result["R0_basic"],
            "seir_peak": float(seir_result["I"].max()),
            "seir_final": float(cfg["seir"]["N"] - seir_result["S"][-1]),
            "validation_messages": messages}


def run_isolation(cfg: dict, dirs: OutputDirs) -> dict:
    """Seven-state isolation model with and without isolation measures."""
    iso_cfg = cfg["isolation_seir"]
    baseline = IsolationSEIRModel(dict(iso_cfg, q=0.0))
    baseline.solve_ode()
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()
    plot_isolation_comparison(baseline.solution(), isolated.solution(),
                              os.path.join(dirs.images, "isolation_comparison.png"))
    return {
        "peak_I_baseline": float(baseline.I.max()),
        "peak_I_isolated": float(isolated.I.max()),
        "final_size_baseline": float(baseline.N - baseline.S[-1]),
        "final_size_isolated": float(isolated.N - isolated.S[-1]),
        "transition_count": IsolationSEIRModel.transition_count,
    }


def run_spatial(cfg: dict, dirs: OutputDirs) -> dict:
    """Agent-based spatial model with and without isolation strategies."""
    base = cfg["spatial"]
    no_iso = SpatialBrownianModel(dict(base, v1=0.0, v2=0.0))
    baseline = no_iso.run_simulation()
    model = SpatialBrownianModel(base)
    result = model.run_simulation()
    plot_spatial_timeseries(result, os.path.join(dirs.images, "spatial_brownian_timeseries.png"),
                            baseline=baseline)
    frames = save_spatial_frames(model.snapshots, model.grid_size, dirs.frames)
    return {
        "peak_I_isolation": float(result["I"].max()),
        "peak_I_no_isolation": float(baseline["I"].max()),
        "final_R_isolation": float(result["R"][-1]),
        "final_R_no_isolation": float(baseline["R"][-1]),
        "frames": len(frames),
    }


def run_real_data(cfg: dict, dirs: OutputDirs, data_path: str) -> dict | None:
    """Load, preprocess, estimate parameters and evaluate models on real data."""
    data_cfg = cfg["data"]
    processor = DataProcessor(population=data_cfg["population"],
                              incubation_days=data_cfg["incubation_days"])
    if not processor.load_raw_data(data_path):
        logger.error("Real-data stage skipped: %s could not be loaded", data_path)
        return None
    processed = processor.preprocess()
    processor.save_outputs(dirs.data, raw_csv_path=os.path.join(dirs.data, "raw_data.csv"))
    processor.write_matching_log(os.path.join(dirs.results, "column_matching_log.txt"))
    consistency = processor.check_consistency()

    est_cfg = cfg["estimation"]
    estimator = ParameterEstimator(algorithm=est_cfg["algorithm"],
                                   max_iterations=est_cfg["max_iterations"],
                                   tolerance=est_cfg["tolerance"])
    population = int(data_cfg["population"])
    estimates = estimator.estimate_all(processed, population)
    write_estimation_results(estimates, os.path.join(dirs.results, "parameter_estimation.txt"))

    metrics = evaluate_models(processed, population, estimates,
                              os.path.join(dirs.results, "model_comparison.txt"))
    from model_evaluation import simulate_predictions  # local import keeps namespace tidy
    predictions = simulate_predictions(processed, population, estimates)
    plot_real_data_fit(np.arange(len(processed)),
                       processed["cumulative_confirmed"].to_numpy(float), predictions,
                       os.path.join(dirs.images, "real_data_fit.png"))
    return {
        "processor": processor,
        "estimates": estimates,
        "metrics": metrics,
        "mapping_accuracy": processor.mapping_accuracy,
        "integrity_issues": processor.integrity_issues,
        "consistency": consistency,
    }


def run_all(args: argparse.Namespace) -> int:
    """Run the complete pipeline and return a process exit code."""
    dirs = OutputDirs(args.output_dir)
    cfg = load_config(args.config)
    save_config(cfg, os.path.join(dirs.config, "run_config.json"))
    sections = {}

    classic = run_classic_models(cfg, dirs)
    sections["Model fit assessment"] = [
        f"SIR basic reproduction number R0 = {classic['sir_R0']:.4f}",
        f"SEIR basic reproduction number R0 = {classic['seir_R0']:.4f}",
        f"SEIR peak infectious = {classic['seir_peak']:.2f}, final size = {classic['seir_final']:.2f}",
        "Parameter validation detected: " + ("; ".join(classic["validation_messages"])
                                             or "no anomalies"),
    ]

    isolation = run_isolation(cfg, dirs)
    sections["Isolation measures"] = [
        f"Peak infectious without isolation: {isolation['peak_I_baseline']:.2f}",
        f"Peak infectious with isolation   : {isolation['peak_I_isolated']:.2f}",
        f"Final size without isolation     : {isolation['final_size_baseline']:.2f}",
        f"Final size with isolation        : {isolation['final_size_isolated']:.2f}",
        f"Number of transition types       : {isolation['transition_count']}",
    ]

    if not args.skip_spatial:
        spatial = run_spatial(cfg, dirs)
        sections["Spatial Brownian transmission"] = [
            f"Peak infectious with isolation   : {spatial['peak_I_isolation']:.1f}",
            f"Peak infectious without isolation: {spatial['peak_I_no_isolation']:.1f}",
            f"Final recovered with isolation   : {spatial['final_R_isolation']:.1f}",
            f"Final recovered without isolation: {spatial['final_R_no_isolation']:.1f}",
            f"Animation frames written         : {spatial['frames']}",
        ]

    sens_cfg = cfg["sensitivity"]
    _, sens_lines = run_sensitivity_analysis(
        cfg["seir"], sens_cfg["perturbation_ratio"],
        os.path.join(dirs.results, "sensitivity_analysis.csv"),
        os.path.join(dirs.results, "sensitivity_analysis_summary.txt"))
    sections["Sensitivity analysis"] = sens_lines

    compare_latent_period(cfg["seir"], 0.5,
                          os.path.join(dirs.results, "latent_period_comparison.txt"))

    if not args.skip_data:
        real = run_real_data(cfg, dirs, args.data)
        if real is not None:
            est_lines = []
            for name, result in real["estimates"].items():
                est_lines.append(f"{name}: beta={result.fitted_beta:.6g} "
                                 f"gamma={result.fitted_gamma} sigma={result.fitted_sigma} "
                                 f"RMSE={result.error:.4f}")
            sections["Parameter estimation"] = est_lines
            sections["Prediction accuracy"] = [
                f"{m.model_name}: MSE={m.mse:.4f} MAE={m.mae:.4f}" for m in real["metrics"]
            ]
            best = min(real["metrics"], key=lambda m: m.mse)
            sections["Model comparison conclusions"] = [
                f"Column mapping accuracy: {real['mapping_accuracy']:.0%}",
                f"Data integrity issues: {'; '.join(real['integrity_issues']) or 'none'}",
                f"Processed S+E+I+R consistency error: {real['consistency']:.3g}",
                f"Best predicting model (lowest MSE): {best.model_name}",
            ]
    write_analysis_summary(os.path.join(dirs.reports, "analysis_summary.txt"), sections)
    logger.info("All outputs written to %s", dirs.root)
    return 0


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, str(args.log_level).upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        return run_all(args)
    except Exception:  # top-level guard: report instead of crashing silently
        logger.exception("Pipeline failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
