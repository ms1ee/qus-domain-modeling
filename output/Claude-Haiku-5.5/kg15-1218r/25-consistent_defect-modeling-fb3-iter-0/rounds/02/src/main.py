"""Main entry point of the infectious disease modelling project.

Usage (from any directory):
    python src/main.py [--config PATH] [--seed N]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from config_manager import (DEFAULT_CONFIG_PATH, EXCEL_DATA_PATH, IMAGES_DIR,
                            PROCESSED_DATA_DIR, REPORTS_DIR, RESULTS_DIR,
                            SPATIAL_FRAMES_DIR, ensure_output_dirs, load_model_config)
from data_processing import DataProcessor
from model_evaluation import (analyze_spatial_isolation, compare_latent_period,
                              compare_models, run_sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel, no_isolation_config
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, format_fit_report
from reporting import write_analysis_summary, write_lines
from visualization import Visualizer

logger = logging.getLogger("main")
Section = Tuple[str, List[str]]


def run_si_stage(ctx: dict) -> List[str]:
    model = SIModel(ctx["config"]["si"])
    res = model.run_simulation()
    time = np.arange(len(res["S"]), dtype=float)
    ctx["viz"].plot_si(res, time, IMAGES_DIR / "SI_model_result.png")
    return [f"Population N={model.N:.0f}, beta={model.beta}, r={model.contact_rate}",
            f"Days simulated: {len(time) - 1}",
            f"Final S = {res['S'][-1]:.2f}, final I = {res['I'][-1]:.2f}",
            f"Figure: {IMAGES_DIR / 'SI_model_result.png'}"]


def run_sir_stage(ctx: dict) -> List[str]:
    model = SIRModel(ctx["config"]["sir"])
    res = model.run_simulation()
    time = np.arange(len(res["S"]), dtype=float)
    ctx["viz"].plot_sir(res, time, IMAGES_DIR / "SIR_model_result.png",
                        model.basic_reproduction_number)
    lines = [f"beta={model.beta}, gamma={model.gamma}, R0 = beta/gamma = "
             f"{model.basic_reproduction_number:.4f}",
             f"Peak infectious count: {np.max(res['I']):.2f} on day {int(np.argmax(res['I']))}",
             f"Final recovered: {res['R'][-1]:.2f}",
             "", "Edge-case and parameter validation checks:"]
    cases = [
        ("gamma=0 (valid, SI limit)", {"gamma": 0.0}),
        ("negative beta", {"beta": -0.05}),
        ("out-of-range beta", {"beta": 2.0}),
        ("abnormal initial conditions", {"S0": 100}),
        ("incorrect time step dt=0", {"dt": 0}),
        ("abnormal population N=-5", {"N": -5}),
    ]
    for label, override in cases:
        try:
            test_model = SIRModel({**ctx["config"]["sir"], **override})
            lines.append(f"  {label}: accepted (R0 = {test_model.basic_reproduction_number})")
        except ValueError as exc:
            lines.append(f"  {label}: rejected -> {exc}")
    return lines


def run_seir_stage(ctx: dict) -> List[str]:
    model = SEIRModel(ctx["config"]["seir"])
    res = model.run_simulation()
    ctx["viz"].plot_seir(res, IMAGES_DIR / "SEIR_model_result.png")
    peak_idx = int(np.argmax(res["I"]))
    lines = [f"beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, r={model.contact_rate}",
             f"R0 = {res['R0_basic']:.4f}",
             f"Peak infectious: {res['I'][peak_idx]:.2f} on day {peak_idx}",
             f"Final recovered: {res['R'][-1]:.2f}"]
    write_lines(PROCESSED_DATA_DIR / "seir_summary.txt", ["SEIR summary"] + lines)
    return lines


def run_data_stage(ctx: dict) -> List[str]:
    data_cfg = ctx["config"]["data"]
    processor = DataProcessor(population=data_cfg["population"],
                              incubation_days=data_cfg["incubation_days"])
    if not processor.load_raw_data(EXCEL_DATA_PATH):
        raise FileNotFoundError(f"cannot load real data from {EXCEL_DATA_PATH}")
    processor.column_mapper.write_log(REPORTS_DIR / "column_matching.log")
    processor.save_raw_csv(PROCESSED_DATA_DIR / "raw_data.csv")
    comp = processor.compute_compartments()
    processor.export_standard_files(PROCESSED_DATA_DIR)

    time = comp["day"].to_numpy(dtype=float)
    S_arr = comp["S"].to_numpy(dtype=float)
    E_arr = comp["E"].to_numpy(dtype=float)
    I_arr = comp["I"].to_numpy(dtype=float)
    R_arr = comp["R"].to_numpy(dtype=float)
    population = data_cfg["population"]

    estimator = ParameterEstimator(method=data_cfg["estimation_method"],
                                   max_iterations=data_cfg["max_iterations"])
    fits = {
        "SIR": estimator.fit_sir(time, I_arr, R_arr, population),
        "SEIR": estimator.fit_seir(time, E_arr, I_arr, R_arr, population),
    }
    write_lines(RESULTS_DIR / "parameter_estimation.txt", format_fit_report(fits))
    metrics = compare_models(time, I_arr, R_arr, fits, RESULTS_DIR / "model_comparison.txt")
    ctx["fits"] = fits

    lines = [f"Source: {processor.source_path}",
             f"Rows: {len(comp)}, columns (source): {processor.raw_source.shape[1]}",
             f"Column mapping accuracy: {processor.column_mapper.mapping_accuracy:.0%}"]
    lines += [f"Integrity: {issue}" for issue in processor.check_integrity()] or ["Integrity: no issues"]
    lines += [f"S(0)={S_arr[0]:.0f}, I(0)={I_arr[0]:.0f}, R(0)={R_arr[0]:.0f}, "
              f"S(end)={S_arr[-1]:.0f}, I(end)={I_arr[-1]:.0f}, R(end)={R_arr[-1]:.0f}"]
    for fit in fits.values():
        lines.append(f"{fit.model}: " + ", ".join(f"{k}={v.fitted_value:.5g}"
                                                  for k, v in fit.params.items())
                     + f", RMSE(I)={fit.rmse_I:.1f}")
    best = min(metrics, key=lambda m: m.mse)
    lines.append(f"Lowest-MSE prediction: {best.model} for {best.target}")
    ctx["real_data_metrics"] = metrics
    return lines


def _isolation_arrays(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
    return {"S": model.S, "I": model.I, "H": model.H,
            "ever_infected": model.N - model.S}


def run_isolation_stage(ctx: dict) -> List[str]:
    cfg = ctx["config"]["isolation"]
    with_iso = IsolationSEIRModel(cfg)
    with_iso.solve_ode()
    without = IsolationSEIRModel(no_isolation_config(cfg))
    without.solve_ode()
    ctx["viz"].plot_isolation_comparison(with_iso.time, _isolation_arrays(without),
                                         _isolation_arrays(with_iso),
                                         IMAGES_DIR / "isolation_comparison.png")
    peak_with = float(np.max(with_iso.I))
    peak_without = float(np.max(without.I))
    inf_with = float(with_iso.N - with_iso.S[-1])
    inf_without = float(without.N - without.S[-1])
    reduction = 100.0 * (peak_without - peak_with) / max(peak_without, 1e-12)
    return [f"Days simulated: {int(with_iso.duration_days)}",
            f"Peak infectious without isolation: {peak_without:.2f}",
            f"Peak infectious with isolation:    {peak_with:.2f}",
            f"Peak reduction: {reduction:.3f}%",
            f"Cumulative infections without isolation: {inf_without:.2f}",
            f"Cumulative infections with isolation:    {inf_with:.2f}",
            f"Peak hospitalised (with isolation): {float(np.max(with_iso.H)):.2f}"]


def run_spatial_stage(ctx: dict) -> List[str]:
    cfg = ctx["config"]["spatial"]
    model = SpatialBrownianModel(cfg)
    history = model.run_simulation()
    ctx["viz"].plot_spatial_timeseries(history, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frame_paths = ctx["viz"].save_spatial_frames(model.frames, cfg["grid_size"],
                                                 SPATIAL_FRAMES_DIR, stride=1)
    strategies = {
        "no isolation (v1=v2=0)": {"v1": 0.0, "v2": 0.0},
        "PRD strategy (v1=1/5, v2=1/3)": {},
        "strong isolation (v1=v2=0.5)": {"v1": 0.5, "v2": 0.5},
    }
    rows = analyze_spatial_isolation(cfg, strategies)
    lines = [f"Individuals: {model.num_individuals} on a {cfg['grid_size']}x{cfg['grid_size']} grid",
             f"Brownian sigma={cfg['sigma']}, threshold={cfg['distance_threshold']}, beta={cfg['beta']}",
             f"Animation frames saved: {len(frame_paths)} in {SPATIAL_FRAMES_DIR}",
             "Isolation strategy comparison:"]
    for row in rows:
        lines.append(f"  {row['strategy']}: peak infectious={row['peak_infectious']:.1f}, "
                     f"total infected={row['total_infected']:.1f}, "
                     f"peak isolated={row['peak_isolated']:.1f}")
    return lines


def run_evaluation_stage(ctx: dict) -> List[str]:
    cfg = ctx["config"]
    perturbation = cfg["sensitivity"]["perturbation"]
    df = run_sensitivity_analysis(cfg["seir"], perturbation,
                                  RESULTS_DIR / "sensitivity_analysis.csv",
                                  RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent = compare_latent_period(cfg["seir"], RESULTS_DIR / "latent_period_comparison.txt")
    off = latent["no latent infectiousness"]
    on = latent["latent infectiousness"]
    return [f"Sensitivity rows written: {len(df)}",
            f"Latent-period comparison: total infections {off['total_infected']:.1f} (no) vs "
            f"{on['total_infected']:.1f} (with)"]


def demo_stage(ctx: dict) -> List[str]:
    """Placeholder stage kept for symmetry; nothing extra to do."""
    return []


def _run(name: str, func: Callable[[dict], List[str]], ctx: dict,
         sections: List[Section]) -> bool:
    try:
        lines = func(ctx)
        logger.info("stage '%s' finished", name)
        sections.append((name, lines))
        return True
    except Exception as exc:  # noqa: BLE001 - keep the pipeline going
        logger.exception("stage '%s' failed", name)
        sections.append((name, [f"stage failed: {exc}"]))
        return False


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic models")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="model parameter JSON")
    parser.add_argument("--seed", type=int, default=42, help="random seed")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    try:
        config = load_model_config(args.config)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s: %s", args.config, exc)
        return 1

    np.random.seed(args.seed)
    ctx = {"config": config, "viz": Visualizer(dpi=150)}
    sections: List[Section] = []
    ok = True
    ok &= _run("1. SI model", run_si_stage, ctx, sections)
    ok &= _run("2. SIR model", run_sir_stage, ctx, sections)
    ok &= _run("3. SEIR model", run_seir_stage, ctx, sections)
    ok &= _run("4. Real data processing and parameter estimation", run_data_stage, ctx, sections)
    ok &= _run("5. Isolation SEIR model", run_isolation_stage, ctx, sections)
    ok &= _run("6. Spatial Brownian model", run_spatial_stage, ctx, sections)
    ok &= _run("7. Sensitivity and latent-period analysis", run_evaluation_stage, ctx, sections)

    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    print(f"Analysis summary written to {REPORTS_DIR / 'analysis_summary.txt'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
