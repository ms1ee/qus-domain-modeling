"""Main entry point: runs every model, data analysis, evaluation and report generation.

Usage:  python src/main.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Callable, Dict, List, Tuple

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import config  # noqa: E402
from data_processing import DataProcessor, backup_raw_file  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_infectiousness,
    evaluate_model_predictions,
    run_sensitivity_analysis,
    run_spatial_comparison,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from reporting import write_analysis_summary, write_seir_summary  # noqa: E402
from validation import check_mass_conservation  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic")
Section = Tuple[str, List[str]]


def setup_logging() -> None:
    """Configure console logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def run_si_model(params: Dict) -> List[str]:
    """Run the SI model and plot SI_model_result.png."""
    model = SIModel(params["si"])
    result = model.run_simulation()
    plot_si_result(result, config.IMAGES_DIR / "SI_model_result.png")
    _, ok = check_mass_conservation(result, ("S", "I"), model.N)
    return [
        f"N={model.N}, beta={model.beta}, r={model.r}, days={model.days}",
        f"Final infected = {result['I'][-1]:.2f}; final susceptible = {result['S'][-1]:.2f}",
        f"Mass conservation check passed: {ok}",
    ]


def run_sir_model(params: Dict) -> List[str]:
    """Run the SIR model, plot SIR_model_result.png and report R0."""
    model = SIRModel(params["sir"])
    result = model.run_simulation()
    plot_sir_result(result, config.IMAGES_DIR / "SIR_model_result.png")
    _, ok = check_mass_conservation(result, ("S", "I", "R"), model.N)
    peak = int(np.argmax(result["I"]))
    return [
        f"beta={model.beta}, gamma={model.gamma}, days={model.days}",
        f"Basic reproduction number R0 = beta/gamma = {model.basic_reproduction_number:.4f}",
        f"Peak infected = {result['I'][peak]:.2f} on day {peak}",
        f"Mass conservation check passed: {ok}",
    ]


def run_sir_edge_cases(params: Dict) -> List[str]:
    """Exercise unusual SIR parameters and record how each is handled."""
    cases = [
        ("zero recovery rate (gamma=0)", {"gamma": 0.0}),
        ("negative transmission rate (beta=-0.05)", {"beta": -0.05}),
    ]
    lines: List[str] = []
    for label, overrides in cases:
        try:
            model = SIRModel(dict(params["sir"], **overrides))
            model.run_simulation()
            lines.append(
                f"{label}: completed, R0 = {model.basic_reproduction_number}"
            )
        except ValueError as exc:
            lines.append(f"{label}: rejected with ValueError ({exc})")
            logger.warning("SIR edge case %s rejected: %s", label, exc)
    return lines


def run_seir_model(params: Dict) -> List[str]:
    """Run the SEIR model, plot SEIR_model_result.png and write seir_summary.txt."""
    model = SEIRModel(params["seir"])
    result = model.run_simulation()
    plot_seir_result(result, config.IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(
        config.PROCESSED_DATA_DIR / "seir_summary.txt",
        {"N": model.N, "beta": model.beta, "sigma": model.sigma, "gamma": model.gamma,
         "r": model.r, "days": model.days},
        result,
    )
    _, ok = check_mass_conservation(result, ("S", "E", "I", "R"), model.N)
    return [
        f"N={model.N}, beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, r={model.r}",
        f"Simulated {model.days} days ({model.simulation_months} months)",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Mass conservation check passed: {ok}",
    ]


def run_real_data_analysis(params: Dict) -> List[str]:
    """Load the Hubei data, write standardized files, fit models and compare them."""
    raw_path = config.RAW_DATA_PATH
    if not raw_path.exists():
        return [f"Real data file not found at {raw_path}; real-data analysis skipped."]
    backup_raw_file(raw_path, config.BACKUP_DIR)
    processor = DataProcessor()
    population = float(params["data"]["population"])
    incubation = int(params["data"]["incubation_days"])
    if not processor.run_pipeline(raw_path, config.PROCESSED_DATA_DIR, population, incubation):
        return ["Real data could not be loaded or required fields are missing; analysis skipped."]
    observed = processor.get_observed_series()
    lines = [f"Source file: {raw_path}", f"Days of data: {len(observed['days'])}"]
    lines += [f"Column matching: {entry}" for entry in processor.match_log]

    est_cfg = params["estimation"]
    estimator = ParameterEstimator(
        est_cfg["method"], est_cfg["tolerance"], est_cfg["max_iterations"]
    )
    reports = estimator.fit_all(observed, population)
    write_estimation_report(
        config.RESULTS_DIR / "parameter_estimation.txt",
        reports, estimator, population, len(observed["days"]),
    )
    for name, report in reports.items():
        if report.parameters:
            params_text = ", ".join(
                f"{p.parameter_name}={p.fitted_value:.4g}" for p in report.parameters
            )
            lines.append(f"{name} fit: {params_text}; RMSE={report.rmse:.2f}")
        else:
            lines.append(f"{name} fit failed: {report.message}")

    plot_real_data_fit(
        observed["days"], observed["I"], observed["R"],
        {name: rep.predictions for name, rep in reports.items() if name in ("SIR", "SEIR")},
        config.IMAGES_DIR / "real_data_fit.png",
    )
    metrics = evaluate_model_predictions(observed, reports)
    write_model_comparison(config.RESULTS_DIR / "model_comparison.txt", metrics)
    for metric in metrics:
        lines.append(
            f"{metric.model_name} vs {metric.variable}: MSE={metric.mse:.4g}, MAE={metric.mae:.4g}"
        )
    return lines


def run_latent_period_analysis(params: Dict) -> List[str]:
    """Compare SEIR with and without infectiousness during the latent period."""
    comp = compare_latent_infectiousness(params["seir"])
    write_latent_comparison(config.RESULTS_DIR / "latent_period_comparison.txt", comp)
    return [
        f"Peak infected with latent infectiousness: {comp.peak_infected_with_latent:.2f}",
        f"Peak infected without latent infectiousness: {comp.peak_infected_without_latent:.2f}",
    ]


def run_isolation_analysis(params: Dict) -> List[str]:
    """Run the seven-state model with and without isolation and plot the comparison."""
    iso_cfg = dict(params["isolation"])
    model = IsolationSEIRModel(iso_cfg)
    model.solve_ode()
    baseline = IsolationSEIRModel(dict(iso_cfg, q=0.0))
    baseline.solve_ode()
    plot_isolation_comparison(
        baseline.states_as_dict(), model.states_as_dict(),
        config.IMAGES_DIR / "isolation_comparison.png",
    )
    base_peak = float(np.max(baseline.I + baseline.H))
    iso_peak = float(np.max(model.I + model.H))
    reduction = 100.0 * (1.0 - iso_peak / base_peak) if base_peak > 0 else float("nan")
    _, ok = check_mass_conservation(
        model.states_as_dict(), IsolationSEIRModel.STATE_ORDER, model.N
    )
    return [
        f"Days simulated: {model.days}, q = {model.q}",
        f"Peak infectious (I+H) without isolation: {base_peak:.2f}",
        f"Peak infectious (I+H) with isolation: {iso_peak:.2f}",
        f"Reduction of peak infectious load: {reduction:.2f}%",
        f"Final recovered without / with isolation: {baseline.R[-1]:.2f} / {model.R[-1]:.2f}",
        f"Mass conservation check passed: {ok}",
    ]


def run_spatial_analysis(params: Dict) -> List[str]:
    """Run the spatial Brownian model, write frames, time series and isolation analysis."""
    spatial_cfg = dict(params["spatial"])
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation()
    save_spatial_frames(result["snapshots"], model.grid_size, config.FRAMES_DIR)
    comparison = run_spatial_comparison(spatial_cfg, repeats=2)
    series = {
        name: data["first_result"] for name, data in comparison.items()
        if data["first_result"] is not None
    }
    plot_spatial_timeseries(
        result, config.IMAGES_DIR / "spatial_brownian_timeseries.png", comparison=series
    )
    lines = [
        f"Individuals={model.num_individuals}, grid={model.grid_size}x{model.grid_size}, "
        f"sigma={model.sigma}, beta={model.beta}, days={model.days}",
        "Isolation inhibition (mean over repeats):",
    ]
    for name, data in comparison.items():
        lines.append(
            f"  {name}: peak infectious={data['peak_infected_mean']:.1f} "
            f"(day {data['peak_day_mean']:.1f}), ever infected={data['ever_infected_mean']:.1f}, "
            f"peak isolated={data['peak_isolated_mean']:.1f}"
        )
    return lines


def run_sensitivity(params: Dict) -> List[str]:
    """Run the SEIR sensitivity analysis and write CSV plus summary."""
    sens = params["sensitivity"]
    rows = run_sensitivity_analysis(params["seir"], sens["parameters"], sens["variations"])
    write_sensitivity_outputs(
        rows,
        config.RESULTS_DIR / "sensitivity_analysis.csv",
        config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    return [f"Evaluated {len(rows)} configurations (including baseline)"]


def _run_step(name: str, func: Callable[[], List[str]], sections: List[Section]) -> None:
    """Run one analysis step; errors are logged and recorded instead of aborting."""
    logger.info("Starting: %s", name)
    try:
        lines = func()
    except Exception as exc:  # keep the remaining analyses running
        logger.error("%s failed: %s", name, exc)
        lines = [f"ERROR: {exc}"]
    sections.append((name, lines))


def main() -> int:
    """Run the complete program and write all outputs."""
    setup_logging()
    config.ensure_output_directories()
    config.write_default_parameters()
    params = config.load_parameters()
    sections: List[Section] = []

    _run_step("1. SI model", lambda: run_si_model(params), sections)
    _run_step("2. SIR model", lambda: run_sir_model(params), sections)
    _run_step("2b. SIR edge-case handling", lambda: run_sir_edge_cases(params), sections)
    _run_step("3. SEIR model", lambda: run_seir_model(params), sections)
    _run_step("4. Real data modelling and parameter estimation",
              lambda: run_real_data_analysis(params), sections)
    _run_step("5. Latent-period infectiousness comparison",
              lambda: run_latent_period_analysis(params), sections)
    _run_step("6. Isolation SEIR model", lambda: run_isolation_analysis(params), sections)
    _run_step("7. Spatial Brownian model", lambda: run_spatial_analysis(params), sections)
    _run_step("8. Sensitivity analysis", lambda: run_sensitivity(params), sections)

    report_path = config.REPORTS_DIR / "analysis_summary.txt"
    write_analysis_summary(report_path, sections, title="Infectious disease model analysis summary")
    logger.info("Analysis summary written to %s", report_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
