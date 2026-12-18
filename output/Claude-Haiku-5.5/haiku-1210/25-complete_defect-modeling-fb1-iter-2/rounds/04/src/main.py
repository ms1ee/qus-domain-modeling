"""Main entry point of the project.

Runs the classic SI/SIR/SEIR models, the Hubei data pipeline and parameter
estimation, model comparison, latent-period and sensitivity analyses, the
isolation SEIR model, the spatial Brownian simulation and the final report.

Usage:
    python src/main.py [--config PATH] [--skip-spatial] [--verbose]
"""

from __future__ import annotations

import argparse
import copy
import datetime as _dt
import logging
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from config import (
    BACKUP_DIR,
    CONFIG_FILE,
    FRAME_DIR,
    IMAGE_DIR,
    PROCESSED_DIR,
    RAW_DATA_FILE,
    REPORT_DIR,
    RESULT_DIR,
    ensure_output_directories,
    load_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    SensitivityAnalysis,
    compare_latent_infectiousness,
    compare_models,
    write_latent_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import (
    DEFAULT_ISOLATION_STRATEGIES,
    SpatialBrownianModel,
)
from parameter_estimation import (
    EstimationResult,
    ParameterEstimator,
    write_estimation_results,
)
from report import AnalysisReport, Section
from visualization import Visualization

logger = logging.getLogger("main")

ISOLATION_CURVE_KEYS = ("time", "S", "E", "I", "Sq", "Eq", "H", "R")


def setup_logging(verbose: bool) -> None:
    """Configure console logging."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def run_stage(name: str, func: Callable[..., Any], *args: Any) -> Tuple[bool, Any]:
    """Run a pipeline stage; failures are logged and do not stop the program."""
    try:
        result = func(*args)
        logger.info("stage '%s' finished", name)
        return True, result
    except Exception:  # keep the remaining stages running
        logger.exception("stage '%s' failed", name)
        return False, None


def _peak(time: np.ndarray, series: np.ndarray) -> Tuple[float, int]:
    idx = int(np.argmax(series))
    return float(series[idx]), int(time[idx])


# ---------------------------------------------------------------------------
# Stage 1: classic models
# ---------------------------------------------------------------------------
def write_seir_summary(result: Dict[str, np.ndarray], r0: float, path: Path) -> Path:
    peak_i, peak_day = _peak(result["time"], result["I"])
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Basic reproduction number R0 = beta/gamma: {r0:.4f}",
        f"Peak infectious: {peak_i:.2f} on day {peak_day}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Simulation length: {int(result['time'][-1])} days",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def stage_classic_models(cfg: Dict[str, Any], viz: Visualization) -> Dict[str, Any]:
    si_result = SIModel(cfg["si"]).run_simulation()
    viz.plot_si(si_result)

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    viz.plot_sir(sir_result)
    logger.info("SIR R0 = %.4f", sir_model.basic_reproduction_number)

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    viz.plot_seir(seir_result)
    write_seir_summary(
        {k: seir_result[k] for k in ("time", "I", "S", "R")},
        seir_result["R0_basic"],
        PROCESSED_DIR / "seir_summary.txt",
    )
    return {"SI": si_result, "SIR": sir_result, "SEIR": seir_result}


# ---------------------------------------------------------------------------
# Stage 2: data pipeline and parameter estimation
# ---------------------------------------------------------------------------
def backup_raw_data(path: Path) -> Optional[Path]:
    """Create a timestamped backup copy of the raw Excel file."""
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        target = BACKUP_DIR / f"epidemic_data_{stamp}.xlsx"
        shutil.copy2(path, target)
        return target
    except OSError as exc:
        logger.error("backup of raw data failed: %s", exc)
        return None


def stage_data(cfg: Dict[str, Any]) -> Tuple[DataProcessor, Any]:
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        raise RuntimeError(f"cannot load {RAW_DATA_FILE}: {processor.last_error}")
    backup_raw_data(RAW_DATA_FILE)
    states = processor.compute_daily_states(cfg["data"]["population"], cfg["data"]["latent_days"])
    processor.save_state_files(states, PROCESSED_DIR)
    return processor, states


def stage_estimation(cfg: Dict[str, Any], states: Any) -> Tuple[EstimationResult, EstimationResult]:
    data_cfg = cfg["data"]
    estimator = ParameterEstimator(
        algorithm=data_cfg["estimation_algorithm"],
        convergence_tolerance=data_cfg["convergence_tolerance"],
        max_iterations=data_cfg["max_iterations"],
    )
    obs = DataProcessor.observed_series(states)
    population = float(data_cfg["population"])
    sir_fit = estimator.fit_sir(obs["I"], obs["R"], population)
    seir_fit = estimator.fit_seir(obs["E"], obs["I"], obs["R"], population)
    write_estimation_results(
        [sir_fit, seir_fit],
        RESULT_DIR / "parameter_estimation.txt",
        population,
        data_cfg["estimation_algorithm"],
        len(states),
    )
    return sir_fit, seir_fit


def stage_comparison(states: Any, sir_fit: EstimationResult, seir_fit: EstimationResult) -> List[dict]:
    obs = DataProcessor.observed_series(states)
    observed = {"I": obs["I"], "R": obs["R"]}
    persistence = {
        "I": np.concatenate([[obs["I"][0]], obs["I"][:-1]]),
        "R": np.concatenate([[obs["R"][0]], obs["R"][:-1]]),
    }
    predictions = {
        "SIR (fitted)": {"I": sir_fit.predicted["I"], "R": sir_fit.predicted["R"]},
        "SEIR (fitted)": {"I": seir_fit.predicted["I"], "R": seir_fit.predicted["R"]},
        "Persistence baseline": persistence,
    }
    rows = compare_models(observed, predictions)
    best = min(rows, key=lambda r: r["mean_mse"])
    notes = [
        "",
        "Persistence baseline predicts each day with the previous day's observation.",
        f"Best-fitting model: {best['model']}",
    ]
    write_model_comparison(rows, RESULT_DIR / "model_comparison.txt", notes)
    return rows


# ---------------------------------------------------------------------------
# Stage 3: latent period, sensitivity, isolation model
# ---------------------------------------------------------------------------
def stage_latent(cfg: Dict[str, Any]) -> List[dict]:
    rows = compare_latent_infectiousness(cfg["seir"])
    write_latent_comparison(rows, RESULT_DIR / "latent_period_comparison.txt")
    return rows


def stage_sensitivity(cfg: Dict[str, Any]) -> Any:
    analysis = SensitivityAnalysis(cfg["seir"], cfg["sensitivity"]["variations"])
    table = analysis.run()
    SensitivityAnalysis.save(
        table,
        RESULT_DIR / "sensitivity_analysis.csv",
        RESULT_DIR / "sensitivity_analysis_summary.txt",
    )
    return table


def stage_isolation(cfg: Dict[str, Any], viz: Visualization) -> Dict[str, Any]:
    iso_cfg = dict(cfg["isolation"])
    base_cfg = dict(iso_cfg)
    base_cfg["q"] = 0.0          # no susceptible isolation
    base_cfg["lambda_val"] = 0.0  # no exposed isolation

    base_model = IsolationSEIRModel(base_cfg)
    base_model.solve_ode()
    iso_model = IsolationSEIRModel(iso_cfg)
    iso_model.solve_ode()

    base = {k: getattr(base_model, k) for k in ISOLATION_CURVE_KEYS if k != "time"}
    base["time"] = base_model.time
    iso = {k: getattr(iso_model, k) for k in ISOLATION_CURVE_KEYS if k != "time"}
    iso["time"] = iso_model.time
    viz.plot_isolation_comparison(base, iso)
    return {"baseline": base, "isolated": iso}


# ---------------------------------------------------------------------------
# Stage 4: spatial Brownian simulation
# ---------------------------------------------------------------------------
def stage_spatial(cfg: Dict[str, Any], viz: Visualization) -> Dict[str, Dict[str, Any]]:
    results: Dict[str, Dict[str, Any]] = {}
    frame_interval = int(cfg["spatial"].get("frame_interval", 5))
    for strategy in DEFAULT_ISOLATION_STRATEGIES:
        sp_cfg = copy.deepcopy(cfg["spatial"])
        sp_cfg.update(strategy.to_config())
        sp_cfg["strategy_name"] = strategy.name
        model = SpatialBrownianModel(sp_cfg)
        is_baseline = strategy.name == "baseline"
        result = model.run_simulation(snapshot_interval=frame_interval if is_baseline else 0)
        results[strategy.name] = result
        logger.info(
            "spatial strategy %s: peak infectious %.0f",
            strategy.name,
            float(np.max(result["I"])),
        )
        if is_baseline:
            viz.plot_spatial_frames(model.snapshots, model.grid_size, FRAME_DIR)
    viz.plot_spatial_timeseries(results)
    return results


# ---------------------------------------------------------------------------
# Stage 5: report
# ---------------------------------------------------------------------------
def build_sections(
    processor: Optional[DataProcessor],
    fits: Optional[Tuple[EstimationResult, EstimationResult]],
    comparison: Optional[List[dict]],
    sensitivity: Any,
    latent: Optional[List[dict]],
    isolation: Optional[Dict[str, Any]],
    spatial: Optional[Dict[str, Dict[str, Any]]],
) -> List[Section]:
    sections: List[Section] = []

    data_lines: List[str] = []
    if processor is not None and processor.integrity_report.get("loaded"):
        rep = processor.integrity_report
        data_lines += [
            f"Source file: {rep.get('source_file')}",
            f"Rows: {rep.get('rows')} (expected {rep.get('expected_rows')}, ok={rep.get('row_count_ok')})",
            f"Date range: {rep.get('date_start')} to {rep.get('date_end')}",
            f"Cleaning corrections: {processor._cleaning_stats}",
        ]
    sections.append(("Data preprocessing", data_lines))

    fit_lines: List[str] = []
    if fits is not None:
        sir_fit, seir_fit = fits
        for fit in (sir_fit, seir_fit):
            fit_lines.append(
                f"{fit.model_name}: RMSE={fit.error:.2f}, beta={fit.fitted_beta:.5f}, "
                f"gamma={fit.fitted_gamma:.5f}, R0={fit.basic_reproduction_number:.3f}, "
                f"converged={fit.success}"
            )
        fit_lines.append(
            "Fit assessment: both models are fitted to active cases I(t) and removed cases R(t); "
            "lower RMSE indicates closer agreement with the observed trajectory."
        )
    sections.append(("Model fit assessment and parameter estimation", fit_lines))

    pred_lines: List[str] = []
    if comparison is not None:
        for row in comparison:
            pred_lines.append(
                f"{row['model']}: I_MSE={row['I_mse']:.4g}, I_MAE={row['I_mae']:.4g}, "
                f"R_MSE={row['R_mse']:.4g}, R_MAE={row['R_mae']:.4g}"
            )
        best = min(comparison, key=lambda r: r["mean_mse"])
        pred_lines.append(f"Conclusion: {best['model']} gives the best prediction accuracy.")
    sections.append(("Prediction accuracy", pred_lines))

    sens_lines: List[str] = []
    if sensitivity is not None:
        sens_lines = SensitivityAnalysis.summarise(sensitivity)
    sections.append(("Sensitivity analysis", sens_lines))

    latent_lines: List[str] = []
    if latent is not None:
        for row in latent:
            latent_lines.append(
                f"Latent infectiousness={row['latent_infectiousness']}: peak infected "
                f"{row['peak_infected']:.1f} on day {row['peak_day']}, final size "
                f"{100 * row['epidemic_size_fraction']:.2f}%"
            )
    sections.append(("Latent-period infectiousness", latent_lines))

    iso_lines: List[str] = []
    if isolation is not None:
        base_peak, base_day = _peak(isolation["baseline"]["time"], isolation["baseline"]["I"])
        iso_peak, iso_day = _peak(isolation["isolated"]["time"], isolation["isolated"]["I"])
        reduction = 100.0 * (base_peak - iso_peak) / base_peak if base_peak > 0 else float("nan")
        iso_lines.append(f"Peak infectious without isolation: {base_peak:.2f} (day {base_day})")
        iso_lines.append(f"Peak infectious with isolation: {iso_peak:.2f} (day {iso_day})")
        iso_lines.append(f"Peak reduction by isolation measures: {reduction:.2f}%")
    sections.append(("Isolation mechanism effect", iso_lines))

    spatial_lines: List[str] = []
    if spatial is not None:
        for name, res in spatial.items():
            peak, day = _peak(res["time"], res["I"])
            spatial_lines.append(
                f"Strategy {name}: peak infectious {peak:.0f} on day {day}, "
                f"final recovered {res['R'][-1]:.0f} of {int(res['S'][0] + res['E'][0] + res['I'][0] + res['R'][0])}"
            )
        if "no_isolation" in spatial and "baseline" in spatial:
            no_iso = float(np.max(spatial["no_isolation"]["I"]))
            base = float(np.max(spatial["baseline"]["I"]))
            if no_iso > 0:
                spatial_lines.append(
                    f"Baseline isolation lowers the spatial peak by {100 * (no_iso - base) / no_iso:.2f}%"
                )
    sections.append(("Spatial Brownian transmission", spatial_lines))

    conclusion: List[str] = []
    if comparison is not None:
        best = min(comparison, key=lambda r: r["mean_mse"])
        conclusion.append(f"Best data-fitting model: {best['model']}.")
    if isolation is not None:
        conclusion.append("Isolation measures reduce the peak of infectious cases in the compartmental model.")
    if spatial is not None:
        conclusion.append("Isolating exposed and infectious individuals suppresses spatial spread.")
    sections.append(("Model comparison conclusions", conclusion))
    return sections


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Infectious disease Markov/Brownian model study")
    parser.add_argument("--config", default=str(CONFIG_FILE), help="JSON configuration file")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial simulation")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    ensure_output_directories()
    cfg = load_config(Path(args.config))
    viz = Visualization(IMAGE_DIR, dpi=cfg["visualization"]["dpi"], output_format=cfg["visualization"]["output_format"])

    failures = 0
    ok, _ = run_stage("classic models", stage_classic_models, cfg, viz)
    failures += 0 if ok else 1

    processor: Optional[DataProcessor] = None
    states = None
    ok, data = run_stage("data pipeline", stage_data, cfg)
    failures += 0 if ok else 1
    if ok:
        processor, states = data

    fits = None
    comparison = None
    if states is not None:
        ok, fits = run_stage("parameter estimation", stage_estimation, cfg, states)
        failures += 0 if ok else 1
        if ok and fits is not None:
            ok, comparison = run_stage("model comparison", stage_comparison, states, fits[0], fits[1])
            failures += 0 if ok else 1
            if not ok:
                comparison = None
        else:
            fits = None

    ok, latent = run_stage("latent period comparison", stage_latent, cfg)
    failures += 0 if ok else 1
    ok, sensitivity = run_stage("sensitivity analysis", stage_sensitivity, cfg)
    failures += 0 if ok else 1
    ok, isolation = run_stage("isolation model", stage_isolation, cfg, viz)
    failures += 0 if ok else 1

    spatial = None
    if not args.skip_spatial:
        ok, spatial = run_stage("spatial simulation", stage_spatial, cfg, viz)
        failures += 0 if ok else 1

    sections = build_sections(processor, fits, comparison, sensitivity, latent, isolation, spatial)
    ok, _ = run_stage(
        "analysis report",
        lambda: AnalysisReport(REPORT_DIR / "analysis_summary.txt").write(sections),
    )
    failures += 0 if ok else 1

    if failures:
        logger.error("completed with %d failed stage(s)", failures)
        return 1
    logger.info("all stages completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
