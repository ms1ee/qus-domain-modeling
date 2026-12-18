"""Main entry point.

Runs the classic SI/SIR/SEIR models, the Hubei real-data pipeline (parameter
estimation and model comparison), sensitivity and latent-period analyses, the
isolation SEIR model, the Brownian spatial model and the analysis report.

Usage:
    python src/main.py [--config config/model_config.json] [--skip-spatial]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

import config  # noqa: E402
import data_processing  # noqa: E402
import model_evaluation  # noqa: E402
import parameter_estimation  # noqa: E402
import reporting  # noqa: E402
import visualization  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (  # noqa: E402
    SpatialBrownianModel,
    compare_isolation_strategies,
)

logger = logging.getLogger("main")


def _safe(name, func, status):
    """Run one pipeline step; record its status and keep going on failure."""
    try:
        value = func()
        status[name] = "ok"
        return value
    except Exception as exc:  # isolate failures of individual steps
        logger.error("step '%s' failed: %s", name, exc)
        status[name] = f"failed: {exc}"
        return None


def write_seir_summary(result, model, path):
    """Write key statistics of the SEIR run to output/data/seir_summary.txt."""
    peak = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"N = {model.N}",
        f"beta = {model.beta}, r = {model.r}, sigma = {model.sigma}, gamma = {model.gamma}",
        f"R0 (beta*r/gamma) = {result['R0_basic']:.4f}",
        f"Peak infectious = {result['I'][peak]:.2f} on day {peak}",
        f"Final recovered = {result['R'][-1]:.2f}",
        f"Final susceptible = {result['S'][-1]:.2f}",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def run_classic_models(params):
    """SI, SIR and SEIR simulations with their figures."""
    context = {}
    si_result = SIModel(params["si"]).run_simulation()
    visualization.plot_si(si_result, os.path.join(config.IMAGES_DIR, "SI_model_result.png"))

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    visualization.plot_sir(sir_result, os.path.join(config.IMAGES_DIR, "SIR_model_result.png"))
    context["sir_R0"] = sir_model.basic_reproduction_number

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    visualization.plot_seir(seir_result, os.path.join(config.IMAGES_DIR, "SEIR_model_result.png"))
    write_seir_summary(seir_result, seir_model, os.path.join(config.PROCESSED_DIR, "seir_summary.txt"))
    context["seir_R0"] = seir_result["R0_basic"]
    return context


def run_real_data(params):
    """Load, check and preprocess the Hubei data; write s/i/r/e files."""
    data_processing.backup_file(config.RAW_DATA_FILE, config.BACKUP_DIR)
    processor = data_processing.DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        raise RuntimeError(f"cannot load raw data from {config.RAW_DATA_FILE}")
    processor.check_integrity()
    processor.preprocess(params["population"])
    processor.save_processed(config.PROCESSED_DIR)
    logger.info("column mapping accuracy: %.0f%%", 100.0 * processor.mapping_accuracy)
    return processor


def run_estimation(processor):
    """Fit SI, SIR and SEIR models to the real data."""
    observed = {name: processor.get_series(name) for name in ("S", "E", "I", "R")}
    results = parameter_estimation.estimate_all(processor.population, observed)
    parameter_estimation.save_estimation_report(
        results, os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"))
    return results, observed


def run_comparison(processor, observed):
    """Out-of-sample prediction error comparison."""
    results = model_evaluation.compare_models(processor.population, observed)
    model_evaluation.save_model_comparison(results, os.path.join(config.RESULTS_DIR, "model_comparison.txt"))
    return results


def run_sensitivity(params):
    """SEIR parameter sensitivity analysis."""
    df, indices = model_evaluation.run_sensitivity_analysis(params["seir"])
    model_evaluation.save_sensitivity_results(
        df, indices,
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    return indices


def run_latent(params):
    """Latent-period infectiousness comparison."""
    rows = model_evaluation.run_latent_period_comparison(params["seir"])
    model_evaluation.save_latent_period_comparison(
        rows, os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt"))
    return rows


def run_isolation(params):
    """Isolation SEIR model compared with a baseline without isolation measures."""
    isolated = IsolationSEIRModel(params["isolation"])
    iso_result = isolated.solve_ode()
    baseline_cfg = dict(params["isolation"])
    baseline_cfg.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    baseline = IsolationSEIRModel(baseline_cfg)
    base_result = baseline.solve_ode()
    visualization.plot_isolation_comparison(
        base_result, iso_result, os.path.join(config.IMAGES_DIR, "isolation_comparison.png"))
    peak_base = float(np.max(base_result["I"]))
    peak_iso = float(np.max(iso_result["I"]))
    reduction = 100.0 * (1.0 - peak_iso / peak_base) if peak_base > 0 else float("nan")
    return {"peak_baseline": peak_base, "peak_isolated": peak_iso, "peak_reduction_pct": reduction}


def run_spatial(params, seed):
    """Spatial Brownian model: timeseries, animation frames and isolation strategies."""
    np.random.seed(seed)
    model = SpatialBrownianModel(params["spatial"])
    history = model.run_simulation()
    visualization.plot_spatial_timeseries(
        history, os.path.join(config.IMAGES_DIR, "spatial_brownian_timeseries.png"))
    os.makedirs(config.SPATIAL_FRAMES_DIR, exist_ok=True)
    for index, snapshot in enumerate(model.snapshots):
        visualization.plot_spatial_frame(
            snapshot, model.grid_size,
            os.path.join(config.SPATIAL_FRAMES_DIR, f"frame_{index}.png"),
            title=f"Day {snapshot['day']}")
    strategies = compare_isolation_strategies(params["spatial"], seed=seed)
    peak_index = int(np.argmax(history["I"]))
    summary = {
        "peak_infected": float(history["I"][peak_index]),
        "peak_day": peak_index,
        "total_infected": float(model.num_individuals - history["S"][-1]),
        "frames": len(model.snapshots),
    }
    return summary, strategies


def main(argv=None):
    parser = argparse.ArgumentParser(description="Infectious disease models with Brownian motion")
    parser.add_argument("--config", default=config.CONFIG_FILE, help="JSON parameter file")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config.ensure_directories()
    params = config.load_parameters(args.config)
    config.save_parameters(params, args.config)
    seed = int(params["random_seed"])
    np.random.seed(seed)

    status = {}
    ctx = {"status": status}

    classic = _safe("classic models (SI/SIR/SEIR)", lambda: run_classic_models(params), status)
    if classic:
        ctx["classic"] = classic

    processor = _safe("real data preprocessing", lambda: run_real_data(params), status)
    if processor is not None:
        estimation = _safe("parameter estimation",
                           lambda: run_estimation(processor), status)
        if estimation:
            ctx["estimation"], observed = estimation
            comparison = _safe("model comparison", lambda: run_comparison(processor, observed), status)
            if comparison:
                ctx["comparison"] = comparison

    indices = _safe("sensitivity analysis", lambda: run_sensitivity(params), status)
    if indices:
        ctx["sensitivity_indices"] = indices

    latent = _safe("latent period comparison", lambda: run_latent(params), status)
    if latent:
        ctx["latent"] = latent

    isolation = _safe("isolation SEIR model", lambda: run_isolation(params), status)
    if isolation:
        ctx["isolation"] = isolation

    if not args.skip_spatial:
        spatial = _safe("spatial Brownian model", lambda: run_spatial(params, seed), status)
        if spatial:
            ctx["spatial"], ctx["strategies"] = spatial

    _safe("analysis summary",
          lambda: reporting.write_analysis_summary(
              ctx, os.path.join(config.REPORTS_DIR, "analysis_summary.txt")), status)

    failed = [step for step, state in status.items() if state != "ok"]
    logger.info("run finished; %d step(s) failed", len(failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
