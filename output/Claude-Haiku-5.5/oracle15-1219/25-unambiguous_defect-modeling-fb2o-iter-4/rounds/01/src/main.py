"""Main entry point: runs every model, the data pipeline and the analyses.

Usage:  python src/main.py [--config config/model_parameters.json] [--verbose]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    ANALYSIS_SUMMARY_FILE,
    BACKUP_DIR,
    CONFIG_FILE,
    FRAMES_DIR,
    ISOLATION_IMAGE,
    ISOLATION_STRATEGY_FILE,
    IMAGES_DIR,
    LATENT_PERIOD_FILE,
    MODEL_COMPARISON_FILE,
    MODEL_FIT_IMAGE,
    PARAMETER_FILE,
    PROCESSED_DIR,
    RAW_DATA_FILE,
    SEIR_IMAGE,
    SEIR_SUMMARY_FILE,
    SENSITIVITY_CSV,
    SENSITIVITY_SUMMARY,
    SIR_IMAGE,
    SI_IMAGE,
    SPATIAL_TIMESERIES_IMAGE,
    ensure_output_directories,
    load_parameters,
    save_parameters,
)
from data_processing import DataProcessor, backup_file  # noqa: E402
from model_evaluation import (  # noqa: E402
    LatentPeriodComparison,
    ModelComparison,
    SensitivityAnalysis,
    run_isolation_strategy_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator  # noqa: E402
from reporting import write_analysis_summary, write_text_file  # noqa: E402
from validation import check_result_consistency, log_issues  # noqa: E402
from visualization import (  # noqa: E402
    plot_fit,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic")


def _guarded(title, summary, func, *args):
    """Run one pipeline step; on failure log it and record it in the report."""
    try:
        return func(*args)
    except Exception as exc:  # the program must keep running
        logger.exception("%s failed", title)
        summary.append((f"{title} (failed)", [f"error: {exc}"]))
        return None


def run_si(params, summary):
    model = SIModel(params["si"])
    result = model.run_simulation()
    issues = check_result_consistency("SI", result, ["S", "I"], model.N)
    log_issues(issues, "SI")
    plot_si(result, SI_IMAGE)
    peak_day = int(np.argmax(result["I"]))
    summary.append(("SI model", [
        f"N={model.N:.0f}, beta={model.beta}, r={model.r}, days={model.days}",
        f"final susceptible: {result['S'][-1]:.2f}",
        f"peak infected: {result['I'].max():.2f} on day {peak_day}",
        f"consistency issues: {len(issues)}",
    ]))
    return result


def run_sir(params, summary):
    base = params["sir"]
    checks = []
    unusual = [
        ("negative transmission rate (beta=-0.05)", {"beta": -0.05}),
        ("zero recovery rate (gamma=0)", {"gamma": 0.0}),
    ]
    for label, override in unusual:
        try:
            probe = SIRModel({**base, **override})
            probe.run_simulation()
            checks.append(f"{label}: accepted, R0={probe.basic_reproduction_number}")
        except ValueError as exc:
            checks.append(f"{label}: rejected with ValueError: {exc}")

    model = SIRModel(base)
    result = model.run_simulation()
    issues = check_result_consistency("SIR", result, ["S", "I", "R"], model.N)
    log_issues(issues, "SIR")
    plot_sir(result, SIR_IMAGE)
    peak_day = int(np.argmax(result["I"]))
    summary.append(("SIR model", [
        f"beta={model.beta}, gamma={model.gamma}, days={model.days}",
        f"basic reproduction number R0 = beta/gamma = {model.basic_reproduction_number:.4f}",
        f"peak infected: {result['I'].max():.2f} on day {peak_day}",
        f"final recovered: {result['R'][-1]:.2f}",
        "robustness checks:",
        *[f"  - {line}" for line in checks],
    ]))
    return result


def run_seir(params, summary):
    model = SEIRModel(params["seir"])
    result = model.run_simulation()
    issues = check_result_consistency("SEIR", result, ["S", "E", "I", "R"], model.N)
    log_issues(issues, "SEIR")
    plot_seir(result, SEIR_IMAGE)
    peak_day = int(np.argmax(result["I"]))
    lines = [
        f"N={model.N:.0f}, beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, "
        f"contact_rate={model.contact_rate}, days={model.days}",
        f"basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"peak infected: {result['I'].max():.2f} on day {peak_day}",
        f"final susceptible: {result['S'][-1]:.2f}, final recovered: {result['R'][-1]:.2f}",
        f"consistency issues: {len(issues)}",
    ]
    write_text_file(SEIR_SUMMARY_FILE, ["SEIR model summary"] + lines)
    summary.append(("SEIR model", lines))
    return result


def run_real_data(params, ctx, summary):
    """Load the Hubei data, derive compartments, fit models and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        summary.append(("Real data", [
            f"data file not usable: {RAW_DATA_FILE}",
            "real-data steps (fitting, comparison) were skipped; see log",
        ]))
        return None

    backup = backup_file(RAW_DATA_FILE, BACKUP_DIR)
    population = float(params["data"]["population"])
    table = processor.compute_compartments(population, int(params["data"]["latent_days"]))
    processor.save_compartments(table, PROCESSED_DIR)

    E_obs = table["E"].to_numpy(dtype=float)
    I_obs = table["I"].to_numpy(dtype=float)
    R_obs = table["R"].to_numpy(dtype=float)

    estimator = ParameterEstimator(data_source=RAW_DATA_FILE, output_file=PARAMETER_FILE)
    fits = {}
    for key, call in (
        ("SI", lambda: estimator.estimate_si(I_obs, population)),
        ("SIR", lambda: estimator.estimate_sir(I_obs, R_obs, population)),
        ("SEIR", lambda: estimator.estimate_seir(E_obs, I_obs, R_obs, population)),
    ):
        try:
            fits[key] = call()
        except (ValueError, RuntimeError) as exc:
            logger.error("parameter estimation for %s failed: %s", key, exc)
    estimator.write_report(fits)

    comparison = ModelComparison("prediction_accuracy", MODEL_COMPARISON_FILE)
    predictions = {key: fit.predictions["I"] for key, fit in fits.items()}
    errors = comparison.run(I_obs, predictions) if predictions else []
    if predictions:
        plot_fit(I_obs, predictions, MODEL_FIT_IMAGE)

    lines = [f"raw rows: {processor.integrity_report.get('raw_rows')}, "
             f"raw columns: {processor.integrity_report.get('raw_columns')}",
             f"period: {processor.integrity_report.get('date_start')} to "
             f"{processor.integrity_report.get('date_end')}",
             "column matching:"]
    lines.extend(f"  - {entry}" for entry in processor.match_log)
    lines.append(f"backup written to: {backup}")
    lines.append("parameter estimates:")
    for key, fit in fits.items():
        est = ", ".join(f"{e.parameter_name}={e.fitted_value:.4g}" for e in fit.estimates)
        lines.append(f"  - {key} ({fit.algorithm}): {est}; RMSE={fit.rmse:.4g}")
    summary.append(("Real data preprocessing and parameter estimation", lines))

    accuracy = ["prediction accuracy on active infections I(t):"]
    accuracy.extend(f"  - {e.model_name}: MSE={e.mse:.6g}, MAE={e.mae:.6g}" for e in errors)
    if errors:
        accuracy.append(f"best model by MSE: {errors[0].model_name}")
    summary.append(("Prediction accuracy", accuracy))

    ctx["fits"] = fits
    ctx["errors"] = errors
    return table


def run_isolation(params, summary):
    model = IsolationSEIRModel(params["isolation_seir"])
    model.solve_ode()
    baseline = SEIRModel(model.baseline_seir_config()).run_simulation()
    time = model.time
    before_cum = model.N - baseline["S"]
    after_cum = model.N - (model.S + model.Sq)
    plot_isolation_comparison(time, baseline["I"], model.I, before_cum, after_cum,
                              ISOLATION_IMAGE)
    peak_before = float(baseline["I"].max())
    peak_after = float(model.I.max())
    reduction = 100.0 * (1.0 - peak_after / peak_before) if peak_before > 0 else 0.0
    summary.append(("Isolation mechanism (seven-state model)", [
        f"peak infectious without isolation: {peak_before:.2f}",
        f"peak infectious with isolation: {peak_after:.2f}",
        f"peak reduction: {reduction:.2f}%",
        f"cumulative infections without/with isolation: "
        f"{before_cum[-1]:.2f} / {after_cum[-1]:.2f}",
        f"final hospitalized: {model.H[-1]:.2f}, final isolated: "
        f"{model.Sq[-1] + model.Eq[-1]:.2f}",
    ]))
    return model


def run_spatial(params, summary):
    cfg = params["spatial"]
    model = SpatialBrownianModel(cfg)
    result = model.run_simulation(record_frames=True)
    issues = check_result_consistency("spatial", result, ["S", "E", "I", "R"],
                                      model.num_individuals)
    log_issues(issues, "spatial")
    plot_spatial_timeseries(result, SPATIAL_TIMESERIES_IMAGE)
    stride = int(params["visualization"]["frame_stride"])
    frames = save_spatial_frames(result["frames"], model.grid_size, FRAMES_DIR, stride)
    peak_day = int(np.argmax(result["I"]))
    summary.append(("Spatial Brownian SEIR model", [
        f"individuals={model.num_individuals}, grid={model.grid_size}x{model.grid_size}, "
        f"sigma={model.sigma}, beta={model.beta}, distance={model.transmission_distance}",
        f"isolation: v1={model.v1:.4f}, v2={model.v2:.4f}, "
        f"duration={model.isolation_duration} days",
        f"peak infected: {result['I'].max():.0f} on day {peak_day}",
        f"cumulative infected: {model.num_individuals - result['S'][-1]:.0f}",
        f"frames written: {len(frames)}",
    ]))
    return result


def run_evaluation(params, summary):
    seir_cfg = params["seir"]
    sensitivity = SensitivityAnalysis(
        parameter_names=["beta", "sigma", "gamma", "contact_rate"],
        perturbation_range=float(params["sensitivity"]["perturbation_range"]),
        output_file=SENSITIVITY_CSV,
        summary_file=SENSITIVITY_SUMMARY,
        base_config=seir_cfg)
    table = sensitivity.run()

    latent = LatentPeriodComparison(LATENT_PERIOD_FILE, base_config=seir_cfg)
    latent_results = latent.run()

    strategies = run_isolation_strategy_analysis(params["spatial"], ISOLATION_STRATEGY_FILE)

    summary.append(("Sensitivity analysis", [
        f"runs: {len(table)}, output: {SENSITIVITY_CSV}",
        f"summary: {SENSITIVITY_SUMMARY}",
    ]))
    summary.append(("Latent-period infectiousness", [
        f"peak infected without latent infectiousness: "
        f"{latent_results['without_latent']['peak_infected']:.2f}",
        f"peak infected with latent infectiousness: "
        f"{latent_results['with_latent']['peak_infected']:.2f}",
        f"difference (with - without): {latent.peak_infected_difference:.2f}",
    ]))
    summary.append(("Isolation strategies (spatial model)", [
        f"  - {row['strategy']}: peak={row['peak_infected']:.0f}, "
        f"inhibition={row['peak_inhibition_pct']:.1f}%"
        for row in strategies
    ]))
    return table


def build_conclusions(ctx):
    """Model comparison conclusions drawn from the prediction errors."""
    errors = ctx.get("errors") or []
    if not errors:
        return ["no real-data comparison was available"]
    best = errors[0]
    worst = errors[-1]
    return [
        f"best model by MSE: {best.model_name} (MSE={best.mse:.6g})",
        f"weakest model by MSE: {worst.model_name} (MSE={worst.mse:.6g})",
        "compartmental models with fitted parameters were compared on the same "
        "active-infection series.",
    ]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Epidemic model analysis pipeline")
    parser.add_argument("--config", default=CONFIG_FILE,
                        help="JSON parameter file (default: config/model_parameters.json)")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_directories()
    params = load_parameters(args.config)
    if not os.path.isfile(CONFIG_FILE):
        save_parameters(params, CONFIG_FILE)

    ctx = {}
    summary = []
    failures = 0

    steps = [
        ("SI model", lambda: run_si(params, summary)),
        ("SIR model", lambda: run_sir(params, summary)),
        ("SEIR model", lambda: run_seir(params, summary)),
        ("Real data", lambda: run_real_data(params, ctx, summary)),
        ("Isolation model", lambda: run_isolation(params, summary)),
        ("Spatial model", lambda: run_spatial(params, summary)),
        ("Evaluation", lambda: run_evaluation(params, summary)),
    ]
    for title, step in steps:
        before = len(summary)
        result = _guarded(title, summary, step)
        if result is None and len(summary) > before and summary[-1][0].endswith("(failed)"):
            failures += 1

    summary.append(("Model comparison conclusions", build_conclusions(ctx)))
    report = write_analysis_summary(ANALYSIS_SUMMARY_FILE, summary)
    logger.info("analysis report written to %s", report)
    logger.info("images in %s; data in %s", IMAGES_DIR, PROCESSED_DIR)
    if failures:
        logger.warning("%d pipeline step(s) failed; see the log and the report", failures)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
