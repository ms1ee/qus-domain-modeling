"""Main entry point: runs all models, the real-data analysis, spatial simulation and reports.

Usage (from the project root):
    python src/main.py [--skip-spatial]
"""

import argparse
import logging
import os
import sys
import time

import numpy as np

import config
import model_evaluation
import plotting
import report
import validation
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (
    ParameterEstimator,
    simulate_fitted_model,
    write_estimation_report,
)

logger = logging.getLogger("epidemic")

EDGE_CASES = [
    ("zero recovery rate", {"gamma": 0.0}),
    ("negative transmission rate", {"beta": -0.05}),
    ("non-positive population", {"N": -10}),
    ("initial counts exceed population", {"S0": 20000}),
]
BASE_SEED = 2024


def setup_logging(log_file):
    """Log to the console and to a run log file."""
    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(log_file, mode="w", encoding="utf-8")],
        force=True,
    )


def _timed(name, func, *args):
    """Run one pipeline stage; failures are logged and yield None."""
    start = time.perf_counter()
    try:
        result = func(*args)
    except Exception as exc:  # keep the remaining stages running
        logger.exception("Stage '%s' failed: %s", name, exc)
        result = None
    logger.info("Stage '%s' finished in %.2f s", name, time.perf_counter() - start)
    return result


def run_si_model(cfg):
    """SI model simulation and plot."""
    model = SIModel(cfg["si"])
    result = model.run_simulation()
    plotting.plot_si(result, os.path.join(config.IMAGES_DIR, "SI_model_result.png"))
    peak_index = int(np.argmax(result["I"]))
    checks = [
        validation.check_mass("SI population conservation",
                              result["S"] + result["I"], model.N),
        validation.check_non_negative("SI non-negativity",
                                      np.concatenate([result["S"], result["I"]])),
    ]
    return {"peak": float(result["I"][peak_index]), "peak_day": peak_index,
            "final_S": float(result["S"][-1]), "checks": checks}


def run_sir_model(cfg):
    """SIR model simulation and plots; invalid parameters are rejected cleanly."""
    try:
        model = SIRModel(cfg["sir"])
    except ValueError as exc:
        logger.error("SIR configuration rejected: %s", exc)
        return None
    result = model.run_simulation()
    plotting.plot_sir(result, os.path.join(config.IMAGES_DIR, "SIR_model_result.png"))
    total = result["S"] + result["I"] + result["R"]
    peak_index = int(np.argmax(result["I"]))
    checks = [
        validation.check_mass("SIR population conservation", total, model.N),
        validation.check_non_negative("SIR non-negativity",
                                      np.concatenate([result["S"], result["I"], result["R"]])),
    ]
    return {"R0": float(model.basic_reproduction_number),
            "peak": float(result["I"][peak_index]), "peak_day": peak_index,
            "checks": checks}


def run_sir_edge_cases(cfg):
    """Demonstrate that unusual SIR parameters are rejected without crashing."""
    outcomes = []
    for label, override in EDGE_CASES:
        try:
            SIRModel(dict(cfg["sir"], **override))
            outcome = "accepted"
        except ValueError as exc:
            outcome = f"rejected ({exc})"
        logger.warning("Edge case '%s': %s", label, outcome)
        outcomes.append((label, outcome))
    return outcomes


def run_seir_model(cfg):
    """Standard SEIR simulation, plot and summary file."""
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    plotting.plot_seir(result, os.path.join(config.IMAGES_DIR, "SEIR_model_result.png"))
    report.write_seir_summary(os.path.join(config.PROCESSED_DIR, "seir_summary.txt"),
                              result, model)
    peak_index = int(np.argmax(result["I"]))
    total = result["S"] + result["E"] + result["I"] + result["R"]
    checks = [
        validation.check_mass("SEIR population conservation", total, model.N),
        validation.check_non_negative("SEIR non-negativity",
                                      np.concatenate([result["S"], result["E"],
                                                      result["I"], result["R"]])),
    ]
    return {"R0": result["R0_basic"], "peak": float(result["I"][peak_index]),
            "peak_day": peak_index, "final_R": float(result["R"][-1]),
            "checks": checks}


def _series_or_nan(pred, key, length):
    """Return the requested prediction series or NaNs if the fit failed."""
    if pred is None or key not in pred:
        return np.full(length, np.nan)
    return pred[key]


def run_real_data(cfg):
    """Preprocess the Hubei data, estimate parameters and compare predictions."""
    real = cfg["real_data"]
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        logger.error("Real-data analysis skipped: data could not be loaded")
        return None
    checks = [validation.check_data_integrity(
        processor.source_shape,
        (real["expected_rows"], real["expected_columns"]), True)]

    population = real["population"]
    daily = processor.compute_daily_states(population=population, sigma=real["sigma"])
    processor.save_processed_files(daily, config.PROCESSED_DIR)
    checks.append(validation.check_non_negative(
        "daily state non-negativity", daily[["S", "E", "I", "R"]].to_numpy()))
    checks.append(validation.check_monotone(
        "cumulative recovered monotonicity", daily["R"].to_numpy()))

    ls_estimator = ParameterEstimator("least_squares", tolerance=1e-8, maxIterations=500)
    nm_estimator = ParameterEstimator("nelder-mead", tolerance=1e-6, maxIterations=2000)
    fits = [
        ls_estimator.fit("SIR", daily, population),
        ls_estimator.fit("SEIR", daily, population),
        nm_estimator.fit("SIR", daily, population),
    ]
    write_estimation_report(fits, os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"))

    n = len(daily)
    observed = daily["I"].to_numpy(float)
    sir_pred = simulate_fitted_model(fits[0], daily)
    seir_pred = simulate_fitted_model(fits[1], daily)
    predictions = {
        "SIR (least squares)": _series_or_nan(sir_pred, "I", n),
        "SEIR (least squares)": _series_or_nan(seir_pred, "I", n),
        "Persistence baseline": model_evaluation.persistence_prediction(observed),
    }
    errors = model_evaluation.compare_models(
        observed, predictions, os.path.join(config.RESULTS_DIR, "model_comparison.txt"))
    plotting.plot_data_fit(daily["date"], observed, predictions,
                           os.path.join(config.IMAGES_DIR, "data_fit.png"))
    return {"daily": daily, "fits": fits, "errors": errors, "checks": checks}


def _isolation_arrays(model):
    """Collect the solved isolation-model arrays into a dict."""
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
            "N": model.N}


def run_isolation(cfg):
    """Compare the seven-state model with and without isolation measures."""
    with_cfg = dict(cfg["isolation_seir"])
    without_cfg = dict(cfg["isolation_seir"], q=0.0, lambda_val=0.0, alpha=0.0)
    with_model = IsolationSEIRModel(with_cfg).solve_ode()
    without_model = IsolationSEIRModel(without_cfg).solve_ode()
    with_res = _isolation_arrays(with_model)
    without_res = _isolation_arrays(without_model)
    plotting.plot_isolation_comparison(
        with_res, without_res, os.path.join(config.IMAGES_DIR, "isolation_comparison.png"))

    def final_size(res):
        return float(res["N"] - res["S"][-1] - res["Sq"][-1])

    checks = [
        validation.check_mass("isolation model population conservation",
                              with_res["S"] + with_res["E"] + with_res["I"] + with_res["Sq"]
                              + with_res["Eq"] + with_res["H"] + with_res["R"],
                              with_model.N),
        validation.check_non_negative("isolation model non-negativity",
                                      np.concatenate([with_res["I"], with_res["E"]])),
    ]
    return {
        "peak_with": float(np.max(with_res["I"])),
        "peak_without": float(np.max(without_res["I"])),
        "peak_day_with": int(np.argmax(with_res["I"])),
        "peak_day_without": int(np.argmax(without_res["I"])),
        "final_with": final_size(with_res),
        "final_without": final_size(without_res),
        "checks": checks,
    }


def _frame_writer(grid_size):
    """Callback that saves spatial_spread_frames/frame_<day>.png."""
    def callback(day, individuals):
        path = os.path.join(config.SPATIAL_FRAMES_DIR, f"frame_{day}.png")
        plotting.plot_spatial_frame(individuals, grid_size, day, path)
    return callback


def run_spatial(cfg):
    """Spatial Brownian simulation with and without isolation, plus animation frames."""
    sc = dict(cfg["spatial"])
    replicates = max(1, int(sc.get("replicates", 3)))
    averaged = {}
    summary = {}
    for label, enabled in (("with isolation", True), ("without isolation", False)):
        runs = []
        for rep in range(replicates):
            run_cfg = dict(sc, isolation_enabled=enabled, seed=BASE_SEED + rep)
            runs.append(SpatialBrownianModel(run_cfg).run_simulation())
        mean_series = {key: np.mean([r[key] for r in runs], axis=0)
                       for key in ("day", "S", "E", "I", "R", "isolated")}
        averaged[label] = mean_series
        summary[label] = {
            "peak": float(np.mean([r["peak_infected"] for r in runs])),
            "peak_day": float(np.mean([r["peak_day"] for r in runs])),
            "attack_rate": float(np.mean([r["attack_rate"] for r in runs])),
        }
    plotting.plot_spatial_timeseries(
        averaged, os.path.join(config.IMAGES_DIR, "spatial_brownian_timeseries.png"))

    frame_model = SpatialBrownianModel(dict(sc, isolation_enabled=True, seed=BASE_SEED))
    frame_model.run_simulation(frame_callback=_frame_writer(sc["grid_size"]),
                               frame_interval=int(sc.get("frame_interval", 5)))
    summary["replicates"] = replicates
    return summary


def run_sensitivity(cfg):
    """Parameter sensitivity analysis for SEIR and SIR."""
    pert = cfg["sensitivity"]["perturbation_percent"]
    return model_evaluation.run_sensitivity_analysis(
        cfg["seir"], cfg["sir"], pert,
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )


def run_latent(cfg):
    """Latent-period infectiousness comparison."""
    return model_evaluation.run_latent_period_comparison(
        cfg["seir"], os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt"))


def _format_check(check):
    status = "PASS" if check.passed else "FAIL"
    return f"[{status}] {check.checkName}: {check.detail}"


def build_report(summary, cfg):
    """Assemble and write output/reports/analysis_summary.txt."""
    sections = []

    si = summary.get("si")
    sir = summary.get("sir")
    seir = summary.get("seir")
    body = []
    if si:
        body.append(f"SI: peak infected {si['peak']:.2f} on day {si['peak_day']}; "
                    f"final susceptible {si['final_S']:.2f}")
    if sir:
        body.append(f"SIR: R0 = beta/gamma = {sir['R0']:.3f}; peak infected "
                    f"{sir['peak']:.2f} on day {sir['peak_day']}")
    if seir:
        body.append(f"SEIR: R0 = {seir['R0']:.3f}; peak infected {seir['peak']:.2f} "
                    f"on day {seir['peak_day']}; final recovered {seir['final_R']:.2f}")
    sections.append(("1. Classic infectious disease models", body or ["not available"]))

    edge = summary.get("sir_edge") or []
    sections.append(("2. Parameter validity handling (SIR)",
                     [f"{label}: {outcome}" for label, outcome in edge] or ["not run"]))

    real = summary.get("real")
    body = []
    if real is None:
        body.append("Real data analysis skipped (data file missing or unreadable).")
    else:
        body.append("Parameter estimates (least squares unless noted):")
        for fit in real["fits"]:
            label = f"{fit.model} [{fit.algorithm}]"
            if not fit.success and not np.isfinite(fit.rss):
                body.append(f"  {label}: estimation failed ({fit.message})")
                continue
            values = ", ".join(f"{e.parameterName}={e.fittedValue:.5f} (se {e.standardError:.5f})"
                               for e in fit.estimates)
            body.append(f"  {label}: {values}")
        body.append("")
        body.append("Model fit assessment (active infected I):")
        for fit in real["fits"]:
            body.append(f"  {fit.model} [{fit.algorithm}]: RMSE={fit.rmse:.2f}, "
                        f"R^2={fit.r_squared:.4f}")
    sections.append(("3. Real data modelling and parameter estimation", body))

    body = []
    if real is not None:
        for name, err in real["errors"].items():
            body.append(f"  {name}: MSE={err.mse:.2f}, MAE={err.mae:.2f}")
        ranked = sorted(real["errors"].items(),
                        key=lambda item: item[1].mse if np.isfinite(item[1].mse) else np.inf)
        if ranked and np.isfinite(ranked[0][1].mse):
            body.append(f"Most accurate model by MSE: {ranked[0][0]}")
    sections.append(("4. Prediction accuracy", body or ["not available"]))

    ranking = summary.get("sensitivity")
    body = []
    if ranking:
        for model_name, items in ranking.items():
            top = ", ".join(f"{p} ({e:+.3f})" for p, e in items)
            body.append(f"{model_name} parameter ranking by elasticity of peak infected: {top}")
    sections.append(("5. Sensitivity analysis", body or ["not available"]))

    latent = summary.get("latent")
    body = []
    if latent:
        for row in latent:
            label = "with" if row.withInfectiousness else "without"
            body.append(f"  {label} latent infectiousness: peak I={row.peakInfected:.2f} "
                        f"on day {row.peakDay}, final R={row.finalRecovered:.2f}")
    sections.append(("6. Latent period (incubation) infectiousness", body or ["not available"]))

    iso = summary.get("isolation")
    body = []
    if iso:
        body.append(f"Peak infected: with isolation {iso['peak_with']:.2f} (day "
                    f"{iso['peak_day_with']}), without {iso['peak_without']:.2f} "
                    f"(day {iso['peak_day_without']})")
        body.append(f"Total infected by day 70: with isolation {iso['final_with']:.2f}, "
                    f"without {iso['final_without']:.2f}")
        if iso["peak_without"] > 0:
            reduction = 100.0 * (1.0 - iso["peak_with"] / iso["peak_without"])
            body.append(f"Isolation reduces the peak by {reduction:.1f}%")
    sections.append(("7. Isolation strategy effect", body or ["not available"]))

    spatial = summary.get("spatial")
    body = []
    if spatial:
        for label in ("with isolation", "without isolation"):
            item = spatial[label]
            body.append(f"  {label}: mean peak infected {item['peak']:.1f} on day "
                        f"{item['peak_day']:.1f}, attack rate {item['attack_rate']:.3f}")
        body.append(f"Averaged over {spatial['replicates']} replicates.")
    sections.append(("8. Spatial Brownian transmission", body or ["not available"]))

    checks = []
    for key in ("si", "sir", "seir", "isolation", "spatial_checks", "real"):
        value = summary.get(key)
        if isinstance(value, dict) and "checks" in value:
            checks.extend(value["checks"])
    if real is not None:
        checks.extend(real.get("checks", []))
    sections.append(("9. Validation checks",
                     [_format_check(c) for c in checks] or ["no checks run"]))

    path = os.path.join(config.REPORTS_DIR, "analysis_summary.txt")
    report.write_analysis_summary(path, sections)
    logger.info("Analysis summary written to %s", path)
    return path


def main(argv=None):
    """Run the complete pipeline and return the process exit code."""
    parser = argparse.ArgumentParser(
        description="Markov chain and Brownian motion epidemic modelling pipeline.")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    args = parser.parse_args(argv)

    config.ensure_output_dirs()
    setup_logging(os.path.join(config.REPORTS_DIR, "run_log.txt"))
    cfg = config.load_config()
    config.save_config(cfg)
    logger.info("Configuration stored in %s", config.CONFIG_FILE)

    summary = {}
    summary["si"] = _timed("SI model", run_si_model, cfg)
    summary["sir"] = _timed("SIR model", run_sir_model, cfg)
    summary["sir_edge"] = _timed("SIR edge cases", run_sir_edge_cases, cfg)
    summary["seir"] = _timed("SEIR model", run_seir_model, cfg)
    summary["real"] = _timed("real data", run_real_data, cfg)
    summary["isolation"] = _timed("isolation model", run_isolation, cfg)
    if not args.skip_spatial:
        summary["spatial"] = _timed("spatial Brownian model", run_spatial, cfg)
    summary["sensitivity"] = _timed("sensitivity analysis", run_sensitivity, cfg)
    summary["latent"] = _timed("latent period comparison", run_latent, cfg)
    _timed("analysis report", build_report, summary, cfg)
    logger.info("Pipeline complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
