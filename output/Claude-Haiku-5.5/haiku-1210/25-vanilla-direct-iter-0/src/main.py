"""Main entry point: runs all models, data analyses, evaluations and report generation."""

import argparse
import logging
import sys

import config as app_config
from data_processing import DataProcessor
from model_evaluation import (evaluate_model_predictions, run_isolation_comparison,
                              run_latent_period_comparison, run_sensitivity_analysis,
                              run_spatial_isolation_analysis, write_analysis_summary,
                              write_seir_summary, write_sensitivity_csv,
                              write_sensitivity_summary)
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.si_model import SIModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from validation import check_result_consistency
from visualization import (plot_isolation_comparison, plot_seir_result, plot_si_result,
                           plot_sir_result, plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("main")

SPATIAL_FOCUS = "full isolation (v1 + v2)"


def _step(name, func, ctx):
    """Run one pipeline step; failures are recorded and do not stop the others."""
    try:
        func(ctx)
    except Exception as exc:  # keep the remaining analyses running
        logger.exception("step '%s' failed: %s", name, exc)
        ctx["summary"].setdefault("errors", []).append(f"{name}: {exc}")


def sir_edge_case_report(base_cfg):
    """Feed invalid SIR configurations to the model and record the error messages."""
    cases = [
        ("gamma = 0", {"gamma": 0}),
        ("negative beta", {"beta": -0.05}),
        ("abnormal initial conditions", {"S0": 9000}),
        ("incorrect time parameter", {"days": -5}),
        ("abnormal population", {"N": 0}),
        ("out-of-range dt", {"dt": 2.0}),
    ]
    report = []
    for label, override in cases:
        cfg = dict(base_cfg)
        cfg.update(override)
        try:
            SIRModel(cfg).run_simulation()
            message = "accepted (unexpected)"
        except ValueError as exc:
            message = str(exc)
        logger.info("SIR edge case [%s]: %s", label, message)
        report.append((label, message))
    return report


def step_si(ctx):
    model = SIModel(ctx["params"]["si"])
    res = model.run_simulation()
    issues = check_result_consistency(res, model.N, ("S", "I"))
    plot_si_result(res, app_config.IMAGES_DIR / "SI_model_result.png")
    peak_idx = int(res["I"].argmax())
    ctx["summary"]["si"] = {"peak_I": float(res["I"].max()), "peak_day": peak_idx,
                            "final_I": float(res["I"][-1]), "final_S": float(res["S"][-1]),
                            "issues": issues}


def step_sir(ctx):
    cfg = ctx["params"]["sir"]
    ctx["summary"]["sir_edge_cases"] = sir_edge_case_report(cfg)
    model = SIRModel(cfg)
    res = model.run_simulation()
    issues = check_result_consistency(res, model.N, ("S", "I", "R"))
    plot_sir_result(res, app_config.IMAGES_DIR / "SIR_model_result.png",
                    model.basic_reproduction_number)
    ctx["summary"]["sir"] = {"R0": model.basic_reproduction_number,
                             "peak_I": float(res["I"].max()),
                             "peak_day": int(res["I"].argmax()),
                             "final_R": float(res["R"][-1]), "issues": issues}


def step_seir(ctx):
    cfg = ctx["params"]["seir"]
    model = SEIRModel(cfg)
    res = model.run_simulation()
    issues = check_result_consistency(res, model.N, ("S", "E", "I", "R"))
    plot_seir_result(res, app_config.IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(res, model.config, app_config.PROCESSED_DATA_DIR / "seir_summary.txt")
    peak_idx = int(res["I"].argmax())
    ctx["summary"]["seir"] = {"R0_basic": res["R0_basic"], "peak_I": float(res["I"].max()),
                              "peak_day": peak_idx,
                              "final_size": float(model.N - res["S"][-1]),
                              "issues": issues}


def step_data(ctx):
    processor = DataProcessor()
    path = ctx["args"].data
    loaded = processor.load_raw_data(path)
    if not loaded:
        logger.warning("real data unavailable at %s; data-based steps will be skipped", path)
        ctx["summary"]["data"] = {"loaded": False, "path": str(path),
                                  "mapping_accuracy": processor.mapping_accuracy,
                                  "log": processor.mapping_log}
        return
    population = ctx["params"]["data"]["population"]
    lag = ctx["params"]["data"]["incubation_lag_days"]
    daily = processor.compute_daily_series(population, lag)
    processor.save_standard_files(app_config.PROCESSED_DATA_DIR)
    ctx["daily"] = daily
    ctx["population"] = population
    ctx["summary"]["data"] = {"loaded": True, "path": str(path),
                              "mapping": processor.column_mapping,
                              "mapping_accuracy": processor.mapping_accuracy,
                              "integrity": processor.integrity_report,
                              "log": processor.mapping_log}


def step_estimation(ctx):
    if ctx.get("daily") is None:
        return
    estimator = ParameterEstimator(ctx["daily"], ctx["population"])
    fits = estimator.fit_all()
    write_estimation_report(fits, app_config.RESULTS_DIR / "parameter_estimation.txt",
                            data_description=ctx["summary"]["data"]["path"])
    ctx["fits"] = fits
    ctx["summary"]["fits"] = fits


def step_comparison(ctx):
    if ctx.get("daily") is None or not ctx.get("fits"):
        return
    comparison = evaluate_model_predictions(ctx["daily"], ctx["fits"],
                                            app_config.RESULTS_DIR / "model_comparison.txt")
    ctx["summary"]["comparison"] = comparison


def step_sensitivity(ctx):
    params = ctx["params"]
    rows = run_sensitivity_analysis(params["seir"],
                                    params["sensitivity"]["relative_changes"])
    write_sensitivity_csv(rows, app_config.RESULTS_DIR / "sensitivity_analysis.csv")
    ctx["summary"]["sensitivity"] = write_sensitivity_summary(
        rows, app_config.RESULTS_DIR / "sensitivity_analysis_summary.txt")


def step_latent(ctx):
    rows = run_latent_period_comparison(
        ctx["params"]["seir"],
        output_path=app_config.RESULTS_DIR / "latent_period_comparison.txt")
    ctx["summary"]["latent"] = rows


def step_isolation(ctx):
    result = run_isolation_comparison(ctx["params"]["isolation"])
    plot_isolation_comparison(result["before"], result["after"],
                              app_config.IMAGES_DIR / "isolation_comparison.png")
    ctx["summary"]["isolation"] = {
        "peak_reduction_pct": result["peak_reduction_pct"],
        "final_infected_reduction_pct": result["final_infected_reduction_pct"],
        "metrics": result["metrics"],
    }


def step_spatial(ctx):
    cfg = ctx["params"]["spatial"]
    rows, results = run_spatial_isolation_analysis(cfg)
    plot_spatial_timeseries({k: v["result"] for k, v in results.items()},
                            app_config.IMAGES_DIR / "spatial_brownian_timeseries.png",
                            focus_label=SPATIAL_FOCUS)
    focus_model = results[SPATIAL_FOCUS]["model"]
    frames = save_spatial_frames(focus_model.history, cfg["grid_size"],
                                 app_config.SPATIAL_FRAMES_DIR, every=5)
    logger.info("saved %d spatial frames", len(frames))
    ctx["summary"]["spatial"] = rows


def step_report(ctx):
    write_analysis_summary(app_config.REPORTS_DIR / "analysis_summary.txt", ctx["summary"])


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--data", default=str(app_config.RAW_DATA_FILE),
                        help="path to the Hubei COVID-19 Excel file")
    parser.add_argument("--config", default=str(app_config.CONFIG_FILE),
                        help="JSON parameter file (created with defaults if missing)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the full pipeline. Returns the process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    app_config.ensure_output_dirs()
    if not app_config.Path(args.config).exists():
        app_config.save_config(app_config.get_default_parameters(), args.config)
    params = app_config.load_config(args.config)

    ctx = {"params": params, "args": args, "summary": {}, "daily": None}
    steps = [
        ("SI model", step_si),
        ("SIR model", step_sir),
        ("SEIR model", step_seir),
        ("real data processing", step_data),
        ("parameter estimation", step_estimation),
        ("model comparison", step_comparison),
        ("sensitivity analysis", step_sensitivity),
        ("latent period comparison", step_latent),
        ("isolation comparison", step_isolation),
        ("spatial Brownian simulation", step_spatial),
        ("analysis report", step_report),
    ]
    for name, func in steps:
        logger.info("running: %s", name)
        _step(name, func, ctx)
    errors = ctx["summary"].get("errors", [])
    if errors:
        logger.warning("completed with %d issue(s); see analysis_summary.txt", len(errors))
        return 1
    logger.info("all steps completed; outputs written to %s", app_config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
