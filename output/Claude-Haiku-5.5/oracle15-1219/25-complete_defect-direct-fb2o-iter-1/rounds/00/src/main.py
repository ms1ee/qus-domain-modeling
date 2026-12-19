"""Main entry point: runs every model, the data pipeline and the evaluation.

Usage (from the project root)::

    python src/main.py

Outputs are written to ``output/`` (images, data, results, reports).
"""

import logging
import sys
import traceback
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import PROJECT_ROOT, load_config, save_config  # noqa: E402
from data_processing import (  # noqa: E402
    DataProcessor,
    check_result_consistency,
)
from model_evaluation import (  # noqa: E402
    compare_models,
    elasticities,
    latent_period_comparison,
    sensitivity_analysis,
    summarize_epidemic,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_all, initial_conditions  # noqa: E402
from reporting import (  # noqa: E402
    write_analysis_summary,
    write_latent_comparison,
    write_model_comparison,
    write_parameter_estimation,
    write_seir_summary,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_model_vs_data,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("covid_markov_main")

CONFIG_PATH = PROJECT_ROOT / "config" / "model_config.json"
FRAME_INTERVAL_DAYS = 5


def prepare_output_dirs(root=PROJECT_ROOT):
    """Create the output folder tree and return the important paths."""
    base = Path(root) / "output"
    dirs = {
        "base": base,
        "images": base / "images",
        "frames": base / "images" / "spatial_spread_frames",
        "data": base / "data",
        "results": base / "results",
        "reports": base / "reports",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def _safe_run(name, func, *args):
    """Run one pipeline step; log and swallow exceptions so others can proceed."""
    logger.info("=== %s ===", name)
    try:
        return func(*args)
    except Exception:
        logger.error("Step '%s' failed:\n%s", name, traceback.format_exc())
        return None


def run_si(config, dirs, ctx):
    """Simulate the SI model and plot it."""
    model = SIModel(config["si"])
    result = model.run_simulation()
    plot_si(result, dirs["images"] / "SI_model_result.png")
    ctx["si"] = result


def run_sir(config, dirs, ctx):
    """Simulate the SIR model, compute R0 and plot phase and time series."""
    model = SIRModel(config["sir"])
    result = model.run_simulation()
    plot_sir(result, dirs["images"] / "SIR_model_result.png")
    ctx["sir"] = result
    ctx["sir_R0"] = model.basic_reproduction_number
    logger.info("SIR basic reproduction number R0 = %.4f", model.basic_reproduction_number)


def run_seir(config, dirs, ctx):
    """Simulate the SEIR model and write its summary."""
    model = SEIRModel(config["seir"])
    result = model.run_simulation()
    plot_seir(result, dirs["images"] / "SEIR_model_result.png")
    write_seir_summary(result, model, dirs["data"] / "seir_summary.txt")
    ctx["seir"] = result
    ctx["seir_R0"] = result["R0_basic"]


def run_real_data(config, dirs, ctx):
    """Load, validate and preprocess the Hubei data; write S, E, I, R files."""
    processor = DataProcessor()
    data_path = PROJECT_ROOT / config["data_path"]
    if not processor.load_raw_data(data_path):
        logger.error("Real data unavailable: %s could not be loaded", data_path)
        return
    population = float(config["population"])
    processed = processor.preprocess(population, config["latent_days"])
    issues = check_result_consistency(processed, population)
    for issue in issues:
        logger.warning("Consistency check: %s", issue)
    processor.save_processed(dirs["data"])
    ctx["processed"] = processed
    ctx["population"] = population


def run_estimation(config, dirs, ctx):
    """Fit SI, SIR and SEIR to the real data and write the estimation report."""
    processed = ctx["processed"]
    population = ctx["population"]
    estimates = estimate_all(processed, population, si_r=config["si"]["r"])
    write_parameter_estimation(estimates, population,
                               dirs["results"] / "parameter_estimation.txt")
    ctx["estimates"] = estimates


def run_model_comparison(config, dirs, ctx):
    """Compare model predictions with observed cumulative cases."""
    processed = ctx["processed"]
    observed = processed["cumulative_confirmed"].to_numpy(float)
    predictions = {
        name: est["simulation"]["C"] for name, est in ctx["estimates"].items()
    }
    comparison = compare_models(observed, predictions)
    write_model_comparison(comparison, dirs["results"] / "model_comparison.txt")
    plot_model_vs_data(
        np.arange(len(observed)), observed, predictions,
        dirs["images"] / "model_vs_data.png",
    )
    ctx["comparison"] = comparison


def run_isolation(config, dirs, ctx):
    """Compare the seven-state model with and without isolation."""
    iso_cfg = dict(config["isolation"])
    baseline_cfg = dict(iso_cfg)
    baseline_cfg["q"] = 0.0
    baseline_cfg["lambda_val"] = 0.0

    baseline_model = IsolationSEIRModel(baseline_cfg)
    baseline_model.solve_ode()
    iso_model = IsolationSEIRModel(iso_cfg)
    iso_model.solve_ode()
    baseline = baseline_model.to_dict()
    isolated = iso_model.to_dict()

    plot_isolation_comparison(baseline, isolated, dirs["images"] / "isolation_comparison.png")

    peak_base = float(np.max(baseline["I"]))
    peak_iso = float(np.max(isolated["I"]))
    reduction = 100.0 * (peak_base - peak_iso) / peak_base if peak_base > 0 else 0.0
    ctx["isolation"] = {
        "peak_base": peak_base,
        "peak_iso": peak_iso,
        "peak_reduction_pct": reduction,
        "final_base": float(iso_cfg["N"] - baseline["S"][-1]),
        "final_iso": float(iso_cfg["N"] - isolated["S"][-1]),
    }


def run_spatial(config, dirs, ctx):
    """Run the spatial model under four isolation strategies and save outputs."""
    base_cfg = config["spatial"]
    v1 = base_cfg["v1"]
    v2 = base_cfg["v2"]
    scenarios = {
        "no isolation": (0.0, 0.0),
        "exposed isolation only": (v1, 0.0),
        "infectious isolation only": (0.0, v2),
        "full isolation": (v1, v2),
    }
    histories = {}
    summary = {}
    for name, (rate_e, rate_i) in scenarios.items():
        cfg = dict(base_cfg)
        cfg["v1"] = rate_e
        cfg["v2"] = rate_i
        cfg["seed"] = config["random_seed"]
        history = SpatialBrownianModel(cfg).run_simulation()
        histories[name] = history
        total = int(cfg["num_individuals"] - history["S"][-1])
        summary[name] = {
            "peak_I": float(np.max(history["I"])),
            "total_infected": float(total),
        }
        logger.info("Spatial scenario '%s': peak I = %d", name, int(np.max(history["I"])))

    plot_spatial_timeseries(histories, dirs["images"] / "spatial_brownian_timeseries.png")
    save_spatial_frames(
        histories["full isolation"]["snapshots"],
        dirs["frames"],
        FRAME_INTERVAL_DAYS,
        base_cfg["grid_size"],
    )
    ctx["spatial"] = summary


def run_evaluation(config, dirs, ctx):
    """Run sensitivity and latent-period analyses and write their results."""
    population = config["sir"]["N"]
    sir_base = dict(config["sir"])
    seir_base = dict(config["seir"])
    if "processed" in ctx and "SIR" in ctx.get("estimates", {}):
        processed = ctx["processed"]
        pop = ctx["population"]
        s0, e0, i0, r0 = initial_conditions(processed, pop)
        est_sir = ctx["estimates"]["SIR"]["parameters"]
        sir_base = {
            "N": pop, "beta": est_sir["beta"], "gamma": est_sir["gamma"],
            "S0": s0, "I0": i0, "R0": r0,
            "days": config["sir"]["days"], "dt": config["sir"]["dt"],
        }
        population = pop
    if "processed" in ctx and "SEIR" in ctx.get("estimates", {}):
        processed = ctx["processed"]
        pop = ctx["population"]
        s0, e0, i0, r0 = initial_conditions(processed, pop)
        est_seir = ctx["estimates"]["SEIR"]["parameters"]
        seir_base = {
            "N": pop, "beta": est_seir["beta"], "sigma": est_seir["sigma"],
            "gamma": est_seir["gamma"], "S0": s0, "E0": e0, "I0": i0, "R0": r0,
            "days": config["seir"]["days"], "dt": config["seir"]["dt"],
            "E_infectiousness": 0.0,
        }

    rows = sensitivity_analysis(sir_base, seir_base)
    write_sensitivity_csv(rows, dirs["results"] / "sensitivity_analysis.csv")
    elas = elasticities(rows)
    write_sensitivity_summary(elas, dirs["results"] / "sensitivity_analysis_summary.txt")
    ctx["elasticities"] = elas

    latent = latent_period_comparison(seir_base)
    write_latent_comparison(latent, dirs["results"] / "latent_period_comparison.txt")
    ctx["latent"] = latent
    logger.info("Sensitivity and latent-period analyses complete (N=%s)", population)


def run_report(config, dirs, ctx):
    """Write the final analysis summary report."""
    write_analysis_summary(dirs["reports"] / "analysis_summary.txt", ctx)


def main(argv=None):
    """Run the complete pipeline.

    Returns
    -------
    int
        Process exit code (0 on completion).
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    dirs = prepare_output_dirs()
    config = load_config(CONFIG_PATH)
    if not CONFIG_PATH.exists():
        save_config(config, CONFIG_PATH)

    if config["random_seed"] is not None:
        np.random.seed(config["random_seed"])

    ctx = {}
    _safe_run("SI model", run_si, config, dirs, ctx)
    _safe_run("SIR model", run_sir, config, dirs, ctx)
    _safe_run("SEIR model", run_seir, config, dirs, ctx)
    _safe_run("Real data preprocessing", run_real_data, config, dirs, ctx)
    if "processed" in ctx:
        _safe_run("Parameter estimation", run_estimation, config, dirs, ctx)
    if "processed" in ctx and ctx.get("estimates"):
        _safe_run("Model comparison", run_model_comparison, config, dirs, ctx)
    _safe_run("Isolation SEIR model", run_isolation, config, dirs, ctx)
    _safe_run("Spatial Brownian model", run_spatial, config, dirs, ctx)
    _safe_run("Sensitivity and latent period", run_evaluation, config, dirs, ctx)
    _safe_run("Analysis summary", run_report, config, dirs, ctx)

    logger.info("Pipeline finished. Outputs written to %s", dirs["base"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
