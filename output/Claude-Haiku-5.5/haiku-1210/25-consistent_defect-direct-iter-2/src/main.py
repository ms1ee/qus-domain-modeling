"""Main entry point: runs every model, the real-data pipeline and the evaluation studies.

Usage (from the project root):
    python src/main.py
"""

import logging
import sys
import traceback
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import model_evaluation as evaluation  # noqa: E402
import parameter_estimation as estimation  # noqa: E402
import visualization as viz  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402

logger = logging.getLogger("main")


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def stage_basic_models(state):
    """Run SI, SIR and SEIR models and save their figures."""
    si = SIModel(config.SI_CONFIG)
    si_result = si.run_simulation()
    viz.plot_si_result(si_result, si.time, config.IMAGES_DIR / "SI_model_result.png")

    sir = SIRModel(config.SIR_CONFIG)
    sir_result = sir.run_simulation()
    viz.plot_sir_result(
        sir_result, sir.time, config.IMAGES_DIR / "SIR_model_result.png", sir.basic_reproduction
    )

    seir = SEIRModel(config.SEIR_CONFIG)
    seir_result = seir.run_simulation()
    viz.plot_seir_result(seir_result, config.IMAGES_DIR / "SEIR_model_result.png")

    seir_lines = [
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Final susceptible S = {seir_result['S'][-1]:.2f}",
        f"Peak infectious I = {seir_result['I'].max():.2f} on day {int(np.argmax(seir_result['I']))}",
        f"Final recovered R = {seir_result['R'][-1]:.2f}",
    ]
    (config.PROCESSED_DATA_DIR / "seir_summary.txt").write_text(
        "SEIR model summary\n" + "\n".join(seir_lines) + "\n", encoding="utf-8"
    )

    state["sir_R0"] = sir.basic_reproduction
    state["seir_R0"] = seir_result["R0_basic"]
    state["seir_peak"] = float(seir_result["I"].max())
    state["si_final_I"] = float(si_result["I"][-1])
    state["sir_final_R"] = float(sir_result["R"][-1])
    return [
        f"SI: final infected I = {si_result['I'][-1]:.2f} after {si.days} days",
        f"SIR: R0 = beta/gamma = {sir.basic_reproduction:.4f}; final recovered = {sir_result['R'][-1]:.2f}",
        *seir_lines,
    ]


def stage_real_data(state):
    """Load, match, preprocess and export the Hubei COVID-19 data."""
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        logger.error("Real data could not be loaded from %s; data stages are skipped.", config.RAW_DATA_FILE)
        return [f"Data file not available: {config.RAW_DATA_FILE}"]
    processor.save_raw_csv(config.RAW_CSV_FILE)
    processed = processor.preprocess(config.HUBEI_POPULATION)
    integrity = processor.check_data_integrity()
    consistency = processor.check_processed_consistency(config.HUBEI_POPULATION)
    processor.save_processed_files(config.PROCESSED_DATA_DIR)
    state["processed"] = processed
    state["population"] = config.HUBEI_POPULATION
    state["mapping_accuracy"] = processor.mapping_accuracy
    state["match_log"] = processor.match_log
    state["integrity_issues"] = integrity + consistency
    return [
        f"Rows used: {len(processed)} ({processed['date'].iloc[0].date()} to {processed['date'].iloc[-1].date()})",
        f"Column mapping accuracy: {processor.mapping_accuracy * 100:.1f}%",
        *processor.match_log,
        f"Integrity issues: {len(integrity) + len(consistency)}",
        *(integrity + consistency),
    ]


def stage_estimation(state):
    """Fit SI, SIR and SEIR models; write parameter estimates and model comparison."""
    if "processed" not in state:
        return ["Skipped: no processed data"]
    processed = state["processed"]
    population = state["population"]
    fits = estimation.estimate_parameters(processed, population)
    estimation.save_parameter_report(fits, population, config.RESULTS_DIR / "parameter_estimation.txt")

    holdout = estimation.holdout_evaluation(processed, population, train_fraction=0.8)
    write_comparison(holdout, config.RESULTS_DIR / "model_comparison.txt")

    t = np.arange(len(processed), dtype=float)
    predictions = {
        name: fit["prediction"]["I"]
        for name, fit in fits.items()
        if fit.get("prediction") is not None
    }
    viz.plot_model_fit(
        t,
        processed["I"].to_numpy(dtype=float),
        predictions,
        config.IMAGES_DIR / "model_fit_hubei.png",
        "Model fit to Hubei active infections",
    )
    state["fits"] = fits
    state["holdout"] = holdout

    lines = []
    for name, fit in fits.items():
        if "error" in fit:
            lines.append(f"{name}: failed ({fit['error']})")
        else:
            params = ", ".join(f"{k}={v:.5g}" for k, v in fit["params"].items())
            lines.append(f"{name}: {params}")
    return lines


def write_comparison(holdout, path):
    """Write the hold-out prediction accuracy comparison (MSE and MAE)."""
    lines = [
        "Model prediction accuracy (fit on first 80% of days, predict remaining 20%)",
        "",
        f"{'model':<8} {'MSE(I)':>14} {'MAE(I)':>14} {'MSE(R)':>14} {'MAE(R)':>14}",
    ]
    ranking = []
    for model, res in holdout.items():
        if "error" in res:
            lines.append(f"{model:<8} failed: {res['error']}")
            continue
        err_i = res["errors"].get("I", {"MSE": np.nan, "MAE": np.nan})
        err_r = res["errors"].get("R", {"MSE": np.nan, "MAE": np.nan})
        lines.append(
            f"{model:<8} {err_i['MSE']:>14.4g} {err_i['MAE']:>14.4g} "
            f"{err_r['MSE']:>14.4g} {err_r['MAE']:>14.4g}"
        )
        if np.isfinite(err_i["MSE"]):
            ranking.append((err_i["MSE"], model))
    if ranking:
        ranking.sort()
        lines.append("")
        lines.append(f"Best model by hold-out MSE(I): {ranking[0][1]}")
    lines.append("Metrics: MSE = mean squared error, MAE = mean absolute error.")
    evaluation.write_lines(path, lines)


def stage_isolation(state):
    """Compare the seven-compartment isolation SEIR model with and without isolation."""
    baseline_cfg = {**config.ISOLATION_CONFIG, **config.ISOLATION_BASELINE_OVERRIDES}
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(config.ISOLATION_CONFIG)
    isolated.solve_ode()

    viz.plot_isolation_comparison(
        {"I": baseline.I, "E": baseline.E, "Sq": baseline.Sq, "Eq": baseline.Eq, "H": baseline.H},
        {"I": isolated.I, "E": isolated.E, "Sq": isolated.Sq, "Eq": isolated.Eq, "H": isolated.H},
        isolated.time,
        config.IMAGES_DIR / "isolation_comparison.png",
    )
    peak_base = float(baseline.I.max())
    peak_iso = float(isolated.I.max())
    cum_base = float(baseline.R[-1] + baseline.H[-1])
    cum_iso = float(isolated.R[-1] + isolated.H[-1])
    state["isolation_peak_reduction"] = 100.0 * (1 - peak_iso / peak_base) if peak_base > 0 else 0.0
    state["isolation_conservation_error"] = max(baseline.conservation_error(), isolated.conservation_error())
    return [
        f"Peak infectious without isolation = {peak_base:.2f}; with isolation = {peak_iso:.2f}",
        f"Peak reduction = {state['isolation_peak_reduction']:.2f}%",
        f"Cumulative removed+hospitalised without isolation = {cum_base:.2f}; with isolation = {cum_iso:.2f}",
        f"Population conservation error = {state['isolation_conservation_error']:.3e}",
    ]


def stage_spatial(state):
    """Run the Brownian spatial model, save frames, time series and strategy comparison."""
    model = SpatialBrownianModel(config.SPATIAL_CONFIG)
    history = model.run_simulation()
    viz.plot_spatial_timeseries(history, config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    for frame in model.frames:
        viz.plot_spatial_frame(
            frame,
            model.grid_size,
            config.SPATIAL_FRAMES_DIR / f"frame_{int(round(frame['time']))}.png",
        )
    rows = evaluation.compare_spatial_strategies(
        config.SPATIAL_CONFIG,
        config.SPATIAL_STRATEGIES,
        config.RESULTS_DIR / "spatial_isolation_strategies.txt",
    )
    state["spatial_rows"] = rows
    return [
        f"Frames saved: {len(model.frames)} in {config.SPATIAL_FRAMES_DIR}",
        f"Final counts: S={history['S'][-1]:.0f}, E={history['E'][-1]:.0f}, "
        f"I={history['I'][-1]:.0f}, R={history['R'][-1]:.0f}",
        "Isolation strategy comparison written to results/spatial_isolation_strategies.txt",
    ]


def stage_sensitivity(state):
    """One-at-a-time sensitivity analysis of the SEIR model."""
    df = evaluation.run_sensitivity(
        config.SEIR_CONFIG,
        config.RESULTS_DIR / "sensitivity_analysis.csv",
        config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    state["sensitivity_rows"] = len(df)
    return [f"Sensitivity cases evaluated: {len(df)}", "Details in results/sensitivity_analysis_summary.txt"]


def stage_latent(state):
    """Compare SEIR models with and without infectiousness during the incubation period."""
    rows = evaluation.compare_latent_period(
        config.SEIR_CONFIG, config.RESULTS_DIR / "latent_period_comparison.txt"
    )
    state["latent_rows"] = rows
    return [f"Latent-period scenarios: {len(rows)}", "Details in results/latent_period_comparison.txt"]


def stage_report(state, sections):
    """Write the analysis summary report."""
    report_sections = []
    basic = [
        f"SIR R0 = beta/gamma = {state.get('sir_R0', float('nan')):.4f}",
        f"SEIR R0 = {state.get('seir_R0', float('nan')):.4f}",
        f"SEIR peak infectious = {state.get('seir_peak', float('nan')):.2f}",
    ]
    report_sections.append(("1. Model fit assessment (classic models)", basic))

    fits = state.get("fits", {})
    param_lines = []
    for name, fit in fits.items():
        if "error" in fit:
            param_lines.append(f"{name}: failed ({fit['error']})")
            continue
        for key, value in fit["params"].items():
            se = fit["std_errors"].get(key, float("nan"))
            param_lines.append(f"{name} {key} = {value:.5g} +/- {se:.3g}")
    report_sections.append(("2. Parameter estimation results", param_lines or ["Not available"]))

    holdout = state.get("holdout", {})
    acc_lines = []
    for name, res in holdout.items():
        if "errors" in res and "I" in res["errors"]:
            acc_lines.append(
                f"{name}: hold-out MSE(I) = {res['errors']['I']['MSE']:.4g}, "
                f"MAE(I) = {res['errors']['I']['MAE']:.4g}"
            )
        else:
            acc_lines.append(f"{name}: not available")
    report_sections.append(("3. Prediction accuracy analysis", acc_lines or ["Not available"]))

    sens_lines = ["See results/sensitivity_analysis_summary.txt for elasticities."]
    report_sections.append(("4. Sensitivity analysis results", sens_lines))

    iso_lines = [
        f"Peak infectious reduction from isolation = {state.get('isolation_peak_reduction', float('nan')):.2f}%"
    ]
    spatial_rows = state.get("spatial_rows", [])
    for row in spatial_rows:
        iso_lines.append(
            f"Spatial {row['strategy']}: total infected = {row['total_infected']:.1f}, "
            f"reduction = {row['reduction_in_total_infections_pct']:.2f}%"
        )
    report_sections.append(("5. Model comparison conclusions", iso_lines))

    status = [f"{name}: {'OK' if ok else 'FAILED'}" for name, ok in sections]
    report_sections.append(("Stage status", status))

    evaluation.write_text_report(
        config.REPORTS_DIR / "analysis_summary.txt",
        "Analysis summary: Markov chains in infectious disease models with Brownian motion",
        report_sections,
    )


def run_stage(name, func, state, status):
    """Execute one pipeline stage, logging and recording failures without stopping the program."""
    logger.info("=== %s ===", name)
    try:
        lines = func(state) or []
        status.append((name, True))
        for line in lines:
            logger.info("%s: %s", name, line)
    except Exception:
        status.append((name, False))
        logger.error("Stage '%s' failed:\n%s", name, traceback.format_exc())


def main():
    setup_logging()
    config.ensure_directories()
    config.save_default_configs()

    state = {}
    status = []
    run_stage("basic models", stage_basic_models, state, status)
    run_stage("real data processing", stage_real_data, state, status)
    run_stage("parameter estimation", stage_estimation, state, status)
    run_stage("isolation SEIR model", stage_isolation, state, status)
    run_stage("spatial Brownian model", stage_spatial, state, status)
    run_stage("sensitivity analysis", stage_sensitivity, state, status)
    run_stage("latent period comparison", stage_latent, state, status)
    run_stage("analysis report", lambda s: stage_report(s, status) or [], state, status)
    logger.info("Program finished. Outputs are in %s", config.OUTPUT_DIR)


if __name__ == "__main__":
    main()
