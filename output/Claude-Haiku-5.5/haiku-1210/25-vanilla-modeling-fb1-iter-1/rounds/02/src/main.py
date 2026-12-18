"""Main entry point: runs every model, the real-data pipeline and the evaluation modules.

Usage:  python src/main.py
Outputs are written under output/ (images, data, results, reports).
"""

from __future__ import annotations

import logging
import os
import sys
import time
from typing import Callable, Dict, List, Tuple

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

import visualization as viz  # noqa: E402
from analysis import (  # noqa: E402
    compare_latent_infectiousness,
    compare_models,
    run_sensitivity_analysis,
    summarize_sensitivity,
    write_analysis_summary,
    write_lines,
)
from config import DEFAULT_CONFIG, build_paths, ensure_directories, load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel, no_isolation_config  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402

PROJECT_ROOT = os.path.abspath(os.path.join(_SRC_DIR, os.pardir))
LOGGER = logging.getLogger("epidemic")

INVALID_SIR_CASES = [
    ("gamma = 0 (division by zero)", {"gamma": 0.0}),
    ("negative transmission rate", {"beta": -0.05}),
    ("invalid time step", {"dt": 0.0}),
    ("abnormal initial condition", {"S0": 5000}),
    ("abnormal population", {"N": 0}),
]

Context = Dict[str, object]


def run_si_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    result = SIModel(cfg["si"]).run_simulation()
    image = viz.plot_si(result, os.path.join(paths["images"], SIModel.OUTPUT_IMAGE))
    ctx["report"].append(("SI model", [
        f"Simulated days: {cfg['si']['days']}",
        f"Final susceptible S = {result['S'][-1]:.2f}, final infectious I = {result['I'][-1]:.2f}",
        f"Image: {image}",
    ]))


def run_sir_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    validation_lines = []
    for label, override in INVALID_SIR_CASES:
        bad_config = dict(cfg["sir"])
        bad_config.update(override)
        try:
            SIRModel(bad_config)
            validation_lines.append(f"{label}: NOT detected")
        except ValueError as exc:
            validation_lines.append(f"{label}: rejected -> {exc}")
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    image = viz.plot_sir(result, os.path.join(paths["images"], SIRModel.OUTPUT_IMAGE))
    ctx["report"].append(("SIR model", [
        f"Basic reproduction number R0 = beta/gamma = {model.basic_reproduction_number:.4f}",
        f"Peak infectious I = {result['I'].max():.2f} at day {int(np.argmax(result['I']))}",
        f"Image: {image}",
        "Parameter validation checks:",
    ] + ["  " + line for line in validation_lines]))


def write_seir_summary(result: Dict, population: float, path: str) -> str:
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    total = result["S"] + result["E"] + result["I"] + result["R"]
    lines = [
        "SEIR model summary",
        f"Basic reproduction number R0 = beta*r/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious I = {infectious[peak_index]:.2f} at day {result['time'][peak_index]:g}",
        f"Final susceptible S = {result['S'][-1]:.2f}",
        f"Final recovered R = {result['R'][-1]:.2f}",
        f"Maximum population conservation error = {np.max(np.abs(total - population)):.3e}",
    ]
    return write_lines(path, lines)


def run_seir_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    image = viz.plot_seir(result, os.path.join(paths["images"], SEIRModel.OUTPUT_IMAGE))
    summary = write_seir_summary(result, model.N, os.path.join(paths["data"], "seir_summary.txt"))
    ctx["report"].append(("SEIR model", [
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious I = {result['I'].max():.2f}",
        f"Image: {image}",
        f"Summary: {summary}",
    ]))


def run_real_data_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    est_cfg = cfg["estimation"]
    population = float(est_cfg["population"])
    processor = DataProcessor(population=population)
    if not processor.load_raw_data(paths["raw_data"]):
        ctx["report"].append(("Real data modeling and verification", [
            "Real data could not be loaded; this section was skipped.",
            f"Expected file: {paths['raw_data']}",
        ] + ["log: " + message for message in processor.matching_logs]))
        return

    states = processor.compute_daily_states()
    processor.save_state_files(paths["data"])
    observed_i = states["I"].to_numpy(dtype=float)
    observed_r = states["R"].to_numpy(dtype=float)

    estimator = ParameterEstimator(est_cfg["algorithm"], est_cfg["convergence_tolerance"])
    results = []
    for model_name in ("SI", "SIR", "SEIR"):
        try:
            results.append(estimator.fit(model_name, observed_i, observed_r, population))
        except (ValueError, RuntimeError) as exc:
            LOGGER.error("estimation for %s failed: %s", model_name, exc)

    estimation_path = os.path.join(paths["results"], "parameter_estimation.txt")
    write_estimation_report(results, estimation_path, est_cfg["algorithm"], population)
    errors = compare_models(observed_i, results, os.path.join(paths["results"], "model_comparison.txt"))

    best = min(errors, key=lambda e: e.mse) if errors else None
    lines = [
        f"Column mapping accuracy: {processor.column_matcher.achieved_accuracy:.0%}",
    ]
    lines += [f"  {m.source_column_name} -> {m.standard_field} (score {m.match_score})"
              for m in processor.column_mappings]
    for result in results:
        gamma_text = "" if result.fitted_gamma is None else f", gamma = {result.fitted_gamma:.4g}"
        sigma_text = "" if result.fitted_sigma is None else f", sigma = {result.fitted_sigma:.4g}"
        lines.append(f"{result.model_name}: beta = {result.fitted_beta:.4g}{gamma_text}{sigma_text}; "
                     f"MSE = {result.mse:.4g}, MAE = {result.mae:.4g}, converged = {result.converged}")
    if best is not None:
        lines.append(f"Best model by prediction MSE: {best.model_name}")
    lines.append(f"Estimation report: {estimation_path}")
    ctx["report"].append(("Real data modeling, parameter estimation and model comparison", lines))
    ctx["observed_I"] = observed_i
    ctx["estimation_results"] = results


def _isolation_dict(model: IsolationSEIRModel) -> Dict:
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}


def run_isolation_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    base = cfg["isolation_seir"]
    with_model = IsolationSEIRModel(base)
    with_model.solve_ode()
    without_model = IsolationSEIRModel(no_isolation_config(base))
    without_model.solve_ode()
    image = viz.plot_isolation_comparison(_isolation_dict(with_model), _isolation_dict(without_model),
                                          os.path.join(paths["images"], IsolationSEIRModel.OUTPUT_IMAGE))
    peak_with = float(with_model.I.max())
    peak_without = float(without_model.I.max())
    reduction = 100.0 * (peak_without - peak_with) / peak_without if peak_without > 0 else 0.0
    ctx["report"].append(("Isolation SEIR model (7 states)", [
        f"State transitions implemented: {with_model.state_transition_count}",
        f"Peak infectious with isolation = {peak_with:.2f}, without = {peak_without:.2f}",
        f"Peak reduction due to isolation = {reduction:.2f}%",
        f"Final recovered with isolation = {with_model.R[-1]:.2f}, without = {without_model.R[-1]:.2f}",
        f"Image: {image}",
    ]))


def run_spatial_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    base = cfg["spatial"]
    with_model = SpatialBrownianModel(base)
    res_with = with_model.run_simulation()
    no_iso_cfg = dict(base)
    no_iso_cfg.update({"v1": 0.0, "v2": 0.0})
    res_without = SpatialBrownianModel(no_iso_cfg).run_simulation()

    image = viz.plot_spatial_timeseries(res_with, os.path.join(paths["images"],
                                                               SpatialBrownianModel.OUTPUT_IMAGE))
    frames = viz.save_spatial_frames(res_with["snapshots"], base["grid_size"], paths["spatial_frames"])
    peak_with = float(res_with["I"].max())
    peak_without = float(res_without["I"].max())
    inhibition = 100.0 * (peak_without - peak_with) / peak_without if peak_without > 0 else 0.0
    ctx["report"].append(("Brownian motion spatial transmission", [
        f"Individuals: {base['num_individuals']}, grid: {base['grid_size']}x{base['grid_size']}",
        f"Peak infectious with isolation = {peak_with:.1f}, without = {peak_without:.1f}",
        f"Inhibition of peak by isolation = {inhibition:.2f}%",
        f"Final recovered with isolation = {res_with['R'][-1]:.1f}, "
        f"without = {res_without['R'][-1]:.1f}",
        f"Mean isolated individuals (with isolation) = {res_with['isolated'].mean():.1f}",
        f"Time series image: {image}",
        f"Animation frames written: {len(frames)} in {paths['spatial_frames']}",
    ]))


def run_sensitivity_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    perturbations = tuple(cfg["sensitivity"]["perturbations"])
    csv_path = os.path.join(paths["results"], "sensitivity_analysis.csv")
    table = run_sensitivity_analysis(cfg["seir"], csv_path, perturbations)
    summary_lines = summarize_sensitivity(
        table, os.path.join(paths["results"], "sensitivity_analysis_summary.txt"))
    ctx["report"].append(("Sensitivity analysis", summary_lines + [f"Data: {csv_path}"]))


def run_latent_stage(cfg: Dict, paths: Dict, ctx: Context) -> None:
    comparison = compare_latent_infectiousness(
        cfg["seir"], os.path.join(paths["results"], "latent_period_comparison.txt"))
    ctx["report"].append(("Latent-period infectiousness comparison", [
        f"Peak infected with latent infectiousness = {comparison.peak_infected_with:.2f}",
        f"Peak infected without latent infectiousness = {comparison.peak_infected_without:.2f}",
        f"Output: {comparison.output_path}",
    ]))


def run_stage(title: str, stage: Callable[[Dict, Dict, Context], None],
              cfg: Dict, paths: Dict, ctx: Context) -> None:
    """Run one stage; failures are recorded in the report and do not stop the program."""
    start = time.perf_counter()
    try:
        stage(cfg, paths, ctx)
    except Exception as exc:  # keep running the remaining stages
        LOGGER.exception("stage '%s' failed", title)
        ctx["report"].append((title, [f"FAILED: {exc}"]))
    LOGGER.info("stage '%s' finished in %.2f s", title, time.perf_counter() - start)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = build_paths(PROJECT_ROOT)
    ensure_directories(paths)
    if not os.path.isfile(paths["config"]):
        save_config(DEFAULT_CONFIG, paths["config"])
    try:
        cfg = load_config(paths["config"])
    except ValueError as exc:
        LOGGER.error("%s; falling back to default parameters", exc)
        cfg = load_config(None)

    ctx: Context = {"report": []}
    stages: List[Tuple[str, Callable]] = [
        ("SI model", run_si_stage),
        ("SIR model", run_sir_stage),
        ("SEIR model", run_seir_stage),
        ("Real data modeling and verification", run_real_data_stage),
        ("Isolation SEIR model", run_isolation_stage),
        ("Brownian motion spatial transmission", run_spatial_stage),
        ("Sensitivity analysis", run_sensitivity_stage),
        ("Latent-period infectiousness comparison", run_latent_stage),
    ]
    for title, stage in stages:
        run_stage(title, stage, cfg, paths, ctx)

    summary_path = os.path.join(paths["reports"], "analysis_summary.txt")
    write_analysis_summary(summary_path, ctx["report"])
    LOGGER.info("analysis summary written to %s", summary_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
