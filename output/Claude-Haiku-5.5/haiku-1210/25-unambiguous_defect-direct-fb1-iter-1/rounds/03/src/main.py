"""Main entry point: runs all models, the real-data pipeline, evaluations and reports.

Usage (from the project root):
    python src/main.py [--skip-spatial]
"""

import argparse
import logging
import os
import sys

import numpy as np

import model_evaluation as evaluation
import parameter_estimation as estimation
import validation
import visualization as viz
from app_config import (CONFIG_PATH, DEFAULT_PARAMETERS, FRAME_DIR, HUBEI_POPULATION,
                        IMAGE_DIR, LATENT_WINDOW_DAYS, OUTPUT_DIR, PROCESSED_DIR,
                        RAW_DATA_PATH, REPORT_DIR, RESULT_DIR, ensure_output_dirs,
                        load_parameters, save_parameters)
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401 (API reference)
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger("main")


def setup_logging():
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def safe_call(label, func, *args, **kwargs):
    """Run a pipeline step; log and swallow exceptions so other steps still run."""
    try:
        return func(*args, **kwargs)
    except Exception:  # error handling: report the failure and continue
        logger.exception("Step failed: %s", label)
        return None


def _fmt(value):
    """Format a float for reports, handling None, inf and NaN."""
    if value is None:
        return "n/a"
    if isinstance(value, float) and not np.isfinite(value):
        return str(value)
    return f"{value:.4g}"


def run_si(params, findings):
    """SI model: simulation, validation and plot."""
    model = SIModel(params["SI"])
    result = model.run_simulation()
    viz.plot_si(result, np.arange(len(result["S"]), dtype=float),
                os.path.join(IMAGE_DIR, "SI_model_result.png"))
    validation.report_issues("SI model",
                             validation.check_model_outputs(result, ["S", "I"], model.N))


def run_sir(params, findings):
    """SIR model: simulation, R0, plot, and handling of unusual parameters."""
    model = SIRModel(params["SIR"])
    result = model.run_simulation()
    findings["SIR_R0"] = model.basic_reproduction_number()
    logger.info("SIR basic reproduction number R0 = %s", _fmt(findings["SIR_R0"]))
    time = np.arange(len(result["S"]), dtype=float)
    viz.plot_sir(result, time, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    validation.report_issues("SIR model",
                             validation.check_model_outputs(result, ["S", "I", "R"], model.N))
    check_sir_edge_cases(params["SIR"])


def check_sir_edge_cases(base):
    """Run unusual SIR parameter sets; invalid ones are rejected without crashing."""
    cases = [
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
        ("zero time step", {"dt": 0.0}),
    ]
    for label, overrides in cases:
        try:
            model = SIRModel(dict(base, **overrides))
            model.run_simulation()
            logger.info("Unusual case '%s' handled: R0 = %s", label,
                        _fmt(model.basic_reproduction_number()))
        except ValueError as exc:
            logger.warning("Unusual case '%s' rejected: %s", label, exc)


def run_seir(params, findings):
    """SEIR model: simulation, plot and summary file."""
    model = SEIRModel(params["SEIR"])
    result = model.run_simulation()
    findings["SEIR_R0"] = result["R0_basic"]
    viz.plot_seir(result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    validation.report_issues(
        "SEIR model",
        validation.check_model_outputs(result, ["S", "E", "I", "R"], model.N))
    peak = int(np.argmax(result["I"]))
    findings["SEIR_peak"] = (float(result["I"][peak]), peak)
    final_size = float((model.N - result["S"][-1]) / model.N)
    findings["SEIR_final_size"] = final_size
    lines = [
        "SEIR model summary",
        f"N = {model.N:.0f}",
        f"beta = {model.beta}",
        f"sigma = {model.sigma}",
        f"gamma = {model.gamma}",
        f"r = {model.r}",
        f"days = {model.days}",
        f"latent_infectious = {model.latent_infectious}",
        f"basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"peak infectious = {result['I'][peak]:.2f} on day {peak}",
        f"final size (fraction ever infected) = {final_size:.4f}",
        f"final recovered = {result['R'][-1]:.2f}",
    ]
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    with open(os.path.join(PROCESSED_DIR, "seir_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def run_isolation(params, findings):
    """Isolation SEIR model: baseline vs isolation comparison plot."""
    result = evaluation.run_isolation_comparison(params["ISOLATION_SEIR"])
    viz.plot_isolation_comparison(result["baseline"], result["isolated"],
                                  os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    findings["isolation"] = result["metrics"]


def run_data_pipeline(params, findings):
    """Real-data pipeline: load, preprocess, write series, fit, compare."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.error("Real-data analysis skipped: could not load %s", RAW_DATA_PATH)
        return None
    processor.compute_compartments(HUBEI_POPULATION, LATENT_WINDOW_DAYS)
    validation.report_issues("raw data", validation.check_raw_table(processor.raw_data))
    processor.write_standard_series(PROCESSED_DIR)
    series = processor.time_series()
    findings["data_rows"] = len(series["t"])

    estimates = estimation.estimate_all(series, HUBEI_POPULATION)
    estimation.write_estimation_report(
        estimates, os.path.join(RESULT_DIR, "parameter_estimation.txt"))
    observed = {"I": series["I"], "R": series["R"]}
    findings["comparison"] = evaluation.compare_models(
        estimates, observed, os.path.join(RESULT_DIR, "model_comparison.txt"))
    viz.plot_fit_comparison(series["t"], observed, estimates,
                            os.path.join(IMAGE_DIR, "data_fit_comparison.png"))
    findings["estimates"] = estimates
    return series


def run_spatial(params, findings):
    """Spatial Brownian model: time series, animation frames and strategy study."""
    cfg = params["SPATIAL"]
    model = SpatialBrownianModel(cfg)
    history = model.run_simulation()
    viz.plot_spatial_timeseries(history,
                                os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))
    viz.save_spatial_frames(model.frames, cfg["grid_size"], FRAME_DIR)
    findings["spatial_peak"] = float(np.max(history["I"]))
    findings["spatial_attack"] = float((model.num_individuals - history["S"][-1])
                                       / model.num_individuals)
    findings["spatial_strategies"] = evaluation.run_spatial_strategies(
        cfg, os.path.join(RESULT_DIR, "spatial_isolation_strategies.csv"))


def run_sensitivity(params, findings):
    """Parameter sensitivity analysis for the SEIR model."""
    findings["sensitivity"] = evaluation.run_sensitivity(
        params["SEIR"],
        os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"))


def run_latent(params, findings):
    """Latent-period infectiousness comparison."""
    findings["latent"] = evaluation.run_latent_comparison(
        params["SEIR"], os.path.join(RESULT_DIR, "latent_period_comparison.txt"))


def write_analysis_summary(findings, path):
    """Assemble the analysis report from the collected findings."""
    lines = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Basic model results")
    lines.append(f"- SIR basic reproduction number R0 = beta/gamma = {_fmt(findings.get('SIR_R0'))}")
    lines.append(f"- SEIR basic reproduction number R0 = {_fmt(findings.get('SEIR_R0'))}")
    if "SEIR_final_size" in findings:
        lines.append(f"- SEIR final epidemic size = {_fmt(findings['SEIR_final_size'])}")
    lines.append("")

    lines.append("2. Model fit assessment and parameter estimation")
    estimates = findings.get("estimates", {})
    if not estimates:
        lines.append("- Real-data fitting was not performed (data unavailable or failed).")
    for name, est in estimates.items():
        if "params" not in est:
            lines.append(f"- {name}: fit failed ({est.get('message', 'unknown')})")
            continue
        params_text = ", ".join(f"{k}={v:.5g}" for k, v in est["params"].items())
        lines.append(f"- {name}: {params_text}; R0={_fmt(est.get('R0'))}; "
                     f"converged={est['success']}")
        for var, m in est["metrics"].items():
            lines.append(f"    fit RMSE {var} = {m['rmse']:.4g}")
    lines.append("")

    lines.append("3. Prediction accuracy (in-sample, I(t) and R(t))")
    comparison = findings.get("comparison", {})
    for name, per_var in comparison.items():
        if per_var is None:
            lines.append(f"- {name}: not available")
            continue
        for var, m in per_var.items():
            lines.append(f"- {name} {var}: MSE={_fmt(m['mse'])}, MAE={_fmt(m['mae'])}")
    best = evaluation.best_model(comparison) if comparison else None
    lines.append(f"- Best model by MAE of I(t): {best}")
    lines.append("")

    lines.append("4. Sensitivity analysis (SEIR)")
    sens = findings.get("sensitivity")
    if sens:
        ranked = sorted(sens["elasticity"].items(),
                        key=lambda kv: -abs(kv[1]) if kv[1] == kv[1] else 0)
        for name, value in ranked:
            lines.append(f"- {name}: elasticity of peak infections = {_fmt(value)}")
    else:
        lines.append("- Not available.")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    iso = findings.get("isolation")
    if iso:
        lines.append(f"- Isolation reduces peak infections by {_fmt(iso['peak_reduction_pct'])}% "
                     f"and total infections by {_fmt(iso['infected_reduction_pct'])}%.")
    latent = findings.get("latent")
    if latent:
        w = latent["with_latent_infectiousness"]
        wo = latent["without_latent_infectiousness"]
        lines.append(f"- Latent-period infectiousness changes the final size from "
                     f"{_fmt(wo['final_size'])} to {_fmt(w['final_size'])} "
                     f"and the peak from {_fmt(wo['peak_I'])} to {_fmt(w['peak_I'])}.")
    spatial = findings.get("spatial_strategies")
    if spatial is not None:
        for strategy, row in spatial.iterrows():
            lines.append(f"- Spatial strategy {strategy}: attack rate = "
                         f"{_fmt(row['attack_rate'])}, peak infected = {_fmt(row['peak_infected'])}")
    lines.append("")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path


def main(argv=None):
    """Run the whole pipeline. Returns the process exit code."""
    parser = argparse.ArgumentParser(description="Infectious disease model suite")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the (slower) spatial Brownian simulation")
    args = parser.parse_args(argv)

    setup_logging()
    ensure_output_dirs()
    if not os.path.isfile(CONFIG_PATH):
        safe_call("write default configuration", save_parameters, DEFAULT_PARAMETERS)
    params = load_parameters()

    findings = {}
    safe_call("SI model", run_si, params, findings)
    safe_call("SIR model", run_sir, params, findings)
    safe_call("SEIR model", run_seir, params, findings)
    safe_call("isolation SEIR model", run_isolation, params, findings)
    safe_call("real data pipeline", run_data_pipeline, params, findings)
    if not args.skip_spatial:
        safe_call("spatial Brownian model", run_spatial, params, findings)
    safe_call("sensitivity analysis", run_sensitivity, params, findings)
    safe_call("latent period comparison", run_latent, params, findings)
    safe_call("analysis summary",
              write_analysis_summary, findings,
              os.path.join(REPORT_DIR, "analysis_summary.txt"))
    logger.info("Finished. Outputs written under %s", OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
