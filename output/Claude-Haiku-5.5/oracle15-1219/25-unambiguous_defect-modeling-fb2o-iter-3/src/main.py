"""Main entry point.

Runs the SI, SIR and SEIR models, the Hubei data pipeline and parameter
estimation, the isolation SEIR model, the spatial Brownian model, the
sensitivity and latent-period analyses, validation checks, and writes all
outputs under output/ and data/.

Usage (from the project root):  python src/main.py [--config FILE]
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import numpy as np

import visualization as viz
from config import (
    CONFIG_PATH,
    DATA_DIR,
    FRAMES_DIR,
    IMAGES_DIR,
    OUTPUT_DATA_DIR,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_directories,
    load_json_config,
    save_json_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    compute_prediction_error,
    run_sensitivity_analysis,
    seir_metrics,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import ISOLATION_STRATEGIES, SpatialBrownianModel
from parameter_estimation import estimate_all, write_estimation_report
from reporting import write_analysis_summary
from validation import ValidationResult, check_result_consistency

logger = logging.getLogger("epidemic")

SECTION_TITLES = (
    "Model fit assessment",
    "Parameter estimation results",
    "Prediction accuracy analysis",
    "Sensitivity analysis results",
    "Model comparison conclusions",
    "Validation",
)


def setup_logging(level: str) -> None:
    """Configure console logging."""
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def parse_arguments(argv=None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Epidemic model study pipeline")
    parser.add_argument("--config", type=Path, default=None,
                        help="JSON configuration file (defaults to data/model_config.json)")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def run_safely(label: str, func, *args):
    """Run one pipeline stage; log and swallow errors so later stages still run."""
    start = time.perf_counter()
    try:
        value = func(*args)
    except Exception:  # top-level guard: one failing stage must not stop the run
        logger.exception("%s failed", label)
        return None
    logger.info("%s finished in %.2f s", label, time.perf_counter() - start)
    return value


def _write_seir_summary(model: SEIRModel, metrics: dict, path: Path) -> None:
    """Write key SEIR results to output/data/seir_summary.txt."""
    lines = [
        "SEIR model summary",
        f"N = {model.N:.0f}, beta = {model.beta}, sigma = {model.sigma}, "
        f"gamma = {model.gamma}, r = {model.r}",
        f"Simulation length: {model.days} days",
        f"Basic reproduction number R0 = {metrics['R0_basic']:.4f}",
        f"Peak infectious: {metrics['peak_I']:.2f} on day {metrics['peak_day']:.0f}",
        f"Final attack rate: {metrics['final_size']:.4f}",
        f"Final recovered: {metrics['final_R']:.2f}",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def step_basic_models(cfg: dict, checks: list, sections: dict) -> None:
    """SI, SIR (with unusual-parameter handling) and SEIR models."""
    si_model = SIModel(cfg["si"])
    si_result = si_model.run_simulation()
    checks.extend(check_result_consistency(si_result, si_model.N, "SI"))
    viz.plot_si(si_result, IMAGES_DIR / "SI_model_result.png")
    sections["Model fit assessment"].append(
        f"SI: final infected = {si_result['I'][-1]:.1f} of N = {si_model.N:.0f}")

    for bad in ({"gamma": 0.0}, {"beta": -0.05}):
        try:
            SIRModel({**cfg["sir"], **bad}).run_simulation()
        except ValueError as exc:
            logger.warning("unusual SIR parameters %s handled: %s", bad, exc)
            checks.append(ValidationResult("parameter_validity", True,
                                           f"rejected {bad}: {exc}"))

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    checks.extend(check_result_consistency(sir_result, sir_model.N, "SIR"))
    viz.plot_sir(sir_result, IMAGES_DIR / "SIR_model_result.png")
    sections["Model fit assessment"].append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
        f"final recovered = {sir_result['R'][-1]:.1f}")

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    checks.extend(check_result_consistency(seir_result, seir_model.N, "SEIR"))
    viz.plot_seir(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    metrics = seir_metrics(seir_result, seir_model.N)
    _write_seir_summary(seir_model, metrics, OUTPUT_DATA_DIR / "seir_summary.txt")
    sections["Model fit assessment"].append(
        f"SEIR: R0 = {metrics['R0_basic']:.3f}, peak I = {metrics['peak_I']:.1f} "
        f"on day {metrics['peak_day']:.0f}")


def step_data_and_estimation(cfg: dict, checks: list, sections: dict):
    """Load and preprocess the Hubei data, fit the models and compare predictions."""
    processor = DataProcessor(population=cfg["population"],
                              incubation_days=cfg["incubation_days"])
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("Hubei data could not be loaded; data-driven steps skipped")
        sections["Parameter estimation results"].append(
            "Skipped: data file could not be loaded.")
        return None
    observed = processor.process()
    checks.extend(processor.validation_results)
    processor.save_processed([DATA_DIR, OUTPUT_DATA_DIR])
    processor.write_column_log(RESULTS_DIR / "column_mapping_log.txt")

    population = float(cfg["population"])
    estimates = estimate_all(observed, population, cfg["seir"]["r"])
    write_estimation_report(estimates, RESULTS_DIR / "parameter_estimation.txt", population)
    for est in estimates:
        values = ", ".join(f"{p.parameter_name}={p.fitted_value:.5f}" for p in est.estimates)
        sections["Parameter estimation results"].append(
            f"{est.method}: {values}; RMSE = {est.rmse:.2f}; converged = {est.converged}")
        sections["Model fit assessment"].append(
            f"{est.method} fit RMSE = {est.rmse:.2f} cumulative cases "
            f"({'converged' if est.converged else 'did not converge'})")

    predictions = {est.method: est.predicted_cumulative
                   for est in estimates if est.predicted_cumulative is not None}
    errors = [compute_prediction_error(observed["confirmed"], pred, name)
              for name, pred in predictions.items()]
    notes = [
        "Predictions are compared with observed cumulative confirmed cases.",
        "SI predicts cumulative infections I; SIR predicts I + R; SEIR predicts E + I + R.",
    ]
    if errors:
        write_model_comparison(errors, RESULTS_DIR / "model_comparison.txt",
                               "cumulative confirmed cases", notes)
        viz.plot_model_vs_data(observed["confirmed"], predictions,
                               IMAGES_DIR / "model_vs_data.png")
        for err in errors:
            sections["Prediction accuracy analysis"].append(
                f"{err.model}: MSE = {err.mse:.2f}, MAE = {err.mae:.2f}")
        best = min(errors, key=lambda e: e.mse)
        sections["Model comparison conclusions"].append(
            f"Lowest MSE among fitted models: {best.model}")
    return observed


def _isolation_arrays(model: IsolationSEIRModel) -> dict:
    """Collect solved isolation-model states into a dict."""
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}


def step_isolation(cfg: dict, checks: list, sections: dict) -> None:
    """Compare the isolation SEIR model with a baseline that has no isolation."""
    isolated_cfg = dict(cfg["isolation"])
    baseline_cfg = {**isolated_cfg, "q": 0.0, "lambda_val": 0.0, "alpha": 0.0,
                    "deltaI": 0.0, "deltaH": 0.0}
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(isolated_cfg)
    isolated.solve_ode()
    base_arr = _isolation_arrays(baseline)
    iso_arr = _isolation_arrays(isolated)
    checks.extend(check_result_consistency(base_arr, baseline.N, "isolation baseline"))
    checks.extend(check_result_consistency(iso_arr, isolated.N, "isolation model"))
    viz.plot_isolation_comparison(base_arr, iso_arr, isolated.N,
                                  IMAGES_DIR / "isolation_comparison.png")
    peak_base = float(np.max(baseline.I))
    peak_iso = float(np.max(isolated.I))
    reduction = (1.0 - peak_iso / peak_base) * 100.0 if peak_base > 0 else float("nan")
    sections["Model comparison conclusions"].append(
        f"Isolation: peak infectious falls from {peak_base:.1f} to {peak_iso:.1f} "
        f"({reduction:.1f}% reduction) over {isolated.days} days")


def step_spatial(cfg: dict, checks: list, sections: dict) -> None:
    """Spatial Brownian simulation, animation frames and isolation-strategy comparison."""
    base = dict(cfg["spatial"])
    model = SpatialBrownianModel(base)
    result = model.run_simulation()
    checks.extend(check_result_consistency(result, model.N, "spatial model"))
    viz.plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = viz.save_spatial_frames(result["snapshots"], model.grid_size,
                                     FRAMES_DIR, int(cfg["frame_interval"]))
    logger.info("saved %d spatial frames", len(frames))

    rows = []
    for strategy in ISOLATION_STRATEGIES:
        strat_model = SpatialBrownianModel({**base, **strategy.to_config()})
        res = strat_model.run_simulation()
        peak_idx = int(np.argmax(res["I"]))
        total_infected = strat_model.N - res["S"][-1]
        rows.append(
            f"{strategy.name:<20s} v1={strategy.exposed_isolation_rate:.3f} "
            f"v2={strategy.infectious_isolation_rate:.3f} "
            f"duration={strategy.isolation_duration_days:>2d} d  "
            f"peak I={res['I'].max():.0f} (day {peak_idx})  "
            f"total infected={total_infected:.0f}")
    out_path = RESULTS_DIR / "spatial_isolation_strategies.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("Spatial isolation strategies (same seed per run where set)\n"
                        + "\n".join(rows) + "\n", encoding="utf-8")
    sections["Model comparison conclusions"].append(
        f"Spatial model: {len(rows)} isolation strategies compared; see "
        "results/spatial_isolation_strategies.txt")


def step_sensitivity(cfg: dict, sections: dict) -> None:
    """One-at-a-time sensitivity analysis of the SEIR model."""
    _, indices = run_sensitivity_analysis(
        cfg["seir"], float(cfg["sensitivity_variation"]),
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt")
    ranked = sorted(indices.items(),
                    key=lambda kv: abs(kv[1]["peak_I"]) if np.isfinite(kv[1]["peak_I"]) else -1,
                    reverse=True)
    for name, idx in ranked:
        sections["Sensitivity analysis results"].append(
            f"{name}: peak-infectious index = {idx['peak_I']:.3f}, "
            f"final-size index = {idx['final_size']:.3f}")


def step_latent(cfg: dict, sections: dict) -> None:
    """Compare SEIR with and without infectiousness during the latent period."""
    outcome = compare_latent_infectiousness(
        cfg["seir"], float(cfg["latent_epsilon"]),
        RESULTS_DIR / "latent_period_comparison.txt")
    base_m = outcome["no_latent_infectiousness"]
    lat_m = outcome["latent_infectious"]
    sections["Model comparison conclusions"].append(
        f"Latent infectiousness (epsilon={lat_m['epsilon']}): peak infectious "
        f"{base_m['peak_I']:.1f} -> {lat_m['peak_I']:.1f}; final attack rate "
        f"{base_m['final_size']:.4f} -> {lat_m['final_size']:.4f}")


def main(argv=None) -> int:
    """Run the full pipeline and return a process exit code."""
    args = parse_arguments(argv)
    setup_logging(args.log_level)
    ensure_output_directories()
    cfg = load_json_config(args.config)
    save_json_config(cfg, CONFIG_PATH)
    np.random.seed(int(cfg["random_seed"]))

    checks: list[ValidationResult] = []
    sections: dict[str, list[str]] = {title: [] for title in SECTION_TITLES}

    run_safely("Basic models", step_basic_models, cfg, checks, sections)
    run_safely("Data pipeline and estimation", step_data_and_estimation,
               cfg, checks, sections)
    run_safely("Isolation SEIR", step_isolation, cfg, checks, sections)
    run_safely("Spatial model", step_spatial, cfg, checks, sections)
    run_safely("Sensitivity analysis", step_sensitivity, cfg, sections)
    run_safely("Latent-period comparison", step_latent, cfg, sections)

    failed = [c for c in checks if not c.passed]
    sections["Validation"].append(
        f"{len(checks)} checks run, {len(failed)} failed")
    for res in failed:
        sections["Validation"].append(f"FAIL {res.check_type}: {res.message}")

    report_path = write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("analysis summary written to %s", report_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
