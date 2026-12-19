"""Main entry point: runs every model, the real-data analysis and the reports.

Usage (from the project root):
    python src/main.py [--data data/epidemic_data.xlsx] [--output output] [--seed 42]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
import traceback
from pathlib import Path
from typing import Callable, Dict, List

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import ProjectPaths, ensure_directories, save_json, write_lines  # noqa: E402
from data_processing import DEFAULT_POPULATION, DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    LatentPeriodComparison,
    ModelEvaluator,
    SensitivityAnalyzer,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel, set_random_seed  # noqa: E402
from parameter_estimation import (  # noqa: E402
    ALGORITHMS,
    ParameterEstimator,
    write_estimation_report,
)
from validation import check_result_consistency  # noqa: E402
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

SIR_EDGE_CASES = [
    ("gamma = 0 (recovery disabled)", {"gamma": 0.0}),
    ("negative beta", {"beta": -0.05}),
    ("negative gamma", {"gamma": -0.1}),
    ("zero population", {"N": 0}),
    ("zero time horizon", {"days": 0}),
    ("negative initial infected", {"I0": -1}),
    ("initial conditions exceed population", {"I0": 20000}),
    ("non-positive time step", {"dt": 0.0}),
    ("out-of-range beta", {"beta": 50.0}),
]


def add_section(ctx: dict, title: str, lines: List[str]) -> None:
    """Append report lines under a section title."""
    ctx["sections"].setdefault(title, []).extend(lines)


def report_consistency(label: str, result: dict, population: float, ctx: dict) -> None:
    """Run result consistency checks and record any issues."""
    issues = check_result_consistency(result, population)
    for issue in issues:
        logger.warning("%s consistency: %s", label, issue)
        ctx["consistency_issues"].append(f"{label}: {issue}")
    if not issues:
        logger.info("%s result passed consistency checks", label)


def demonstrate_sir_edge_cases() -> List[str]:
    """Run the SIR model on invalid and edge-case configurations and report outcomes."""
    lines = ["SIR parameter validation and edge cases:"]
    for description, overrides in SIR_EDGE_CASES:
        try:
            model = SIRModel(overrides)
            model.run_simulation()
            warn = "; ".join(model.validation_warnings) or "none"
            lines.append(f"  {description}: accepted, R0={model.basic_reproduction_number}, "
                         f"warnings: {warn}")
        except ValueError as exc:
            lines.append(f"  {description}: rejected -> {exc}")
    return lines


def default_configurations() -> dict:
    """All default parameter sets, written to the configuration JSON file."""
    return {
        "SI": dict(SIModel.DEFAULTS),
        "SIR": dict(SIRModel.DEFAULTS),
        "SEIR": dict(SEIRModel.DEFAULTS),
        "IsolationSEIR": dict(IsolationSEIRModel.DEFAULTS),
        "SpatialBrownianSEIR": dict(SpatialBrownianModel.DEFAULTS),
        "data": {"population": DEFAULT_POPULATION, "incubation_days": 5,
                 "algorithms": list(ALGORITHMS)},
        "sensitivity": {"parameter_variation_range": 0.2},
    }


def step_si(paths: ProjectPaths, ctx: dict) -> None:
    model = SIModel()
    result = model.run_simulation()
    report_consistency("SI", result, model.N, ctx)
    plot_si(result, paths.images / "SI_model_result.png")
    add_section(ctx, "Classic models", [
        f"SI: {model.days} days, final S={result['S'][-1]:.1f}, final I={result['I'][-1]:.1f}"])


def step_sir(paths: ProjectPaths, ctx: dict) -> None:
    model = SIRModel()
    result = model.run_simulation()
    report_consistency("SIR", result, model.N, ctx)
    plot_sir(result, paths.images / "SIR_model_result.png")
    add_section(ctx, "Classic models", [
        f"SIR: R0 = beta/gamma = {model.basic_reproduction_number:.3f}, "
        f"peak I = {result['I'].max():.1f} on day {int(np.argmax(result['I']))}, "
        f"final R = {result['R'][-1]:.1f}"])
    add_section(ctx, "Parameter validation", demonstrate_sir_edge_cases())


def step_seir(paths: ProjectPaths, ctx: dict) -> None:
    model = SEIRModel()
    result = model.run_simulation()
    report_consistency("SEIR", result, model.N, ctx)
    plot_seir(result, paths.images / "SEIR_model_result.png")
    summary = [
        "SEIR model summary",
        f"N = {model.N:.0f}, days = {model.days}",
        f"R0 (beta*r/gamma) = {result['R0_basic']:.4f}",
        f"peak infectious = {result['I'].max():.2f} on day {int(np.argmax(result['I']))}",
        f"final recovered = {result['R'][-1]:.2f}",
    ]
    write_lines(paths.data / "seir_summary.txt", summary)
    add_section(ctx, "Classic models", [summary[3], summary[2]])


def step_real_data(paths: ProjectPaths, ctx: dict) -> None:
    processor = DataProcessor(population=ctx["population"])
    if not processor.load_raw_data(str(paths.data_file)):
        message = f"real data not available ({paths.data_file}); skipped data fitting"
        logger.warning(message)
        add_section(ctx, "Real data", [message] + processor.integrity_messages)
        return
    processor.save_raw_csv(paths.raw_csv)
    write_lines(paths.data / "column_matching_log.txt", processor.matching_log_lines())
    compartments = processor.compute_compartments()
    processor.write_compartment_files(paths.data)
    S = compartments["S"].to_numpy(float)
    E = compartments["E"].to_numpy(float)
    I = compartments["I"].to_numpy(float)
    R = compartments["R"].to_numpy(float)
    N = processor.population

    fits = []
    for algorithm in ALGORITHMS:
        estimator = ParameterEstimator(algorithm, 1e-8)
        fits.append(estimator.fit_sir(S, I, R, N))
        fits.append(estimator.fit_seir(S, E, I, R, N))
    notes = [f"Data: {len(I)} days, population N={N:.0f}",
             f"Column mapping accuracy: {processor.matcher.matching_accuracy:.0%}"]
    write_estimation_report(fits, paths.results / "parameter_estimation.txt", notes)

    def best(name: str):
        candidates = [f for f in fits if f.model_name == name and np.isfinite(f.error)]
        return min(candidates, key=lambda f: f.error) if candidates else None

    best_sir, best_seir = best("SIR"), best("SEIR")
    observed = np.column_stack([I, R])
    predictions = {}
    if best_sir:
        predictions["SIR (best fit)"] = np.column_stack([best_sir.predicted_I, best_sir.predicted_R])
    if best_seir:
        predictions["SEIR (best fit)"] = np.column_stack([best_seir.predicted_I, best_seir.predicted_R])
    predictions["Mean baseline"] = np.tile(observed.mean(axis=0), (len(I), 1))
    evaluator = ModelEvaluator()
    evaluator.evaluate(observed, predictions)
    evaluator.write_report(paths.results / "model_comparison.txt", len(I), notes)

    if best_seir:
        plot_real_data_fit(None, I, best_seir.predicted_I, R, best_seir.predicted_R,
                           paths.images / "real_data_fit.png")

    lines = []
    for fit in (best_sir, best_seir):
        if fit is None:
            continue
        params = ", ".join(f"{k}={v:.5f}" for k, v in fit.fitted_parameters.items())
        lines.append(f"{fit.model_name} best fit ({fit.algorithm}): {params}; "
                     f"relative RMSE={fit.relative_error:.2%}, converged={fit.converged}")
    add_section(ctx, "Parameter estimation results", lines)
    add_section(ctx, "Model fit assessment", [
        "Fit quality is measured by the relative RMSE of infectious and recovered counts."])
    add_section(ctx, "Prediction accuracy analysis", [
        f"{e.model_name}: MSE={e.mse:.4g}, MAE={e.mae:.4g}" for e in evaluator.errors])
    best_pred = evaluator.best_model()
    if best_pred:
        add_section(ctx, "Model comparison conclusions", [
            f"Lowest MSE among compared models: {best_pred.model_name}"])
    ctx["real"] = {"best_sir": best_sir, "best_seir": best_seir}


def step_isolation(paths: ProjectPaths, ctx: dict) -> None:
    model = IsolationSEIRModel()
    model.solve_ode()
    baseline = IsolationSEIRModel(IsolationSEIRModel.without_isolation())
    baseline.solve_ode()
    result = {"S": model.S, "E": model.E, "I": model.I, "R": model.R,
              "Sq": model.Sq, "Eq": model.Eq, "H": model.H}
    report_consistency("IsolationSEIR", result, model.N, ctx)
    plot_isolation_comparison(
        {"time": baseline.time, "I": baseline.I, "E": baseline.E, "H": baseline.H},
        {"time": model.time, "I": model.I, "E": model.E, "H": model.H},
        paths.images / "isolation_comparison.png")
    reduction = 1.0 - model.I.max() / max(baseline.I.max(), 1e-12)
    add_section(ctx, "Isolation and spatial results", [
        f"Isolation model: peak I without isolation={baseline.I.max():.0f}, "
        f"with isolation={model.I.max():.0f} (reduction {reduction:.1%})",
        f"Final cumulative recovered: without={baseline.R[-1]:.0f}, with={model.R[-1]:.0f}"])


def step_spatial(paths: ProjectPaths, ctx: dict) -> None:
    base = dict(SpatialBrownianModel.DEFAULTS)
    seed = ctx["seed"]
    with_iso = SpatialBrownianModel(dict(base, isolation_enabled=True, seed=seed))
    res_iso = with_iso.run_simulation(snapshot_interval=10)
    without_iso = SpatialBrownianModel(dict(base, isolation_enabled=False, seed=seed))
    res_free = without_iso.run_simulation()
    plot_spatial_timeseries(res_iso, paths.images / "spatial_brownian_timeseries.png",
                            baseline=res_free)
    frames = save_spatial_frames(res_iso["snapshots"], paths.frames, base["grid_size"])
    peak_iso = float(res_iso["I"].max())
    peak_free = float(res_free["I"].max())
    total_iso = float(res_iso["R"][-1])
    total_free = float(res_free["R"][-1])
    add_section(ctx, "Isolation and spatial results", [
        f"Spatial model: peak infectious with isolation={peak_iso:.0f}, "
        f"without={peak_free:.0f}",
        f"Recovered at end with isolation={total_iso:.0f}, without={total_free:.0f}",
        f"Animation frames written: {len(frames)}"])
    ctx["spatial"] = {"peak_iso": peak_iso, "peak_free": peak_free}


def step_sensitivity(paths: ProjectPaths, ctx: dict) -> None:
    analyzer = SensitivityAnalyzer(parameter_variation_range=0.2)
    analyzer.run()
    analyzer.write_csv(paths.results / "sensitivity_analysis.csv")
    analyzer.write_summary(paths.results / "sensitivity_analysis_summary.txt")
    lines = [f"{name}: final-size elasticity {vals['final_size']:.3f}"
             for name, vals in analyzer.elasticities().items()]
    add_section(ctx, "Sensitivity analysis results", lines)


def step_latent(paths: ProjectPaths, ctx: dict) -> None:
    comparison = LatentPeriodComparison()
    comparison.run()
    comparison.write(paths.results / "latent_period_comparison.txt")
    add_section(ctx, "Latent period comparison", [comparison.comparison_summary])


def write_report(paths: ProjectPaths, ctx: dict) -> None:
    """Assemble output/reports/analysis_summary.txt."""
    lines = ["Analysis summary", "=" * 40, ""]
    for title, body in ctx["sections"].items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    lines.append("Run status")
    lines.append("-" * 10)
    lines.append(f"Consistency issues: {len(ctx['consistency_issues'])}")
    lines.extend(ctx["consistency_issues"])
    lines.append(f"Failed steps: {len(ctx['failures'])}")
    lines.extend(ctx["failures"])
    write_lines(paths.reports / "analysis_summary.txt", lines)


def run_step(name: str, func: Callable, paths: ProjectPaths, ctx: dict) -> None:
    """Run one pipeline step; failures are logged and do not stop the others."""
    logger.info("=== %s ===", name)
    started = time.time()
    try:
        func(paths, ctx)
        logger.info("%s finished in %.2f s", name, time.time() - started)
    except Exception as exc:  # keep going so one failure does not abort the run
        logger.error("%s failed: %s", name, exc)
        logger.debug(traceback.format_exc())
        ctx["failures"].append(f"{name}: {exc}")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Epidemic model suite")
    parser.add_argument("--data", default=None, help="path to epidemic_data.xlsx")
    parser.add_argument("--output", default=None, help="output directory")
    parser.add_argument("--seed", type=int, default=42, help="random seed")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    paths = ProjectPaths(output_dir=args.output, data_file=args.data)
    ensure_directories(paths)
    save_json(paths.config_file, default_configurations())
    set_random_seed(args.seed)

    ctx = {
        "seed": args.seed,
        "population": DEFAULT_POPULATION,
        "sections": {},
        "consistency_issues": [],
        "failures": [],
        "real": None,
    }
    steps = [
        ("SI model", step_si),
        ("SIR model", step_sir),
        ("SEIR model", step_seir),
        ("Real data modelling", step_real_data),
        ("Isolation SEIR model", step_isolation),
        ("Spatial Brownian model", step_spatial),
        ("Sensitivity analysis", step_sensitivity),
        ("Latent period comparison", step_latent),
    ]
    for name, func in steps:
        run_step(name, func, paths, ctx)
    write_report(paths, ctx)
    logger.info("Done. Outputs written to %s", paths.output)
    return 0 if not ctx["failures"] else 1


if __name__ == "__main__":
    sys.exit(main())
