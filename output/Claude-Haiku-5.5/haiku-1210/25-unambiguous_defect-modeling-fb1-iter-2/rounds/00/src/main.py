"""Command-line entry point for the epidemic modelling project.

Run from any directory:  python src/main.py [--config path] [--verbose]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np

from config import (
    IMAGES_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    ensure_output_dirs,
    load_config,
    section,
)
from data_processing import DataProcessor
from model_evaluation import (
    build_sensitivity_specs,
    compare_latent_infectiousness,
    evaluate_predictions,
    run_sensitivity_analysis,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from models.isolation_seir_model import STATE_NAMES, IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (
    estimate_all_models,
    estimate_lines,
    initial_conditions,
    predict_seir,
    predict_si,
    predict_sir,
    write_parameter_estimation,
)
from plotting import (
    make_frame_callback,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
)
from reporting import write_analysis_summary, write_text_file
from validation import check_mass_conservation, check_series

LOGGER = logging.getLogger("main")

DEFAULT_POPULATION = 58_500_000.0
STAGE_ERRORS = (ValueError, OSError, RuntimeError, ArithmeticError, LookupError, TypeError)

SPATIAL_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def setup_logging(verbose: bool) -> None:
    """Configure console logging."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )


def run_stage(name: str, failures: List[str], func: Callable, *args):
    """Run one pipeline stage; errors are logged and recorded, not raised."""
    LOGGER.info("=== Stage: %s ===", name)
    try:
        return func(*args)
    except STAGE_ERRORS as exc:
        LOGGER.error("Stage '%s' failed: %s", name, exc)
        failures.append(name)
        return None


def run_si_stage(cfg: Dict) -> Dict:
    """Simulate the SI model and plot it."""
    model = SIModel(section(cfg, "si"))
    result = model.run_simulation()
    plot_si_result(result, IMAGES_DIR / "SI_model_result.png")
    LOGGER.info("SI model: final infectious count %.1f", result["I"][-1])
    return {"final_I": float(result["I"][-1])}


def run_sir_stage(cfg: Dict) -> Dict:
    """Simulate the SIR model, plot it and exercise unusual parameter values."""
    sir_cfg = section(cfg, "sir")
    model = SIRModel(sir_cfg)
    result = model.run_simulation()
    plot_sir_result(result, IMAGES_DIR / "SIR_model_result.png")
    peak_idx = int(np.argmax(result["I"]))
    LOGGER.info("SIR model: R0 = %s", model.basic_reproduction_number)

    edge_notes: List[str] = []
    cases = (
        ("zero recovery rate (gamma=0)", {"gamma": 0.0}),
        ("negative transmission rate (beta=-0.05)", {"beta": -0.05}),
    )
    for label, override in cases:
        try:
            edge_model = SIRModel({**sir_cfg, **override})
            edge_model.run_simulation()
            edge_notes.append(f"{label}: accepted, R0 = {edge_model.basic_reproduction_number}")
        except ValueError as exc:
            LOGGER.warning("Edge case '%s' rejected: %s", label, exc)
            edge_notes.append(f"{label}: rejected ({exc})")

    return {
        "beta": model.beta,
        "gamma": model.gamma,
        "R0": model.basic_reproduction_number,
        "peak_I": float(result["I"][peak_idx]),
        "peak_day": peak_idx,
        "edge_notes": edge_notes,
    }


def run_seir_stage(cfg: Dict) -> Dict:
    """Simulate the SEIR model, plot it and write its summary file."""
    model = SEIRModel(section(cfg, "seir"))
    result = model.run_simulation()
    plot_seir_result(result, IMAGES_DIR / "SEIR_model_result.png")
    peak_idx = int(np.argmax(result["I"]))
    summary = {
        "R0_basic": float(result["R0_basic"]),
        "peak_infected": float(result["I"][peak_idx]),
        "peak_day": peak_idx,
        "final_size": float(model.N - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }
    issues = check_mass_conservation({k: result[k] for k in ("S", "E", "I", "R")}, model.N)
    lines = [
        "SEIR model summary",
        "=" * 60,
        f"Population N: {model.N:,.0f}",
        f"Days simulated: {model.days}",
        f"Basic reproduction number R0: {summary['R0_basic']:.4f}",
        f"Peak infectious: {summary['peak_infected']:.2f} on day {peak_idx}",
        f"Final epidemic size: {summary['final_size']:.2f}",
        f"Final recovered: {summary['final_recovered']:.2f}",
        "Consistency check: " + ("passed" if not issues else "; ".join(issues)),
    ]
    write_text_file(PROCESSED_DATA_DIR / "seir_summary.txt", lines)
    return summary


def run_isolation_stage(cfg: Dict) -> Dict:
    """Compare the isolation SEIR model with and without isolation measures."""
    iso_cfg = section(cfg, "isolation_seir")
    scenarios = {
        "no_isolation": {**iso_cfg, "q": 0.0, "alpha": 0.0, "lambda_val": 0.0, "deltaH": 0.0},
        "with_isolation": dict(iso_cfg),
    }
    arrays: Dict[str, Dict[str, np.ndarray]] = {}
    population = float(iso_cfg.get("N", 10000.0))
    for name, scenario in scenarios.items():
        model = IsolationSEIRModel(scenario)
        model.solve_ode()
        arrays[name] = {key: getattr(model, key).copy() for key in STATE_NAMES}
        arrays[name]["time"] = model.time.copy()
        population = model.N

    plot_isolation_comparison(
        arrays["no_isolation"], arrays["with_isolation"], IMAGES_DIR / "isolation_comparison.png"
    )
    base, iso = arrays["no_isolation"], arrays["with_isolation"]
    peak_base = float(base["I"].max())
    peak_iso = float(iso["I"].max())
    reduction = 100.0 * (1.0 - peak_iso / peak_base) if peak_base > 0 else 0.0
    return {
        "peak_no_isolation": peak_base,
        "peak_with_isolation": peak_iso,
        "peak_reduction_percent": reduction,
        "cumulative_no_isolation": float(population - base["S"][-1] - base["Sq"][-1]),
        "cumulative_with_isolation": float(population - iso["S"][-1] - iso["Sq"][-1]),
    }


def run_spatial_stage(cfg: Dict) -> Dict:
    """Run the spatial Brownian model under four isolation strategies."""
    base = section(cfg, "spatial")
    interval = int(base.get("frame_interval", 5))
    outcomes: Dict[str, Dict[str, float]] = {}
    frame_count = 0
    for name, strategy in SPATIAL_STRATEGIES.items():
        model = SpatialBrownianModel({**base, **strategy})
        callback = None
        if name == "combined_isolation":
            callback = make_frame_callback(SPATIAL_FRAMES_DIR, model.grid_size, interval)
        result = model.run_simulation(frame_callback=callback)
        if callback is not None:
            frame_count = len(callback.saved_paths)  # type: ignore[attr-defined]
            plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
        peak_idx = int(np.argmax(result["I"]))
        outcomes[name] = {
            "peak_infected": float(result["I"][peak_idx]),
            "peak_day": peak_idx,
            "final_cumulative_infected": float(result["cumulative_infected"][-1]),
            "max_isolated": float(result["isolated"].max()),
        }
        LOGGER.info(
            "Spatial %s: peak I = %.0f, final cumulative infections = %.0f",
            name, outcomes[name]["peak_infected"], outcomes[name]["final_cumulative_infected"],
        )
    return {"strategies": outcomes, "frames": frame_count}


def run_data_stage(cfg: Dict) -> Dict:
    """Load real data, derive S/E/I/R series, write data files and fit parameters."""
    data_cfg = section(cfg, "data")
    est_cfg = section(cfg, "estimation")
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        LOGGER.warning("Real-data modelling skipped: could not load %s", RAW_DATA_PATH)
        return {"available": False}

    population = float(data_cfg.get("population", DEFAULT_POPULATION))
    incubation = int(data_cfg.get("incubation_days", 5))
    states = processor.compute_daily_states(population, incubation)
    processor.save_processed_series(states, PROCESSED_DATA_DIR)

    method = str(est_cfg.get("method", "least_squares"))
    dt = float(est_cfg.get("dt", 0.5))
    estimates = estimate_all_models(states, population, method=method, dt=dt)
    data_lines = [
        f"Data source: {RAW_DATA_PATH}",
        f"Days in series: {len(states)}",
        *processor.mapping_lines(),
    ]
    write_parameter_estimation(RESULTS_DIR / "parameter_estimation.txt", estimates, method, population, data_lines)
    return {
        "available": True,
        "states": states,
        "estimates": estimates,
        "population": population,
        "dt": dt,
        "estimates_lines": estimate_lines(estimates),
    }


def run_comparison_stage(data: Dict) -> Dict:
    """Compare SI, SIR and SEIR predictions of active cases with the data."""
    states = data["states"]
    population = data["population"]
    dt = data["dt"]
    days = len(states) - 1
    ic = initial_conditions(states, population)
    obs = states["I"].to_numpy(dtype=float)
    issues = check_series("observed active cases", obs)
    est = data["estimates"]
    predictions = {
        "SI": predict_si(est["SI"]["beta"].fitted_value, population, ic["I0"], days, dt),
        "SIR": predict_sir(
            est["SIR"]["beta"].fitted_value, est["SIR"]["gamma"].fitted_value,
            population, ic["I0"], ic["R0"], days, dt,
        )["I"],
        "SEIR": predict_seir(
            est["SEIR"]["beta"].fitted_value, est["SEIR"]["sigma"].fitted_value,
            est["SEIR"]["gamma"].fitted_value, population,
            ic["E0"], ic["I0"], ic["R0"], days, dt,
        )["I"],
    }
    metrics = evaluate_predictions(obs, predictions)
    notes = [f"Data issues: {issue}" for issue in issues] or ["Data checks: passed"]
    best = write_model_comparison(
        RESULTS_DIR / "model_comparison.txt",
        "Hubei active infections (I) from epidemic_data.xlsx",
        metrics,
        len(obs),
        notes,
    )
    return {"metrics": metrics, "best": best}


def run_latent_stage(cfg: Dict) -> List[dict]:
    """Compare SEIR with and without infectiousness during the latent period."""
    rows = compare_latent_infectiousness(section(cfg, "seir"), [0.0, 0.5, 1.0])
    write_latent_comparison(RESULTS_DIR / "latent_period_comparison.txt", rows)
    return rows


def run_sensitivity_stage(cfg: Dict) -> Dict:
    """Parameter sensitivity analysis for SIR and SEIR."""
    sens_cfg = section(cfg, "sensitivity")
    variations = [float(v) for v in sens_cfg.get("variations_percent", [-20, -10, 10, 20])]
    specs = build_sensitivity_specs(section(cfg, "sir"), section(cfg, "seir"))
    rows = run_sensitivity_analysis(specs, variations)
    write_sensitivity_csv(rows, RESULTS_DIR / "sensitivity_analysis.csv")
    lines = write_sensitivity_summary(rows, RESULTS_DIR / "sensitivity_analysis_summary.txt")
    return {"rows": rows, "lines": lines}


def main(argv: Optional[List[str]] = None) -> int:
    """Run the full pipeline. Returns 0 on success, 1 if any stage failed."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--config", type=Path, default=None, help="JSON configuration file")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    ensure_output_dirs()
    cfg = load_config(args.config)
    failures: List[str] = []
    results: Dict[str, object] = {}

    si_out = run_stage("SI model", failures, run_si_stage, cfg)
    if si_out:
        results["si"] = si_out

    sir_out = run_stage("SIR model", failures, run_sir_stage, cfg)
    if sir_out:
        results["sir"] = sir_out

    seir_out = run_stage("SEIR model", failures, run_seir_stage, cfg)
    if seir_out:
        results["seir"] = seir_out

    iso_out = run_stage("isolation SEIR model", failures, run_isolation_stage, cfg)
    if iso_out:
        results["isolation"] = iso_out

    spatial_out = run_stage("spatial Brownian model", failures, run_spatial_stage, cfg)
    if spatial_out:
        results["spatial"] = spatial_out

    data = run_stage("real data pipeline", failures, run_data_stage, cfg)
    data_report: Dict[str, object] = {"available": False}
    if data and data.get("available"):
        comparison = run_stage("model comparison", failures, run_comparison_stage, data)
        data_report = {
            "available": True,
            "estimates_lines": data["estimates_lines"],
            "metrics": comparison["metrics"] if comparison else None,
            "best": comparison["best"] if comparison else None,
        }
    results["data"] = data_report

    latent_rows = run_stage("latent period comparison", failures, run_latent_stage, cfg)
    if latent_rows:
        results["latent"] = latent_rows

    sens = run_stage("sensitivity analysis", failures, run_sensitivity_stage, cfg)
    if sens:
        results["sensitivity_lines"] = sens["lines"]

    results["failures"] = list(failures)
    run_stage("analysis summary", failures, write_analysis_summary, REPORTS_DIR / "analysis_summary.txt", results)
    if failures:
        LOGGER.error("Completed with failed stages: %s", ", ".join(failures))
        return 1
    LOGGER.info("All stages completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
