"""Main entry point: runs the classic models, data pipeline, evaluations and reports.

Usage (from the project root):
    python src/main.py [--config config/model_config.json]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

import config as project_config
from config import (
    CONFIG_FILE,
    IMAGES_DIR,
    FRAMES_DIR,
    PROCESSED_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_period,
    compute_prediction_error,  # noqa: F401 - re-exported for users of this entry point
    evaluate_models,
    run_sensitivity_analysis,
    select_best_model,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import DEFAULT_STRATEGIES, SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_parameter_estimation
from report import write_analysis_summary, write_seir_summary
from visualization import (
    plot_isolation_comparison,
    plot_model_fit,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Infectious disease model study pipeline.")
    parser.add_argument("--config", type=Path, default=CONFIG_FILE,
                        help="path to the JSON configuration file")
    return parser.parse_args(argv)


def stage_classic_models(shared: Dict[str, Any]) -> List[str]:
    """SI, SIR and SEIR simulations with their figures."""
    lines: List[str] = []
    si = SIModel()
    si_out = si.run_simulation()
    t_si = np.arange(si.days + 1, dtype=float)
    plot_si_model(si_out, t_si, IMAGES_DIR / "SI_model_result.png")
    lines.append(f"SI: N={si.N}, beta={si.beta}, r={si.contact_rate}; "
                 f"final infectious={si_out['I'][-1]:.2f} over {si.days} days")

    sir = SIRModel()
    sir_out = sir.run_simulation()
    t_sir = np.arange(sir.days + 1, dtype=float)
    plot_sir_model(sir_out, t_sir, IMAGES_DIR / "SIR_model_result.png")
    lines.append(f"SIR: beta={sir.beta}, gamma={sir.gamma}, R0=beta/gamma={sir.basic_reproduction_number:.4f}; "
                 f"peak infectious={sir_out['I'].max():.2f}, final recovered={sir_out['R'][-1]:.2f}")

    seir = SEIRModel()
    seir_out = seir.run_simulation()
    plot_seir_model(seir_out, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DIR / "seir_summary.txt", seir_out, seir_out["R0_basic"])
    lines.append(f"SEIR: beta={seir.beta}, sigma={seir.sigma}, gamma={seir.gamma}, "
                 f"R0_basic={seir_out['R0_basic']:.4f}; peak infectious={seir_out['I'].max():.2f}")
    return lines


def stage_data(shared: Dict[str, Any]) -> List[str]:
    """Data preprocessing, validation, parameter estimation and model comparison."""
    cfg = shared["config"]
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        return ["Raw data could not be loaded; data-driven analyses were skipped.",
                *processor.load_errors]

    lines: List[str] = [
        f"Source file: {RAW_DATA_FILE.name}; raw rows={processor.raw_row_count}, "
        f"raw columns={processor.raw_column_count}, region={processor.region}",
        f"Bias correction applied (interpolation/cummax): {processor.bias_correction_applied}",
    ]
    daily = processor.compute_daily_compartments(
        population=cfg["population"], incubation_days=cfg["incubation_days"]
    )
    processor.write_compartment_files(daily, PROCESSED_DIR)
    lines.append("Validation checks:")
    for check in processor.run_validation_checks():
        status = "PASS" if check.passed else "WARN"
        lines.append(f"  [{status}] {check.check_type}: {check.message}")

    observed_i = daily["I"].to_numpy(dtype=float)
    observed_r = daily["R"].to_numpy(dtype=float)
    observed = {"I": observed_i, "R": observed_r}
    population = float(cfg["population"])

    est_cfg = cfg["estimation"]
    estimator = ParameterEstimator(
        algorithm=est_cfg["algorithm"],
        max_iterations=est_cfg["max_iterations"],
        convergence_tolerance=est_cfg["convergence_tolerance"],
    )
    sir_fit = estimator.fit_sir(observed_i, observed_r, population)
    seir_fit = estimator.fit_seir(observed_i, observed_r, population)
    write_parameter_estimation(RESULTS_DIR / "parameter_estimation.txt", [sir_fit, seir_fit])
    for fit in (sir_fit, seir_fit):
        params = ", ".join(f"{k}={v:.6f}" for k, v in fit["params"].items())
        lines.append(f"{fit['model']} fit: {params}; RMSE={fit['rmse']:.6f}; converged={fit['converged']}")

    rows = evaluate_models(observed, {"SIR": sir_fit["predicted"], "SEIR": seir_fit["predicted"]})
    best = select_best_model(rows)
    conclusion = (f"{best} gives the smallest combined prediction error "
                  f"(MSE={min(r['mse'] for r in rows):.4f}).")
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", rows, conclusion)
    for row in rows:
        lines.append(f"{row['model']}: MSE={row['mse']:.4f}, MAE={row['mae']:.4f}, "
                     f"R2(I)={row['r2_I']:.4f}, R2(R)={row['r2_R']:.4f}")
    lines.append(f"Model comparison conclusion: {conclusion}")

    plot_model_fit(observed_i, observed_r,
                   {"SIR": sir_fit["predicted"], "SEIR": seir_fit["predicted"]},
                   IMAGES_DIR / "model_fit_comparison.png")

    shared["observed"] = observed
    shared["fits"] = {"SIR": sir_fit, "SEIR": seir_fit}
    return lines


def stage_evaluation(shared: Dict[str, Any]) -> List[str]:
    """Sensitivity analysis and latent-period comparison."""
    cfg = shared["config"]
    lines: List[str] = []
    table, summary = run_sensitivity_analysis(
        variation=cfg["sensitivity"]["variation"], steps=cfg["sensitivity"]["steps"]
    )
    table.to_csv(RESULTS_DIR / "sensitivity_analysis.csv", index=False)
    write_sensitivity_summary(RESULTS_DIR / "sensitivity_analysis_summary.txt", summary,
                              cfg["sensitivity"]["variation"])
    ranked = sorted(summary, key=lambda s: abs(s["elasticity"]) if not np.isnan(s["elasticity"]) else 0.0,
                    reverse=True)
    for item in ranked[:3]:
        lines.append(f"Most influential: {item['parameter']} on {item['metric']} "
                     f"(elasticity {item['elasticity']:.4f})")

    latent = compare_latent_period()
    write_latent_period_comparison(RESULTS_DIR / "latent_period_comparison.txt", latent)
    lines.append(f"Latent-period infectiousness changes the peak infectious count by "
                 f"{latent['peak_infectious_difference']:.4f}")
    return lines


def stage_isolation(shared: Dict[str, Any]) -> List[str]:
    """Isolation SEIR model with and without isolation (q = 0)."""
    with_iso = IsolationSEIRModel({})
    with_iso.solve_ode()
    without = IsolationSEIRModel({"q": 0.0})
    without.solve_ode()
    time = with_iso.time
    plot_isolation_comparison(
        time,
        {"I": without.I, "R": without.R},
        {"I": with_iso.I, "R": with_iso.R},
        with_iso.total_isolated(),
        IMAGES_DIR / "isolation_comparison.png",
    )
    peak_no = int(np.argmax(without.I))
    peak_iso = int(np.argmax(with_iso.I))
    return [
        f"Seven-state model with {with_iso.state_transition_count} active transitions, "
        f"{with_iso.days} days",
        f"Peak infectious without isolation: {without.I[peak_no]:.2f} (day {peak_no})",
        f"Peak infectious with isolation:    {with_iso.I[peak_iso]:.2f} (day {peak_iso})",
        f"Peak reduction: {without.I[peak_no] - with_iso.I[peak_iso]:.2f}",
        f"Final recovered without/with: {without.R[-1]:.2f} / {with_iso.R[-1]:.2f}",
    ]


def stage_spatial(shared: Dict[str, Any]) -> List[str]:
    """Spatial Brownian simulation under three isolation strategies."""
    cfg = shared["config"]
    lines: List[str] = []
    baseline_out: Optional[Dict[str, Any]] = None
    for strategy in DEFAULT_STRATEGIES:
        np.random.seed(cfg["random_seed"])
        model = SpatialBrownianModel(strategy.apply({}))
        out = model.run_simulation(
            record_frames=(strategy.name == "baseline"),
            frame_interval=cfg["frame_interval"],
        )
        peak = int(np.argmax(out["I"]))
        lines.append(
            f"{strategy.name}: peak infectious={out['I'][peak]:.0f} on day {peak}, "
            f"final recovered={out['R'][-1]:.0f}, final susceptible={out['S'][-1]:.0f}, "
            f"runtime={out['run_time_seconds']:.2f}s"
        )
        if strategy.name == "baseline":
            baseline_out = out
    if baseline_out is not None:
        plot_spatial_timeseries(baseline_out, IMAGES_DIR / "spatial_brownian_timeseries.png")
        frames = baseline_out["frames"]
        paths = save_spatial_frames(frames, FRAMES_DIR, grid_size=50)
        lines.append(f"Saved {len(paths)} spatial animation frames to {FRAMES_DIR}")
    return lines


def _run_stage(title: str, sections: Dict[str, List[str]], stage: Callable[[Dict[str, Any]], List[str]],
               shared: Dict[str, Any]) -> None:
    """Run one pipeline stage; failures are recorded in the report and do not stop the run."""
    try:
        sections[title] = stage(shared)
        logger.info("stage finished: %s", title)
    except Exception as exc:  # noqa: BLE001 - keep the pipeline running and report the error
        logger.exception("stage failed: %s", title)
        sections[title] = [f"FAILED: {type(exc).__name__}: {exc}"]


def main(argv: Optional[List[str]] = None) -> int:
    """Run the full pipeline and return a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    try:
        cfg = project_config.load_config(args.config)
        project_config.ensure_output_dirs()
    except OSError as exc:
        logger.error("cannot prepare directories or configuration: %s", exc)
        return 1

    np.random.seed(int(cfg["random_seed"]))
    shared: Dict[str, Any] = {"config": cfg}
    sections: Dict[str, List[str]] = {}
    _run_stage("Classic epidemic models (SI, SIR, SEIR)", sections, stage_classic_models, shared)
    _run_stage("Data processing, parameter estimation and model comparison", sections, stage_data, shared)
    _run_stage("Sensitivity and latent-period analysis", sections, stage_evaluation, shared)
    _run_stage("Isolation SEIR model", sections, stage_isolation, shared)
    _run_stage("Spatial Brownian model and isolation strategies", sections, stage_spatial, shared)

    try:
        write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    except OSError as exc:
        logger.error("cannot write analysis summary: %s", exc)
        return 1
    logger.info("analysis summary written to %s", REPORTS_DIR / "analysis_summary.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
