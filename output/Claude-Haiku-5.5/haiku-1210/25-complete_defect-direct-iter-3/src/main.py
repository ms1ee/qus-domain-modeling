"""Main entry point: runs every model, estimation and analysis stage of the project.

Usage (from the project root):
    python src/main.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Callable

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel, set_random_seed  # noqa: E402
from parameter_estimation import fit_seir, fit_sir, write_parameter_report  # noqa: E402
from project_config import (  # noqa: E402
    DATA_DIR,
    FRAME_INTERVAL,
    FRAMES_DIR,
    HUBEI_POPULATION,
    IMAGES_DIR,
    ISOLATION_PARAMS,
    ISOLATION_STRATEGIES,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SEED,
    SEIR_PARAMS,
    SI_PARAMS,
    SIR_PARAMS,
    SPATIAL_PARAMS,
    ensure_output_dirs,
    save_json_config,
)
from report import write_analysis_summary  # noqa: E402
from validation import check_series_consistency  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frame,
)

logger = logging.getLogger("epidemic_project")

Context = dict[str, Any]


def stage_classic_models(ctx: Context) -> list[str]:
    """Run SI, SIR and SEIR models and save their figures and summaries."""
    lines: list[str] = []

    si_result = SIModel(SI_PARAMS).run_simulation()
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")
    lines.append(
        f"SI: final infected = {si_result['I'][-1]:.2f} after {len(si_result['I']) - 1} days"
    )

    sir_model = SIRModel(SIR_PARAMS)
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")
    lines.append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.4f}, "
        f"peak I = {np.max(sir_result['I']):.2f} on day {int(np.argmax(sir_result['I']))}"
    )

    seir_model = SEIRModel(SEIR_PARAMS)
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    peak_day = int(np.argmax(seir_result["I"]))
    lines.append(
        f"SEIR: R0 = {seir_result['R0_basic']:.4f}, peak I = {np.max(seir_result['I']):.2f} "
        f"on day {peak_day}, final R = {seir_result['R'][-1]:.2f}"
    )

    summary_path = DATA_DIR / "seir_summary.txt"
    summary_lines = [
        "SEIR model summary",
        f"N = {seir_model.N:.0f}",
        f"beta = {seir_model.beta}",
        f"sigma = {seir_model.sigma}",
        f"gamma = {seir_model.gamma}",
        f"R0 (beta/gamma) = {seir_result['R0_basic']:.6f}",
        f"peak infected = {np.max(seir_result['I']):.6f}",
        f"peak day = {peak_day}",
        f"final susceptible = {seir_result['S'][-1]:.6f}",
        f"final recovered = {seir_result['R'][-1]:.6f}",
    ]
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    for issue in check_series_consistency(
        {k: seir_result[k] for k in ("S", "E", "I", "R")}, population=seir_model.N
    ):
        lines.append(f"Consistency warning: {issue}")
    return lines


def stage_real_data(ctx: Context) -> list[str]:
    """Load the Excel data, compute S, E, I, R and save processed text files."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        raise RuntimeError(f"could not load raw data: {processor.last_error}")
    compartments = processor.compute_compartments(HUBEI_POPULATION)
    processor.save_processed(DATA_DIR)
    ctx["compartments"] = compartments
    ctx["population"] = HUBEI_POPULATION
    n_days = len(compartments["I"])
    lines = [
        f"Loaded {n_days} daily records from {RAW_DATA_PATH.name}",
        f"Processed series written to {DATA_DIR}",
        f"Peak active cases: {np.max(compartments['I']):.0f}",
    ]
    return lines


def stage_parameter_estimation(ctx: Context) -> list[str]:
    """Fit SIR and SEIR models to the real data and save the estimation report."""
    compartments = ctx.get("compartments")
    if compartments is None:
        raise RuntimeError("real data not available")
    population = ctx["population"]
    fits: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for name, func in (("SIR", fit_sir), ("SEIR", fit_seir)):
        try:
            fits[name] = func(compartments, population)
        except (RuntimeError, ValueError, FloatingPointError) as exc:
            logger.error("%s parameter estimation failed: %s", name, exc)
            errors.append(f"{name}: {exc}")
    if not fits:
        raise RuntimeError("; ".join(errors))
    ctx["fits"] = fits
    write_parameter_report(
        RESULTS_DIR / "parameter_estimation.txt", fits, population, len(compartments["I"])
    )
    plot_real_data_fit(
        compartments["I"],
        {name: fit["predicted"]["I"] for name, fit in fits.items()},
        IMAGES_DIR / "real_data_fit.png",
    )
    lines: list[str] = []
    for name, fit in fits.items():
        params = ", ".join(f"{k}={v:.5g}" for k, v in fit["parameters"].items())
        lines.append(f"{name}: {params}, R0={fit['derived']['R0']:.4f}")
        lines.append(
            f"{name} fit: RMSE(I)={fit['rmse']['I']:.4g}, RMSE(R)={fit['rmse']['R']:.4g}, "
            f"converged={fit['success']}"
        )
    for error in errors:
        lines.append(f"Estimation problem: {error}")
    return lines


def stage_isolation(ctx: Context) -> list[str]:
    """Compare the seven-state isolation SEIR model with and without isolation."""
    scenarios_config = {
        "no isolation (q=0)": {**ISOLATION_PARAMS, "q": 0.0},
        "PRD isolation (q=1e-6)": dict(ISOLATION_PARAMS),
        "strong isolation (q=0.01)": {**ISOLATION_PARAMS, "q": 0.01},
    }
    solved: dict[str, dict[str, np.ndarray]] = {}
    lines: list[str] = []
    for name, cfg in scenarios_config.items():
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        solved[name] = model.as_dict()
        peak = float(np.max(model.I))
        lines.append(
            f"{name}: peak I = {peak:.3f} on day {int(np.argmax(model.I))}, "
            f"final cumulative infections = {model.N - model.S[-1]:.3f}, "
            f"final H = {model.H[-1]:.3f}"
        )
    base_total = float(ISOLATION_PARAMS["N"] - solved["no isolation (q=0)"]["S"][-1])
    prd_total = float(ISOLATION_PARAMS["N"] - solved["PRD isolation (q=1e-6)"]["S"][-1])
    if base_total > 0:
        lines.append(
            f"Relative reduction in cumulative infections (PRD isolation): "
            f"{100.0 * (base_total - prd_total) / base_total:.4f}%"
        )
    plot_isolation_comparison(solved, ISOLATION_PARAMS["N"], IMAGES_DIR / "isolation_comparison.png")
    return lines


def _make_frame_callback(grid_size: float) -> Callable[[int, list[Any]], None]:
    def callback(day: int, individuals: list[Any]) -> None:
        if day % FRAME_INTERVAL == 0:
            save_spatial_frame(individuals, day, grid_size, FRAMES_DIR / f"frame_{day}.png")

    return callback


def stage_spatial(ctx: Context) -> list[str]:
    """Run the Brownian motion spatial model for each isolation strategy."""
    outputs: dict[str, dict[str, np.ndarray]] = {}
    lines: list[str] = []
    for name, (v1, v2) in ISOLATION_STRATEGIES.items():
        cfg = dict(SPATIAL_PARAMS)
        cfg["v1"] = v1
        cfg["v2"] = v2
        set_random_seed(SEED)
        model = SpatialBrownianModel(cfg)
        callback = _make_frame_callback(cfg["grid_size"]) if name == "prd_isolation" else None
        result = model.run_simulation(frame_callback=callback)
        outputs[name] = result
        peak_day = int(np.argmax(result["I"]))
        lines.append(
            f"{name} (v1={v1:.4f}, v2={v2:.4f}): peak I = {np.max(result['I']):.1f} on day {peak_day}, "
            f"final cumulative infections = {cfg['num_individuals'] - result['S'][-1]:.1f}, "
            f"max isolated = {np.max(result['isolated']):.0f}"
        )
    base_peak = float(np.max(outputs["no_isolation"]["I"]))
    for name in ("prd_isolation", "strong_isolation"):
        peak = float(np.max(outputs[name]["I"]))
        if base_peak > 0:
            lines.append(
                f"Peak inhibition by {name}: {100.0 * (base_peak - peak) / base_peak:.2f}%"
            )
    plot_spatial_timeseries(outputs, IMAGES_DIR / "spatial_brownian_timeseries.png")
    lines.append(f"Animation frames saved to {FRAMES_DIR}")
    return lines


def stage_evaluation(ctx: Context) -> list[str]:
    """Model comparison, sensitivity analysis and latent-period comparison."""
    fits = ctx.get("fits")
    compartments = ctx.get("compartments")
    if not fits or compartments is None:
        raise RuntimeError("fitted models are required for evaluation")
    lines: list[str] = []

    predictions = {name: fit["predicted"]["I"] for name, fit in fits.items()}
    table = compare_models(
        compartments["I"], predictions, RESULTS_DIR / "model_comparison.txt"
    )
    ctx["comparison"] = table
    best = min(table, key=lambda name: table[name]["MSE"])
    lines.append(f"Lowest-MSE model on active infections: {best}")
    for name, errors in table.items():
        lines.append(f"{name}: MSE={errors['MSE']:.4g}, MAE={errors['MAE']:.4g}")

    if "SEIR" in fits:
        base_config = fits["SEIR"]["config"]
        df = sensitivity_analysis(base_config)
        df.to_csv(RESULTS_DIR / "sensitivity_analysis.csv", index=False)
        write_sensitivity_summary(RESULTS_DIR / "sensitivity_analysis_summary.txt", df)
        lines.append(f"Sensitivity analysis rows: {len(df)}")
        rows = latent_period_comparison(
            base_config, (0.0, 0.5, 1.0), RESULTS_DIR / "latent_period_comparison.txt"
        )
        lines.append(
            f"Latent period comparison: peak I without incubation infectiousness = "
            f"{rows[0]['peak_infected']:.4g}, with full infectiousness = {rows[-1]['peak_infected']:.4g}"
        )
    else:
        lines.append("SEIR fit unavailable: sensitivity and latent-period analyses skipped")
    return lines


def _run_stage(
    title: str,
    func: Callable[[Context], list[str]],
    ctx: Context,
    sections: list[tuple[str, list[str]]],
    failures: list[str],
) -> None:
    """Run one stage, recording its output or the error without aborting the program."""
    try:
        body = func(ctx)
        sections.append((title, body))
        logger.info("stage '%s' completed", title)
    except Exception as exc:  # keep later stages running
        logger.exception("stage '%s' failed", title)
        failures.append(title)
        sections.append((title, [f"FAILED: {exc}"]))


def _save_run_configuration() -> None:
    """Record every parameter set used in this run as JSON."""
    config = {
        "SI": SI_PARAMS,
        "SIR": SIR_PARAMS,
        "SEIR": SEIR_PARAMS,
        "isolation": ISOLATION_PARAMS,
        "spatial": SPATIAL_PARAMS,
        "isolation_strategies": {k: list(v) for k, v in ISOLATION_STRATEGIES.items()},
        "population_hubei": HUBEI_POPULATION,
        "seed": SEED,
        "raw_data_path": str(RAW_DATA_PATH),
    }
    save_json_config(DATA_DIR.parent / "config" / "run_config.json", config)


def _model_conclusions(ctx: Context) -> list[str]:
    lines: list[str] = []
    fits = ctx.get("fits", {})
    for name, fit in fits.items():
        lines.append(
            f"{name} fit assessment: RMSE(I)={fit['rmse']['I']:.4g}, "
            f"R0={fit['derived']['R0']:.4f}, converged={fit['success']}"
        )
    comparison = ctx.get("comparison")
    if comparison:
        best = min(comparison, key=lambda name: comparison[name]["MSE"])
        lines.append(f"Best prediction accuracy (lowest MSE): {best}")
    if not lines:
        lines.append("No fitted models available for conclusions.")
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run the full project pipeline and return a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    del argv  # no command line options are currently defined
    ensure_output_dirs()
    set_random_seed(SEED)
    try:
        _save_run_configuration()
    except ValueError as exc:
        logger.error("could not save run configuration: %s", exc)

    ctx: Context = {}
    sections: list[tuple[str, list[str]]] = []
    failures: list[str] = []
    stages: list[tuple[str, Callable[[Context], list[str]]]] = [
        ("Classic infectious disease models", stage_classic_models),
        ("Real data preprocessing", stage_real_data),
        ("Parameter estimation", stage_parameter_estimation),
        ("Isolation SEIR model", stage_isolation),
        ("Spatial Brownian motion model", stage_spatial),
        ("Model evaluation and analysis", stage_evaluation),
    ]
    for title, func in stages:
        _run_stage(title, func, ctx, sections, failures)

    sections.append(("Model conclusions", _model_conclusions(ctx)))
    if failures:
        sections.append(("Failed stages", failures))
    try:
        write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    except ValueError as exc:
        logger.error("could not write analysis summary: %s", exc)
        return 1
    logger.info("pipeline finished with %d failed stage(s)", len(failures))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
