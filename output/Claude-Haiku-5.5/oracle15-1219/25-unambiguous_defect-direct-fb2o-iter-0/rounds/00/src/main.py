"""Main entry point: runs every model, the data pipeline and the analyses.

Usage:
    python src/main.py [--config config/model_config.json] [--skip-spatial] [--seed N]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import config as cfg  # noqa: E402
import model_evaluation as me  # noqa: E402
import parameter_estimation as pe  # noqa: E402
import reporting  # noqa: E402
import validation  # noqa: E402
import visualization as viz  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel, set_seed  # noqa: E402
from utils import backup_file, ensure_dir, setup_logging  # noqa: E402

logger = logging.getLogger("main")


def run_step(name, status, func, *args):
    """Run one pipeline step; failures are logged and the pipeline continues."""
    logger.info("=== %s ===", name)
    try:
        value = func(*args)
        status[name] = "ok"
        return value
    except Exception as exc:  # noqa: BLE001 - keep the pipeline running
        logger.exception("Step '%s' failed: %s", name, exc)
        status[name] = f"failed: {exc}"
        return None


def run_si(params):
    """SI model: simulate, check and plot."""
    model = SIModel(params["si"])
    result = model.run_simulation()
    validation.check_result_consistency("SI", result, model.N, ("S", "I"))
    viz.plot_si(result, os.path.join(cfg.IMAGES_DIR, "SI_model_result.png"))
    return result


def run_sir(params):
    """SIR model: simulate, plot, and demonstrate handling of invalid parameters."""
    base = params["sir"]
    model = SIRModel(base)
    result = model.run_simulation()
    validation.check_result_consistency("SIR", result, model.N, ("S", "I", "R"))
    viz.plot_sir(result, os.path.join(cfg.IMAGES_DIR, "SIR_model_result.png"))
    r0 = model.basic_reproduction_number()
    logger.info("SIR basic reproduction number R0 = beta/gamma = %.4f", r0)

    edge_cases = {
        "zero recovery rate": {"gamma": 0.0},
        "negative transmission rate": {"beta": -0.05},
    }
    handled = {}
    for label, override in edge_cases.items():
        try:
            SIRModel(dict(base, **override)).run_simulation()
            handled[label] = "accepted"
        except ValueError as exc:
            logger.warning("Invalid SIR input (%s) handled: %s", label, exc)
            handled[label] = f"rejected: {exc}"
    return {"R0": r0, "edge_cases": handled, "result": result}


def run_seir(params):
    """SEIR model: simulate, plot and write the summary file."""
    model = SEIRModel(params["seir"])
    result = model.run_simulation()
    validation.check_result_consistency("SEIR", result, model.N, ("S", "E", "I", "R"))
    viz.plot_seir(result, os.path.join(cfg.IMAGES_DIR, "SEIR_model_result.png"))
    metrics = me.seir_metrics(result, model.N)
    from reporting import write_seir_summary

    write_seir_summary(os.path.join(cfg.PROCESSED_DIR, "seir_summary.txt"), result, metrics)
    return {"metrics": metrics, "N": model.N, "R0_basic": result["R0_basic"]}


def run_real_data(params):
    """Load the Excel data, back it up, derive S, E, I, R and save the text files."""
    dp = DataProcessor()
    if not dp.load_raw_data(cfg.RAW_DATA_FILE):
        raise RuntimeError(f"could not load {cfg.RAW_DATA_FILE}")
    backup = backup_file(cfg.RAW_DATA_FILE, cfg.BACKUP_DIR)
    if backup:
        logger.info("Raw data backed up to %s", backup)
    for issue in validation.check_dataframe_integrity(dp.raw_data):
        logger.warning("Data integrity issue: %s", issue)
    data_cfg = params["data"]
    processed = dp.preprocess(population=data_cfg["population"], latent_days=data_cfg["latent_days"])
    for issue in validation.check_processed_frame(processed, data_cfg["population"]):
        logger.warning("Processed data issue: %s", issue)
    dp.save_processed(cfg.PROCESSED_DIR)
    return processed


def run_estimation(params, processed):
    """Fit SI, SIR and SEIR models to the real data."""
    N = params["data"]["population"]
    I = processed["I"].to_numpy(dtype=float)
    R = processed["R"].to_numpy(dtype=float)
    E = processed["E"].to_numpy(dtype=float)
    fitters = {
        "SI": lambda: pe.fit_si(I, N),
        "SIR": lambda: pe.fit_sir(I, R, N),
        "SEIR": lambda: pe.fit_seir(I, R, N, E),
    }
    results = {}
    for name, fitter in fitters.items():
        try:
            results[name] = fitter()
            logger.info("%s fit: %s", name, results[name]["values"])
        except Exception as exc:  # noqa: BLE001 - one failed fit must not stop others
            logger.error("Parameter estimation for %s failed: %s", name, exc)
            results[name] = None
    pe.write_parameter_estimation(results, os.path.join(cfg.RESULTS_DIR, "parameter_estimation.txt"))
    return results


def run_comparison(params, processed, fits):
    """Compare prediction accuracy of the fitted models."""
    N = params["data"]["population"]
    arrays = {
        "I": processed["I"].to_numpy(dtype=float),
        "R": processed["R"].to_numpy(dtype=float),
        "E": processed["E"].to_numpy(dtype=float),
    }
    return me.compare_models(arrays, N, fits, os.path.join(cfg.RESULTS_DIR, "model_comparison.txt"))


def run_isolation(params):
    """Isolation SEIR: baseline without isolation versus with isolation."""
    base = dict(params["isolation"])
    baseline_cfg = dict(base, q=0.0, lambda_val=0.0, deltaH=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(base)
    isolated.solve_ode()
    b = baseline.get_results()
    s = isolated.get_results()
    validation.check_result_consistency(
        "Isolation SEIR (baseline)", b, baseline.N, ("S", "E", "I", "Sq", "Eq", "H", "R")
    )
    validation.check_result_consistency(
        "Isolation SEIR (isolated)", s, isolated.N, ("S", "E", "I", "Sq", "Eq", "H", "R")
    )
    viz.plot_isolation_comparison(b, s, os.path.join(cfg.IMAGES_DIR, "isolation_comparison.png"))
    return {
        "peak_I_baseline": float(b["I"].max()),
        "peak_I_isolated": float(s["I"].max()),
        "total_baseline": float(baseline.N - b["S"][-1]),
        "total_isolated": float(isolated.N - s["S"][-1]),
    }


def run_spatial(params):
    """Spatial Brownian model with frames, time series and isolation-effect analysis."""
    spatial_cfg = dict(params["spatial"])
    interval = max(1, int(spatial_cfg.get("frame_interval", 1)))

    def frame_callback(step, model):
        if step % interval == 0:
            viz.save_spatial_frame(model, step, cfg.FRAMES_DIR)

    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(frame_callback=frame_callback)
    validation.check_result_consistency(
        "Spatial model", result, model.num_individuals, ("S", "E", "I", "R")
    )
    viz.plot_spatial_timeseries(result, os.path.join(cfg.IMAGES_DIR, "spatial_brownian_timeseries.png"))
    effect = me.spatial_isolation_effect(spatial_cfg, seeds=spatial_cfg.get("comparison_seeds", 3))
    return {"peak_I": float(result["I"].max()), "effect": effect}


def run_sensitivity(params):
    """Sensitivity analysis of the SEIR model."""
    factors = params["sensitivity"]["factors"]
    return me.run_sensitivity_analysis(
        params["seir"],
        factors,
        os.path.join(cfg.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(cfg.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )


def run_latent(params):
    """Latent-period infectiousness comparison."""
    seir_cfg = params["seir"]
    return me.latent_period_comparison(
        seir_cfg,
        seir_cfg.get("latent_infectivity_alt", 0.5),
        os.path.join(cfg.RESULTS_DIR, "latent_period_comparison.txt"),
    )


def run_report(status, context):
    """Write the analysis summary report."""
    return reporting.write_analysis_summary(
        os.path.join(cfg.REPORTS_DIR, "analysis_summary.txt"), context, status
    )


def build_argument_parser():
    parser = argparse.ArgumentParser(description="Epidemic model pipeline")
    parser.add_argument("--config", default=cfg.CONFIG_FILE, help="JSON parameter file")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    parser.add_argument("--seed", type=int, default=None, help="override the spatial random seed")
    return parser


def main(argv=None):
    """Run the complete pipeline and return a process exit code."""
    args = build_argument_parser().parse_args(argv)
    for directory in cfg.ALL_DIRECTORIES:
        ensure_dir(directory)
    setup_logging(cfg.RUN_LOG_FILE)
    params = cfg.load_parameters(args.config)
    if args.seed is not None:
        params["spatial"]["seed"] = args.seed
        set_seed(args.seed)

    status = {}
    context = {}

    context["sir"] = run_step("SI model", status, run_si, params) and None or None
    sir_info = run_step("SIR model", status, run_sir, params)
    if sir_info:
        context["sir"] = {"R0": sir_info["R0"]}
    context["seir"] = run_step("SEIR model", status, run_seir, params)

    processed = run_step("Real data preprocessing", status, run_real_data, params)
    if processed is not None:
        fits = run_step("Parameter estimation", status, run_estimation, params, processed)
        context["fits"] = fits or {}
        comparison = run_step("Model comparison", status, run_comparison, params, processed, fits or {})
        context["comparison"] = comparison
    else:
        status["Parameter estimation"] = "skipped (no processed data)"
        status["Model comparison"] = "skipped (no processed data)"

    context["isolation"] = run_step("Isolation SEIR", status, run_isolation, params)

    if args.skip_spatial:
        status["Spatial Brownian model"] = "skipped (--skip-spatial)"
    else:
        context["spatial"] = run_step("Spatial Brownian model", status, run_spatial, params)

    context["sensitivity"] = run_step("Sensitivity analysis", status, run_sensitivity, params)
    context["latent"] = run_step("Latent period comparison", status, run_latent, params)
    run_step("Analysis report", status, run_report, status, context)

    failures = [name for name, state in status.items() if str(state).startswith("failed")]
    logger.info("Pipeline finished. %d step(s) failed.", len(failures))
    for name, state in status.items():
        logger.info("  %s: %s", name, state)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
