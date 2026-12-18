"""Command-line entry point: runs every model, the data pipeline and the analyses.

Usage (from the project root):
    python src/main.py [--output-dir output] [--data data/epidemic_data.xlsx]
                       [--seed 20240101] [--skip-spatial] [--config path.json]
"""

import argparse
import logging
import os
import sys

import numpy as np

from analysis import (
    SensitivityAnalysis,
    compare_latent_infectiousness,
    write_latent_comparison,
    write_sensitivity_outputs,
)
from config import (
    build_output_paths,
    default_parameters,
    ensure_output_dirs,
    load_config,
    save_config,
)
from data_processing import DataProcessor
from model_evaluation import ModelEvaluator, write_model_comparison
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import ISOLATION_STRATEGIES, SpatialBrownianModel
from parameter_estimation import (
    ParameterEstimator,
    fit_seir,
    fit_si,
    fit_sir,
    simulate_fitted_model,
    write_estimation_report,
)
from report import write_analysis_summary, write_text_file
from validation import DataValidator
from visualization import (
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")

EDGE_CASES = (
    ("SIR gamma=0 (zero recovery rate)", {"gamma": 0.0}),
    ("SIR beta=-0.05 (negative transmission rate)", {"beta": -0.05}),
)


def _stage(name, func, failures, *args, **kwargs):
    """Run one pipeline stage; log and record failures instead of aborting."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # keep the remaining stages running
        logger.exception("Stage %s failed: %s", name, exc)
        failures.append(f"{name}: {exc}")
        return None


# ----------------------------------------------------------------- simple models
def run_si(params, paths):
    model = SIModel(params["SI"])
    result = model.run_simulation()
    plot_si(result, os.path.join(paths["images"], "SI_model_result.png"))
    logger.info("SI model: final infected %.2f", result["I"][-1])
    return result


def run_sir(params, paths):
    model = SIRModel(params["SIR"])
    result = model.run_simulation()
    plot_sir(result, os.path.join(paths["images"], "SIR_model_result.png"), r0=model.r0)
    logger.info("SIR model: R0 = %.3f, peak I = %.2f", model.r0, float(np.max(result["I"])))
    messages = []
    for label, override in EDGE_CASES:
        cfg = dict(params["SIR"], **override)
        try:
            SIRModel(cfg).run_simulation()
            messages.append(f"{label}: accepted")
        except ValueError as exc:
            messages.append(f"{label}: rejected with ValueError ({exc})")
            logger.warning("Edge case %s handled: %s", label, exc)
    return {"result": result, "r0": model.r0, "edge_cases": messages}


def run_seir(params, paths):
    model = SEIRModel(params["SEIR"])
    result = model.run_simulation()
    plot_seir(result, os.path.join(paths["images"], "SEIR_model_result.png"))
    peak_idx = int(np.argmax(result["I"]))
    lines = [
        f"N = {model.N}",
        f"Simulation days = {model.days}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infected = {result['I'][peak_idx]:.2f} on day {peak_idx}",
        f"Final recovered = {result['R'][-1]:.2f}",
    ]
    write_text_file(os.path.join(paths["data"], "seir_summary.txt"), "\n".join(lines) + "\n")
    return result


# ----------------------------------------------------------- isolation model
def run_isolation(params, paths):
    base = params["ISOLATION"]
    scenarios = {
        "no isolation": dict(base, q=0.0, alpha=0.0),
        "PRD isolation (q=1e-6)": dict(base),
        "enhanced isolation (q=1e-4)": dict(base, q=1e-4, alpha=0.1),
    }
    curves = {}
    for name, cfg in scenarios.items():
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        curves[name] = model.results()
    plot_isolation_comparison(curves, os.path.join(paths["images"], "isolation_comparison.png"))
    summary = {}
    for name, curve in curves.items():
        summary[name] = {
            "peak_I": float(np.max(curve["I"])),
            "peak_day": int(np.argmax(curve["I"])),
            "total_infected": float(base["N"] - curve["S"][-1]),
        }
    return summary


# -------------------------------------------------------------- spatial model
def run_spatial(params, paths, seed):
    base = params["SPATIAL"]
    ts_by_strategy = {}
    summary = {}
    frames_source = None
    for strategy in ISOLATION_STRATEGIES:
        np.random.seed(seed)
        model = SpatialBrownianModel(strategy.apply(base))
        ts = model.run_simulation()
        ts_by_strategy[strategy.name] = ts
        summary[strategy.name] = {
            "peak_I": float(np.max(ts["I"])),
            "peak_day": int(np.argmax(ts["I"])),
            "total_infected": float(model.num_individuals - ts["S"][-1]),
            "final_R": float(ts["R"][-1]),
            "max_isolated": float(np.max(ts["isolated"])),
        }
        logger.info("Spatial strategy %s: peak I = %.1f", strategy.name, summary[strategy.name]["peak_I"])
        if strategy.name == "full_isolation":
            frames_source = (model.snapshots, model.grid_size)
    plot_spatial_timeseries(ts_by_strategy,
                            os.path.join(paths["images"], "spatial_brownian_timeseries.png"))
    if frames_source is not None:
        save_spatial_frames(frames_source[0], frames_source[1], paths["frames"])
    return summary


# ------------------------------------------------------------ real data stage
def run_real_data(params, paths, raw_path):
    cfg = params["REAL_DATA"]
    processor = DataProcessor()
    if not processor.load_raw_data(raw_path):
        logger.warning("Real data unavailable at %s; skipping real-data modelling", raw_path)
        return None
    processor.write_matching_log(os.path.join(paths["reports"], "field_matching_log.txt"))
    validator = DataValidator("raw")
    checks = validator.check_raw_integrity(processor.raw_data)
    population = cfg["N"]
    processed = processor.preprocess(population, cfg["incubation_days"])
    processor.save_processed(paths["data"])
    series = {k: processed[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")}
    checks += validator.check_series(series, population)
    checks += validator.check_parameters({"N": population})

    S, E, I, R = series["S"], series["E"], series["I"], series["R"]
    estimator = ParameterEstimator(cfg["algorithm"], cfg["max_iterations"])
    estimates = {
        "SI": fit_si(S, I, population, estimator),
        "SIR": fit_sir(S, I, R, population, estimator),
        "SEIR": fit_seir(S, E, I, R, population, estimator),
    }
    write_estimation_report(os.path.join(paths["results"], "parameter_estimation.txt"),
                            estimates, cfg["algorithm"])

    days = len(I) - 1
    predictions = {}
    for name in ("SI", "SIR", "SEIR"):
        fitted = {r.parameter_name: r.fitted_value for r in estimates[name]}
        if len(fitted) == 0:
            continue
        predictions[name] = simulate_fitted_model(name, fitted, S[0], E[0], I[0], R[0],
                                                  population, days)
    errors = ModelEvaluator().compare(I, predictions)
    write_model_comparison(os.path.join(paths["results"], "model_comparison.txt"),
                           errors, estimates)
    return {
        "checks": checks,
        "estimates": estimates,
        "errors": errors,
        "rows": len(processed),
        "matching_logs": processor.matching_logs,
        "anomalies": processor.anomalies,
    }


# ---------------------------------------------------------- analysis stage
def run_analysis(params, paths):
    sens_cfg = params["SENSITIVITY"]
    base = params["SEIR"]
    results_by_param = {}
    for name in sens_cfg["parameters"]:
        analysis = SensitivityAnalysis(name, sens_cfg["variation_range"])
        results_by_param[name] = analysis.run(base)
    write_sensitivity_outputs(
        os.path.join(paths["results"], "sensitivity_analysis.csv"),
        os.path.join(paths["results"], "sensitivity_analysis_summary.txt"),
        results_by_param,
        sens_cfg["variation_range"],
    )
    comparison = compare_latent_infectiousness(base)
    write_latent_comparison(os.path.join(paths["results"], "latent_period_comparison.txt"),
                            comparison)
    return {"sensitivity": results_by_param, "latent": comparison}


# ------------------------------------------------------------------ report
def build_sections(outputs, failures):
    sections = []
    real = outputs.get("real")
    if real:
        fit_lines = []
        for model_name, results in real["estimates"].items():
            if not results:
                fit_lines.append(f"{model_name}: estimation failed")
                continue
            fit_lines.append(
                f"{model_name}: " + ", ".join(
                    f"{r.parameter_name}={r.fitted_value:.5g} (se {r.error:.3g})" for r in results))
        sections.append(("Parameter estimation results", fit_lines))
        err_lines = [f"{e.model_name}: MSE={e.mse:.4g}, MAE={e.mae:.4g}" for e in real["errors"]]
        sections.append(("Model fit assessment and prediction accuracy", err_lines))
        best = ModelEvaluator.best_model(real["errors"])
        conclusion = (f"Best model by MSE: {best.model_name}" if best
                      else "No model could be compared.")
        sections.append(("Model comparison conclusions", [conclusion]))
        sections.append(("Data validation", DataValidator.summarize(real["checks"])))
        if real["anomalies"]:
            sections.append(("Data anomalies handled", real["anomalies"]))
    else:
        sections.append(("Real data modelling", ["Raw data not available; stage skipped."]))

    analysis = outputs.get("analysis")
    if analysis:
        lines = []
        for name, results in analysis["sensitivity"].items():
            elast = [r.elasticity for r in results if np.isfinite(r.elasticity)]
            if elast:
                lines.append(f"{name}: mean |elasticity of peak| = {np.mean(np.abs(elast)):.4f}")
        sections.append(("Sensitivity analysis results", lines))
        sections.append(("Latent period comparison", [analysis["latent"].conclusion]))

    iso = outputs.get("isolation")
    if iso:
        sections.append(("Isolation effectiveness",
                         [f"{k}: peak I={v['peak_I']:.2f} (day {v['peak_day']}), "
                          f"total infected={v['total_infected']:.2f}" for k, v in iso.items()]))

    spatial = outputs.get("spatial")
    if spatial:
        sections.append(("Spatial transmission with isolation strategies",
                         [f"{k}: peak I={v['peak_I']:.1f} (day {v['peak_day']}), "
                          f"total infected={v['total_infected']:.1f}, "
                          f"max isolated={v['max_isolated']:.0f}" for k, v in spatial.items()]))

    sir = outputs.get("sir")
    if sir:
        sections.append(("Edge-case parameter handling", sir["edge_cases"]))

    sections.append(("Stage failures", failures if failures else ["none"]))
    return sections


# -------------------------------------------------------------------- main
def run_pipeline(output_dir, raw_path, seed, skip_spatial=False, config_path=None):
    paths = build_output_paths(output_dir)
    ensure_output_dirs(paths)
    params = load_config(config_path) if config_path else default_parameters()
    save_config(os.path.join(paths["config"], "model_parameters.json"), params)
    np.random.seed(seed)

    failures = []
    outputs = {}
    outputs["sir"] = _stage("SIR", run_sir, failures, params, paths)
    _stage("SI", run_si, failures, params, paths)
    _stage("SEIR", run_seir, failures, params, paths)
    outputs["isolation"] = _stage("isolation", run_isolation, failures, params, paths)
    if not skip_spatial:
        outputs["spatial"] = _stage("spatial", run_spatial, failures, params, paths, seed)
    outputs["real"] = _stage("real data", run_real_data, failures, params, paths, raw_path)
    outputs["analysis"] = _stage("analysis", run_analysis, failures, params, paths)

    sections = build_sections(outputs, failures)
    write_analysis_summary(os.path.join(paths["reports"], "analysis_summary.txt"), sections)
    logger.info("Pipeline finished; outputs written to %s", output_dir)
    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--output-dir", default="output", help="directory for all outputs")
    parser.add_argument("--data", default=os.path.join("data", "epidemic_data.xlsx"),
                        help="Hubei COVID-19 Excel file")
    parser.add_argument("--seed", type=int, default=20240101, help="random seed")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial simulation")
    parser.add_argument("--config", default=None, help="optional JSON parameter file")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        failures = run_pipeline(args.output_dir, args.data, args.seed,
                                skip_spatial=args.skip_spatial, config_path=args.config)
    except OSError as exc:
        logger.error("Could not write outputs: %s", exc)
        return 2
    if failures:
        logger.warning("Completed with %d failed stage(s)", len(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
