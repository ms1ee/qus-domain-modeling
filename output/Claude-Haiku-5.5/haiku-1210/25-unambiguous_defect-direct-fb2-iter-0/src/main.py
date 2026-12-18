"""Main entry point.

Runs the SI, SIR and SEIR models, the isolation SEIR model, the spatial
Brownian model, the Hubei data pipeline, parameter estimation, sensitivity
and comparison studies, then writes output/reports/analysis_summary.txt.

Usage (from the project root):
    python src/main.py [--config config/model_config.json]
"""

import argparse
import logging
import sys
import traceback
from pathlib import Path

import numpy as np

import config as app
from data_processing import DataProcessor
from model_evaluation import (compare_models, run_latent_period_comparison,
                              run_sensitivity_analysis,
                              run_spatial_isolation_analysis,
                              write_sensitivity_summary)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from validation import check_compartment_consistency, check_dataframe_integrity
from visualization import (plot_isolation_comparison, plot_seir_model,
                           plot_si_model, plot_sir_model,
                           plot_spatial_frame, plot_spatial_timeseries)

logger = logging.getLogger("main")


def setup_logging(level_name):
    """Configure console logging."""
    level = getattr(logging, str(level_name).upper(), logging.INFO)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: "
                               "%(message)s")


def _run_step(name, func, summary, *args):
    """Run one pipeline step; failures are logged and recorded."""
    try:
        return func(*args, summary)
    except Exception as exc:  # pylint: disable=broad-except
        logger.error("%s failed: %s", name, exc)
        logger.debug(traceback.format_exc())
        summary.setdefault("errors", []).append(f"{name}: {exc}")
        return None


def write_seir_summary(result, cfg, path):
    """Write the SEIR parameter and outcome summary."""
    infected = result["I"]
    peak_idx = int(np.argmax(infected))
    lines = ["SEIR model summary", "=" * 40]
    for key in ("N", "beta", "sigma", "gamma", "r", "E0", "I0", "R0",
                "days", "dt", "infectiousness_E"):
        lines.append(f"{key} = {cfg.get(key)}")
    lines += [
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious = {infected[peak_idx]:.2f} on day {peak_idx}",
        f"Final recovered = {result['R'][-1]:.2f}",
        f"Final susceptible = {result['S'][-1]:.2f}",
    ]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_classic_models(params, summary):
    """SI, SIR and SEIR simulations with figures."""
    si_result = SIModel(params["si"]).run_simulation()
    plot_si_model(si_result, app.IMAGES_DIR / "SI_model_result.png")
    summary["si_final_I"] = float(si_result["I"][-1])

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, app.IMAGES_DIR / "SIR_model_result.png",
                   r0=sir_model.basic_reproduction_number)
    summary["sir_R0"] = sir_model.basic_reproduction_number
    summary["sir_peak_I"] = float(np.max(sir_result["I"]))

    # Demonstrate graceful handling of unusual parameters.
    for bad in ({"gamma": 0.0}, {"beta": -0.05}):
        try:
            SIRModel({**params["sir"], **bad})
        except ValueError as exc:
            logger.warning("Invalid SIR parameters %s rejected: %s", bad, exc)
            summary.setdefault("invalid_cases", []).append(str(exc))

    seir_result = SEIRModel(params["seir"]).run_simulation()
    plot_seir_model(seir_result, app.IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, params["seir"],
                       app.PROCESSED_DATA_DIR / "seir_summary.txt")
    summary["seir_R0"] = seir_result["R0_basic"]
    summary["seir_peak_I"] = float(np.max(seir_result["I"]))
    consistency = check_compartment_consistency(
        seir_result, params["seir"]["N"])
    summary["seir_consistent"] = consistency["ok"]


def run_isolation_model(params, summary):
    """Seven-state isolation model: with and without isolation."""
    iso_cfg = params["isolation_seir"]
    model = IsolationSEIRModel(iso_cfg)
    model.solve_ode()
    isolated = model.get_results()

    baseline_model = IsolationSEIRModel({**iso_cfg, "q": 0.0,
                                         "lambda_val": 0.0})
    baseline_model.solve_ode()
    baseline = baseline_model.get_results()

    plot_isolation_comparison(baseline, isolated,
                              app.IMAGES_DIR / "isolation_comparison.png")
    peak_base = float(np.max(baseline["I"]))
    peak_iso = float(np.max(isolated["I"]))
    summary["isolation"] = {
        "peak_I_baseline": peak_base,
        "peak_I_isolated": peak_iso,
        "peak_reduction_pct": (peak_base - peak_iso) / peak_base * 100.0
        if peak_base > 0 else 0.0,
        "total_isolated_final": float(isolated["Sq"][-1] + isolated["Eq"][-1]),
        "total_hospitalised_peak": float(np.max(isolated["H"])),
    }
    summary["isolation_consistency"] = check_compartment_consistency(
        isolated, iso_cfg["N"])["ok"]


def run_spatial_model(params, summary):
    """Spatial Brownian simulation with frames and time series."""
    spatial_cfg = params["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation()
    plot_spatial_timeseries(result,
                            app.IMAGES_DIR / "spatial_brownian_timeseries.png")
    app.FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    frames = 0
    for snapshot in model.snapshots:
        if snapshot["day"] % model.frame_interval == 0:
            plot_spatial_frame(snapshot, model.grid_size,
                               app.FRAMES_DIR / f"frame_{snapshot['day']}.png")
            frames += 1
    summary["spatial"] = {
        "peak_I": float(np.max(result["I"])),
        "final_R": float(result["R"][-1]),
        "frames": frames,
    }
    return result


def run_data_analysis(params, summary):
    """Load Hubei data, derive S/E/I/R, estimate parameters."""
    processor = DataProcessor()
    if not processor.load_raw_data(app.RAW_DATA_PATH):
        summary["data_status"] = "raw data could not be loaded"
        logger.error("Skipping data analysis: raw data unavailable")
        return None
    summary["data_status"] = "loaded"
    issues = check_dataframe_integrity(
        processor.raw_data, ["date", "cumulative_confirmed",
                             "cumulative_deaths", "cumulative_recovered"])
    summary["data_issues"] = issues + processor.anomalies

    data_cfg = params["data"]
    daily = processor.compute_daily_compartments(
        data_cfg["population"], data_cfg["incubation_days"])
    processor.save_processed_data(daily, app.PROCESSED_DATA_DIR)

    estimator = ParameterEstimator(daily, data_cfg["population"])
    estimates = {}
    for name, method in (("SI", estimator.fit_si),
                         ("SIR", estimator.fit_sir),
                         ("SEIR", estimator.fit_seir)):
        try:
            estimates[name] = method()
        except Exception as exc:  # pylint: disable=broad-except
            logger.error("Fitting %s failed: %s", name, exc)
            estimates[name] = None
    write_estimation_report(estimates,
                            app.RESULTS_DIR / "parameter_estimation.txt")
    summary["estimates"] = estimates
    summary["daily"] = daily
    return daily


def run_evaluation(params, summary):
    """Model comparison, sensitivity, latent-period and isolation studies."""
    daily = summary.get("daily")
    estimates = summary.get("estimates", {})
    if daily is not None:
        predictions = {name: fit["prediction"]
                       for name, fit in estimates.items() if fit is not None}
        if predictions:
            df, best = compare_models(predictions, daily,
                                      app.RESULTS_DIR / "model_comparison.txt")
            summary["comparison_df"] = df
            summary["best_model"] = best

    seir_cfg = params["seir"]
    sens_df = run_sensitivity_analysis(
        seir_cfg, params["sensitivity"]["perturbations"],
        app.RESULTS_DIR / "sensitivity_analysis.csv")
    summary["sensitivity_ranking"] = write_sensitivity_summary(
        sens_df, app.RESULTS_DIR / "sensitivity_analysis_summary.txt")

    summary["latent_df"] = run_latent_period_comparison(
        seir_cfg, app.RESULTS_DIR / "latent_period_comparison.txt")

    summary["spatial_isolation_df"] = run_spatial_isolation_analysis(
        params["spatial"], app.RESULTS_DIR / "spatial_isolation_analysis.txt")


def write_analysis_summary(summary, path):
    """Write the consolidated analysis report."""
    lines = ["Analysis summary: Markov chains, infectious disease models and "
             "Brownian motion", "=" * 72, ""]

    lines += ["1. Model fit assessment", "-" * 40]
    if summary.get("data_status") != "loaded":
        lines.append("Data status: " + str(summary.get("data_status",
                                                      "not run")))
    for issue in summary.get("data_issues", []):
        lines.append(f"Data note: {issue}")
    for name, fit in summary.get("estimates", {}).items():
        if fit is None:
            lines.append(f"{name}: fit failed")
            continue
        metrics = fit["fit_metrics"]
        text = ", ".join(f"{var} RMSE={m['RMSE']:.1f}"
                         for var, m in metrics.items())
        lines.append(f"{name}: {text}")
    lines.append("")

    lines += ["2. Parameter estimation results", "-" * 40]
    for name, fit in summary.get("estimates", {}).items():
        if fit is None:
            continue
        params_text = ", ".join(f"{k}={v:.4f}"
                                for k, v in fit["params"].items())
        extra = f", R0={fit['R0']:.3f}" if "R0" in fit else ""
        lines.append(f"{name}: {params_text}{extra}")
    lines.append("")

    lines += ["3. Prediction accuracy analysis", "-" * 40]
    if "comparison_df" in summary:
        lines.append(summary["comparison_df"].to_string(index=False,
                                                        float_format="%.2f"))
        lines.append(f"Best model on active cases: {summary.get('best_model')}")
    else:
        lines.append("No prediction comparison available.")
    lines.append("")

    lines += ["4. Sensitivity analysis", "-" * 40]
    for param, peak_el, final_el in summary.get("sensitivity_ranking", []):
        lines.append(f"{param}: peak elasticity {peak_el:+.3f}, "
                     f"final-size elasticity {final_el:+.3f}")
    lines.append("")

    lines += ["5. Model comparison and isolation conclusions", "-" * 40]
    if "seir_R0" in summary:
        lines.append(f"SEIR basic reproduction number: "
                     f"{summary['seir_R0']:.3f}")
    if "sir_R0" in summary:
        lines.append(f"SIR basic reproduction number: "
                     f"{summary['sir_R0']:.3f}")
    iso = summary.get("isolation")
    if iso:
        lines.append(
            f"Isolation (q model): peak I {iso['peak_I_baseline']:.1f} -> "
            f"{iso['peak_I_isolated']:.1f} "
            f"({iso['peak_reduction_pct']:.2f}% reduction)")
    if "latent_df" in summary:
        latent = summary["latent_df"]
        for _, row in latent.iterrows():
            lines.append(
                f"Latent infectiousness {row['latent_infectiousness']:.1f}: "
                f"peak I = {row['peak_infected']:.1f}, final recovered = "
                f"{row['final_recovered']:.1f}")
    if "spatial_isolation_df" in summary:
        for _, row in summary["spatial_isolation_df"].iterrows():
            lines.append(
                f"Spatial {row['strategy']}: total infected = "
                f"{row['total_infected']:.0f}, reduction = "
                f"{row['total_reduction_pct']:.2f}%")
    if "spatial" in summary:
        lines.append(f"Spatial model: peak infected = "
                     f"{summary['spatial']['peak_I']:.1f}, frames saved = "
                     f"{summary['spatial']['frames']}")
    lines.append("")

    lines += ["6. Errors encountered", "-" * 40]
    errors = summary.get("errors", [])
    lines += errors if errors else ["None"]
    if summary.get("invalid_cases"):
        lines.append("Rejected invalid SIR parameter sets:")
        lines += [f"  - {msg}" for msg in summary["invalid_cases"]]

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--config", default=str(app.CONFIG_PATH),
                        help="JSON configuration file")
    parser.add_argument("--log-level", default="INFO",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    args = parser.parse_args(argv)

    setup_logging(args.log_level)
    app.ensure_output_dirs()
    params = app.load_config(args.config)
    app.save_config(params, app.CONFIG_PATH)

    summary = {}
    _run_step("Classic models", run_classic_models, summary, params)
    _run_step("Isolation model", run_isolation_model, summary, params)
    _run_step("Spatial model", run_spatial_model, summary, params)
    _run_step("Data analysis", run_data_analysis, summary, params)
    _run_step("Evaluation", run_evaluation, summary, params)
    _run_step("Analysis report", write_analysis_summary, summary,
              app.REPORTS_DIR / "analysis_summary.txt") \
        if False else None
    try:
        write_analysis_summary(summary, app.REPORTS_DIR / "analysis_summary.txt")
    except Exception as exc:  # pylint: disable=broad-except
        logger.error("Writing analysis summary failed: %s", exc)
        return 1
    logger.info("Pipeline finished; outputs written to %s", app.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
