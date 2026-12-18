"""Main entry point.

Runs the classic SI/SIR/SEIR models, the real-data pipeline (Hubei COVID-19
data), parameter estimation and model comparison, the isolation SEIR model,
the spatial Brownian model, sensitivity analysis and latent-period comparison,
then writes all outputs under output/ and the analysis summary report.

Usage:  python src/main.py
"""

import json
import logging
import os
import sys
import time
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (ModelEvaluator, compare_latent_infectiousness,  # noqa: E402
                              run_sensitivity_analysis, summarize_epidemic,
                              write_model_comparison)
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (ParameterEstimator, simulate_seir,  # noqa: E402
                                  simulate_sir, write_estimation_report)
from plotting import (plot_isolation_comparison, plot_seir_result,  # noqa: E402
                      plot_si_result, plot_sir_result, plot_spatial_timeseries,
                      save_spatial_frame)

logger = logging.getLogger("main")

ROOT = SRC_DIR.parent
OUTPUT_DIR = ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
DATA_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = ROOT / "config"
RAW_DATA_FILE = ROOT / "data" / "epidemic_data.xlsx"
RAW_DATA_CSV = ROOT / "data" / "raw_data.csv"
FRAME_INTERVAL_DAYS = 10


def ensure_directories() -> None:
    """Create all input/output directories used by the program."""
    for directory in (IMAGE_DIR, FRAME_DIR, DATA_DIR, RESULT_DIR, REPORT_DIR,
                      CONFIG_DIR, ROOT / "data"):
        directory.mkdir(parents=True, exist_ok=True)


def save_default_configuration() -> None:
    """Write the default model parameters to a JSON configuration file."""
    config = {
        "si": SI_DEFAULTS,
        "sir": SIR_DEFAULTS,
        "seir": SEIR_DEFAULTS,
        "isolation_seir": ISO_DEFAULTS,
        "spatial": SPATIAL_DEFAULTS,
    }
    path = CONFIG_DIR / "model_parameters.json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, default=str)
    logger.info("default configuration written to %s", path)


def check_consistency(result: dict, population: float, label: str) -> None:
    """Result data consistency check: compartments must sum to the population."""
    keys = [k for k in ("S", "E", "I", "R") if k in result]
    total = sum(np.asarray(result[k], dtype=float) for k in keys)
    deviation = float(np.max(np.abs(total - population)))
    if deviation > 1e-6 * max(1.0, population):
        logger.warning("%s: compartment sums deviate from N by up to %.6g", label, deviation)
    else:
        logger.info("%s: consistency check passed", label)


def demonstrate_parameter_validation() -> None:
    """Show the SIR parameter validation and edge-case handling."""
    bad_configs = [
        {"gamma": -0.1},
        {"beta": -0.05},
        {"N": 0},
        {"S0": 9000},
        {"days": 0},
        {"dt": 5.0},
    ]
    for cfg in bad_configs:
        try:
            SIRModel(cfg)
        except ValueError as exc:
            logger.warning("rejected SIR configuration %s: %s", cfg, exc)
    zero_gamma = SIRModel({"gamma": 0.0})
    result = zero_gamma.run_simulation()
    logger.info("gamma=0 accepted; R0=%s; final infectious=%.2f",
                zero_gamma.basic_reproduction_number, result["I"][-1])


def run_classic_models() -> dict:
    """Run SI, SIR and SEIR models and produce their figures."""
    si_model = SIModel()
    si_result = si_model.run_simulation()
    plot_si_result(si_result, str(IMAGE_DIR / "SI_model_result.png"))
    check_consistency(si_result, si_model.N, "SI")

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, str(IMAGE_DIR / "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %.4f", sir_model.basic_reproduction_number)
    check_consistency(sir_result, sir_model.N, "SIR")

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, str(IMAGE_DIR / "SEIR_model_result.png"))
    check_consistency(seir_result, seir_model.N, "SEIR")
    summary = summarize_epidemic(seir_result, seir_model.N)
    with open(DATA_DIR / "seir_summary.txt", "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write(f"R0 (basic): {seir_result['R0_basic']:.4f}\n")
        handle.write(f"Peak infectious: {summary['peak_infected']:.2f} "
                     f"on day {summary['peak_day']}\n")
        handle.write(f"Final epidemic size: {summary['final_size']:.2f} "
                     f"({summary['final_size_fraction'] * 100:.2f}% of N)\n")
    return {"seir_summary": summary, "R0_sir": sir_model.basic_reproduction_number,
            "R0_seir": seir_result["R0_basic"]}


def _value(estimates, name):
    return next(e.fittedValue for e in estimates if e.parameterName == name)


def run_real_data_pipeline():
    """Load real data, write state files, fit SIR/SEIR and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(str(RAW_DATA_FILE)):
        logger.error("real data could not be loaded from %s; skipping this module",
                     RAW_DATA_FILE)
        return None
    logger.info("column mapping accuracy: %.1f%%", processor.mapping_accuracy * 100)
    processor.save_raw_csv(str(RAW_DATA_CSV))
    daily = processor.compute_daily_states()
    processor.write_state_files(daily, str(DATA_DIR))

    population = float(processor.population_n)
    i_obs = daily["i"].to_numpy(dtype=float)
    r_obs = daily["r"].to_numpy(dtype=float)
    t = np.arange(len(i_obs), dtype=float)

    sir_estimator = ParameterEstimator("least_squares", 200)
    sir_params = sir_estimator.fit_sir(i_obs, r_obs, population)
    sir_rmse = sir_estimator.last_rmse

    seir_estimator = ParameterEstimator("least_squares", 200)
    seir_params = seir_estimator.fit_seir(i_obs, r_obs, population, e0=0.0)
    seir_rmse = seir_estimator.last_rmse

    sir_pred = simulate_sir(_value(sir_params, "beta"), _value(sir_params, "gamma"),
                            population, i_obs[0], r_obs[0], t)[1]
    seir_pred = simulate_seir(_value(seir_params, "beta"), _value(seir_params, "sigma"),
                              _value(seir_params, "gamma"), population, 0.0,
                              i_obs[0], r_obs[0], t)[2]

    write_estimation_report(
        str(RESULT_DIR / "parameter_estimation.txt"),
        {"SIR": (sir_params, sir_rmse), "SEIR": (seir_params, seir_rmse)},
        [f"Source data: {RAW_DATA_FILE.name}, {len(daily)} daily records",
         f"Population N = {population:,.0f}",
         "Observed I = active cases; observed R = deaths + recovered"],
    )

    evaluations = ModelEvaluator().compare(i_obs, {"SIR": sir_pred, "SEIR": seir_pred})
    write_model_comparison(
        str(RESULT_DIR / "model_comparison.txt"), evaluations,
        [f"Predictions compared with observed infectious counts over {len(t)} days",
         "Predictions use the parameters fitted to the same data"],
    )
    logger.info("fitted SIR beta=%.4f gamma=%.4f",
                _value(sir_params, "beta"), _value(sir_params, "gamma"))
    return {
        "sir_params": sir_params,
        "seir_params": seir_params,
        "evaluations": evaluations,
        "mapping_accuracy": processor.mapping_accuracy,
        "integrity_issues": processor.integrity_issues,
    }


def run_isolation_models() -> dict:
    """Compare the isolation SEIR model with and without isolation."""
    with_cfg = dict(ISO_DEFAULTS)
    no_cfg = dict(ISO_DEFAULTS)
    no_cfg["q"] = 0.0
    with_iso = IsolationSEIRModel(with_cfg)
    without = IsolationSEIRModel(no_cfg)
    time_axis = with_iso.time

    baseline = {"time": time_axis, "I": without.I,
                "isolated": without.Sq + without.Eq + without.H}
    current = {"time": time_axis, "I": with_iso.I,
               "isolated": with_iso.Sq + with_iso.Eq + with_iso.H}
    plot_isolation_comparison(baseline, current, str(IMAGE_DIR / "isolation_comparison.png"))
    check_consistency({"S": with_iso.S, "E": with_iso.E, "I": with_iso.I, "R": with_iso.R,
                       "Sq": with_iso.Sq, "Eq": with_iso.Eq, "H": with_iso.H},
                      with_iso.N, "isolation SEIR")
    return {
        "peak_I_no_isolation": float(np.max(without.I)),
        "peak_I_isolation": float(np.max(with_iso.I)),
        "final_R_no_isolation": float(without.R[-1]),
        "final_R_isolation": float(with_iso.R[-1]),
    }


def run_spatial_models() -> dict:
    """Run the spatial Brownian model with and without isolation strategies."""
    baseline_cfg = dict(SPATIAL_DEFAULTS)
    baseline_cfg["v1"] = 0.0
    baseline_cfg["v2"] = 0.0
    baseline = SpatialBrownianModel(baseline_cfg)
    base_hist = baseline.run_simulation()

    model = SpatialBrownianModel(dict(SPATIAL_DEFAULTS))

    def frame_callback(day, current):
        if day % FRAME_INTERVAL_DAYS == 0:
            path = str(FRAME_DIR / ("frame_%d.png" % day))
            save_spatial_frame(current, day, path)

    iso_hist = model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(iso_hist, str(IMAGE_DIR / "spatial_brownian_timeseries.png"))
    return {
        "peak_I_no_isolation": float(np.max(base_hist["I"])),
        "peak_I_isolation": float(np.max(iso_hist["I"])),
        "final_R_no_isolation": float(base_hist["R"][-1]),
        "final_R_isolation": float(iso_hist["R"][-1]),
        "max_isolated": float(np.max(iso_hist["isolated"])),
    }


def write_analysis_summary(context: dict) -> None:
    """Write the brief analysis report to output/reports/analysis_summary.txt."""
    path = REPORT_DIR / "analysis_summary.txt"
    lines = ["Analysis summary", "=" * 60, ""]
    lines.append("1. Classic model fit")
    if "classic" in context:
        c = context["classic"]
        lines.append(f"   SIR R0 (beta/gamma): {c['R0_sir']:.4f}")
        lines.append(f"   SEIR R0: {c['R0_seir']:.4f}")
        lines.append(f"   SEIR peak infectious: {c['seir_summary']['peak_infected']:.2f}")
    lines.append("")
    lines.append("2. Parameter estimation")
    real = context.get("real")
    if real:
        for est in real["sir_params"]:
            lines.append(f"   SIR  {est.parameterName}: {est.fittedValue:.6g} "
                         f"(std. error {est.estimationError:.3g})")
        for est in real["seir_params"]:
            lines.append(f"   SEIR {est.parameterName}: {est.fittedValue:.6g} "
                         f"(std. error {est.estimationError:.3g})")
        lines.append(f"   Column mapping accuracy: {real['mapping_accuracy'] * 100:.1f}%")
        lines.append(f"   Integrity issues: {', '.join(real['integrity_issues']) or 'none'}")
    else:
        lines.append("   Real data not available; estimation skipped.")
    lines.append("")
    lines.append("3. Prediction accuracy")
    if real:
        for ev in real["evaluations"]:
            lines.append(f"   {ev.modelName}: MSE={ev.mse:.4g}, MAE={ev.mae:.4g}")
    lines.append("")
    lines.append("4. Sensitivity analysis")
    if "sensitivity" in context:
        for name, value in context["sensitivity"].items():
            lines.append(f"   {name}: mean |S| on final size = {value:.3f}")
    lines.append("")
    lines.append("5. Isolation and spatial inhibition")
    if "isolation" in context:
        iso = context["isolation"]
        lines.append(f"   Peak infectious without isolation: {iso['peak_I_no_isolation']:.2f}")
        lines.append(f"   Peak infectious with isolation: {iso['peak_I_isolation']:.2f}")
    if "spatial" in context:
        sp = context["spatial"]
        lines.append(f"   Spatial peak infectious without isolation: "
                     f"{sp['peak_I_no_isolation']:.2f}")
        lines.append(f"   Spatial peak infectious with isolation: {sp['peak_I_isolation']:.2f}")
    lines.append("")
    lines.append("6. Latent-period infectiousness")
    if "latent" in context:
        off = context["latent"]["without_latent"]
        on = context["latent"]["with_latent"]
        lines.append(f"   Final size without latent infectiousness: {off['final_size']:.2f}")
        lines.append(f"   Final size with latent infectiousness: {on['final_size']:.2f}")
    lines.append("")
    lines.append("7. Model comparison conclusions")
    if real and real["evaluations"]:
        best = real["evaluations"][0].modelName
        lines.append(f"   Best prediction accuracy on the observed data: {best}")
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("analysis summary written to %s", path)


def _run_step(name: str, func):
    """Run one pipeline step; log failures so the remaining steps still run."""
    start = time.time()
    try:
        result = func()
        logger.info("step '%s' finished in %.2f s", name, time.time() - start)
        return result
    except Exception:  # noqa: BLE001 - keep the pipeline running
        logger.exception("step '%s' failed", name)
        return None


def main() -> None:
    """Run the complete program."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    start = time.time()
    ensure_directories()
    save_default_configuration()
    demonstrate_parameter_validation()

    context = {}
    classic = _run_step("classic models", run_classic_models)
    if classic:
        context["classic"] = classic
    real = _run_step("real data pipeline", run_real_data_pipeline)
    if real:
        context["real"] = real
    isolation = _run_step("isolation SEIR", run_isolation_models)
    if isolation:
        context["isolation"] = isolation
    spatial = _run_step("spatial model", run_spatial_models)
    if spatial:
        context["spatial"] = spatial

    sensitivity_df = _run_step(
        "sensitivity analysis",
        lambda: run_sensitivity_analysis(str(RESULT_DIR / "sensitivity_analysis.csv"),
                                         str(RESULT_DIR / "sensitivity_analysis_summary.txt")))
    if sensitivity_df is not None:
        context["sensitivity"] = {
            name: float(sensitivity_df[sensitivity_df["parameter"] == name]
                        ["sensitivity_index_final"].abs().mean())
            for name in sensitivity_df["parameter"].unique()
        }

    latent = _run_step("latent period comparison",
                       lambda: compare_latent_infectiousness(
                           str(RESULT_DIR / "latent_period_comparison.txt")))
    if latent:
        context["latent"] = latent

    _run_step("analysis summary", lambda: write_analysis_summary(context))
    logger.info("program finished in %.2f s", time.time() - start)


if __name__ == "__main__":
    main()
