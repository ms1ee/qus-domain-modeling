"""Program entry point.

Runs the classic SI/SIR/SEIR models, the parameter validation demonstration, the real-data
pipeline (column matching, compartments, parameter estimation, prediction comparison),
the isolation SEIR model, the spatial Brownian model, sensitivity and latent-period
analyses, and writes the analysis report.

Run from the project root with:  python src/main.py
Outputs are written under output/ (images, data, results, reports).
"""

import os
import sys
import time

import numpy as np

import visualization as viz
import model_evaluation as evaluation
from config import (CONFIG_FILE, FRAME_DIR, HUBEI_POPULATION, IMAGE_DIR, PROCESSED_DATA_DIR,
                    RAW_DATA_FILE, REPORT_DIR, RESULT_DIR, ensure_output_directories,
                    load_config_json, resolve_parameters, save_config_json)
from data_processing import DataProcessor
from io_utils import write_lines
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator

RUNTIME_LIMIT_SECONDS = 30.0


def stage_classic_models(ctx, overrides):
    """Run SI, SIR and SEIR models and save their figures."""
    lines = []
    si_result = SIModel(resolve_parameters("SI", overrides)).run_simulation()
    viz.plot_si_model(si_result, os.path.join(IMAGE_DIR, "SI_model_result.png"))
    lines.append(f"SI: final infectious I = {si_result['I'][-1]:.1f}, "
                 f"peak I = {si_result['I'].max():.1f}")

    sir_model = SIRModel(resolve_parameters("SIR", overrides))
    sir_result = sir_model.run_simulation()
    viz.plot_sir_model(sir_result, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.calculate_R0():.3f}, "
                 f"peak I = {sir_result['I'].max():.1f}, final R = {sir_result['R'][-1]:.1f}")

    seir_model = SEIRModel(resolve_parameters("SEIR", overrides))
    seir_result = seir_model.run_simulation()
    viz.plot_seir_model(seir_result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.3f}, "
                 f"peak I = {seir_result['I'].max():.1f}, final R = {seir_result['R'][-1]:.1f}")
    ctx["seir_peak"] = float(seir_result["I"].max())
    return lines


def stage_validation_demo():
    """Show the parameter anomaly detection with several invalid SIR configurations."""
    cases = [
        ("negative beta", {"beta": -0.05}),
        ("gamma = 0 (division by zero)", {"gamma": 0.0}),
        ("out-of-range gamma", {"gamma": 50.0}),
        ("inconsistent initial conditions", {"S0": 9000}),
        ("I0 larger than N", {"I0": 20000, "S0": 0}),
        ("non-positive population", {"N": 0, "S0": 0, "I0": 0}),
        ("non-positive simulation length", {"days": 0}),
        ("invalid time step", {"dt": 2.0}),
    ]
    lines = []
    for label, override in cases:
        try:
            SIRModel(override)
            lines.append(f"{label}: accepted (unexpected)")
        except ValueError as exc:
            lines.append(f"{label}: rejected -> {exc}")
    return lines


def stage_isolation(ctx, overrides):
    """Run the isolation SEIR model with and without isolation measures."""
    params = resolve_parameters("IsolationSEIR", overrides)
    with_model = IsolationSEIRModel(params)
    with_model.solve_ode()
    without_model = IsolationSEIRModel(dict(params, q=0.0, lambda_val=0.0))
    without_model.solve_ode()
    viz.plot_isolation_comparison(with_model, without_model,
                                  os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    cum_with = float(with_model.N - with_model.S[-1] - with_model.Sq[-1])
    cum_without = float(without_model.N - without_model.S[-1])
    return [
        f"peak infectious with isolation:    {with_model.I.max():.1f}",
        f"peak infectious without isolation: {without_model.I.max():.1f}",
        f"cumulative infections with isolation:    {cum_with:.1f}",
        f"cumulative infections without isolation: {cum_without:.1f}",
        f"reduction of cumulative infections: {100.0 * (1 - cum_with / cum_without):.2f}%"
        if cum_without > 0 else "reduction of cumulative infections: n/a",
    ]


def stage_spatial(ctx, overrides):
    """Run the spatial Brownian model, save time series and animation frames, compare isolation."""
    params = resolve_parameters("SpatialBrownian", overrides)
    comparison = evaluation.compare_spatial_isolation(params)
    result = comparison["with_result"]
    viz.plot_spatial_timeseries(result, os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))
    frames = viz.save_spatial_frames(result["snapshots"], FRAME_DIR, params["grid_size"],
                                     interval=params.get("frame_interval", 5))
    ctx["spatial_frames"] = len(frames)
    with_metrics = comparison["with_isolation"]
    without_metrics = comparison["without_isolation"]
    return [
        f"frames written: {len(frames)} to {FRAME_DIR}",
        f"with isolation: peak I = {with_metrics['peak_infected']:.1f} "
        f"(day {with_metrics['peak_day']}), cumulative infected = "
        f"{with_metrics['cumulative_infected']:.1f}",
        f"without isolation: peak I = {without_metrics['peak_infected']:.1f} "
        f"(day {without_metrics['peak_day']}), cumulative infected = "
        f"{without_metrics['cumulative_infected']:.1f}",
    ]


def stage_real_data(ctx):
    """Column matching, preprocessing, parameter estimation and prediction comparison."""
    processor = DataProcessor()
    loaded = processor.load_raw_data(str(RAW_DATA_FILE))
    write_lines(os.path.join(PROCESSED_DATA_DIR, "column_matching_log.txt"),
                processor.get_matching_log())
    if not loaded:
        return [f"raw data could not be loaded from {RAW_DATA_FILE}; real-data modules skipped"]

    lines = [f"column mapping accuracy: {processor.mapping_accuracy:.2%}"]
    for field, (source, score) in processor.column_mappings.items():
        lines.append(f"  {field} <- '{source}' (score {score:.2f})")
    compartments = processor.compute_compartments(HUBEI_POPULATION)
    processor.save_compartment_files(PROCESSED_DATA_DIR)
    lines.append(f"daily records: {len(compartments)}")

    estimator = ParameterEstimator(population=HUBEI_POPULATION)
    estimator.estimate_all(compartments)
    estimator.write_report(os.path.join(RESULT_DIR, "parameter_estimation.txt"))
    for model in ("SI", "SIR", "SEIR"):
        lines.append(f"{model} fitted: {estimator.fitted_values[model]}")

    observed = compartments["I"].to_numpy(dtype=float) + compartments["R"].to_numpy(dtype=float)
    errors = evaluation.compute_prediction_errors(observed, estimator.predictions)
    evaluation.write_model_comparison(errors, os.path.join(RESULT_DIR, "model_comparison.txt"))
    for item in errors:
        lines.append(f"{item.modelName}: MSE = {item.mse:.4g}, MAE = {item.mae:.4g}")

    seir_summary = [
        "SEIR-related data summary (Hubei Province)", "=" * 50,
        f"population N = {HUBEI_POPULATION}",
        f"start: S={compartments['S'].iloc[0]:.1f} E={compartments['E'].iloc[0]:.1f} "
        f"I={compartments['I'].iloc[0]:.1f} R={compartments['R'].iloc[0]:.1f}",
        f"end:   S={compartments['S'].iloc[-1]:.1f} E={compartments['E'].iloc[-1]:.1f} "
        f"I={compartments['I'].iloc[-1]:.1f} R={compartments['R'].iloc[-1]:.1f}",
        f"peak active infected: {compartments['I'].max():.1f} on "
        f"{compartments['I'].idxmax()} (index)",
    ]
    write_lines(os.path.join(PROCESSED_DATA_DIR, "seir_summary.txt"), seir_summary)
    ctx["estimator"] = estimator
    ctx["errors"] = errors
    return lines


def stage_sensitivity(ctx):
    """One-at-a-time sensitivity analysis of the SEIR model."""
    df = evaluation.run_sensitivity_analysis()
    evaluation.write_sensitivity_outputs(
        df, os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"))
    return [f"{len(df) - 1} perturbed runs written to sensitivity_analysis.csv"]


def stage_latent_period(ctx, overrides):
    """Compare SEIR with and without infectiousness during the latent period."""
    base = resolve_parameters("SEIR", overrides)
    path = os.path.join(RESULT_DIR, "latent_period_comparison.txt")
    comparison = evaluation.compare_latent_period(base, path)
    return [f"peak difference (latent infectious - not infectious): "
            f"{comparison.peakDifference:.2f}"]


def stage_report(ctx, report):
    """Assemble the analysis summary from all stage outputs."""
    sections = []
    for title, lines in report:
        sections.append((title, lines))
    estimator = ctx.get("estimator")
    if estimator is not None:
        fit = [f"{model}: RMSE={estimator.fit_metrics[model]['rmse_cases']:.1f}, "
               f"MAE={estimator.fit_metrics[model]['mae_cases']:.1f} (cumulative cases)"
               for model in ("SI", "SIR", "SEIR") if model in estimator.fit_metrics]
        sections.append(("Model fit assessment", fit))
        errors = ctx.get("errors", [])
        if errors:
            best = min(errors, key=lambda item: item.mse)
            sections.append(("Model comparison conclusion",
                             [f"Best model by MSE on cumulative confirmed cases: {best.modelName}",
                              "SI cannot represent recovery, so its fit is expected to be weaker "
                              "than SIR/SEIR over the full period."]))
    write_lines(os.path.join(REPORT_DIR, "analysis_summary.txt"),
                [f"Analysis summary generated {time.strftime('%Y-%m-%d %H:%M:%S')}", "=" * 72, ""]
                + [line for title, body in sections
                   for line in ([title, "-" * len(title)] + list(body) + [""])])
    return [f"report written to {os.path.join(REPORT_DIR, 'analysis_summary.txt')}"]


def _stage(report, title, function, *args, **kwargs):
    """Run one stage; failures are recorded in the report so that other outputs still run."""
    start = time.perf_counter()
    try:
        lines = function(*args, **kwargs)
        status = "ok"
    except Exception as exc:  # keep producing the remaining outputs
        lines = []
        status = f"failed: {exc}"
        print(f"[error] {title}: {exc}", file=sys.stderr)
    elapsed = time.perf_counter() - start
    if elapsed > RUNTIME_LIMIT_SECONDS:
        print(f"[warning] {title} took {elapsed:.1f} s (limit {RUNTIME_LIMIT_SECONDS} s)")
    report.append((title, [f"status: {status}", f"runtime: {elapsed:.2f} s"] + list(lines)))
    print(f"{title}: {status} ({elapsed:.2f} s)")
    return status


def main(argv=None):
    """Execute the full pipeline; returns the process exit code."""
    np.random.seed(2024)
    ensure_output_directories()
    if not CONFIG_FILE.exists():
        save_config_json(CONFIG_FILE)
    overrides = load_config_json(CONFIG_FILE)

    report = []
    ctx = {}
    _stage(report, "Classic models (SI, SIR, SEIR)", stage_classic_models, ctx, overrides)
    _stage(report, "Parameter validation demonstration", stage_validation_demo)
    _stage(report, "Real data modelling and estimation", stage_real_data, ctx)
    _stage(report, "Isolation SEIR model", stage_isolation, ctx, overrides)
    _stage(report, "Spatial Brownian model", stage_spatial, ctx, overrides)
    _stage(report, "Sensitivity analysis", stage_sensitivity, ctx)
    _stage(report, "Latent period comparison", stage_latent_period, ctx, overrides)
    _stage(report, "Report", stage_report, ctx, report)
    print("Done. Outputs are in the output/ directory.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
