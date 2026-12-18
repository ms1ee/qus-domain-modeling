"""Main entry point: runs all models, data processing, evaluation and reports.

Usage (from the project root):
    python src/main.py [--config path/to/config.json]
"""
import argparse
import logging
import sys

import numpy as np

from app_config import (CONFIG_FILE, DATA_OUT_DIR, FRAMES_DIR, IMAGES_DIR,
                        RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR,
                        ensure_output_dirs, load_config, save_config)
from data_processing import DataProcessor
from model_evaluation import (compare_models, latent_period_comparison,
                              sensitivity_analysis, write_model_comparison)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_parameter_estimation
from plotting import (plot_isolation_comparison, plot_seir, plot_si, plot_sir,
                      plot_spatial_timeseries, save_spatial_frames)
from report import write_analysis_summary
from validation import check_parameter_ranges, check_series_consistency

logger = logging.getLogger("main")


def _write_seir_summary(result, path):
    """Write a short text summary of the SEIR run to output/data."""
    lines = [
        "SEIR model summary (PRD parameters unless configured otherwise)",
        f"Basic reproduction number beta/gamma: {result['R0_basic']:.4f}",
        f"Peak infectious: {float(np.max(result['I'])):.4f} on day "
        f"{int(np.argmax(result['I']))}",
        f"Final removed (R): {float(result['R'][-1]):.4f}",
        f"Final susceptible (S): {float(result['S'][-1]):.4f}",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def step_si(cfg, ctx):
    """SI model simulation and figure."""
    result = SIModel(cfg["si"]).run_simulation()
    plot_si(result, IMAGES_DIR / "SI_model_result.png")
    ctx["si"] = {"final_S": float(result["S"][-1]),
                 "final_I": float(result["I"][-1])}


def step_sir(cfg, ctx):
    """SIR model simulation, R0 and phase/time-series figure."""
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    plot_sir(result, IMAGES_DIR / "SIR_model_result.png")
    ctx["sir"] = {"R0": model.basic_reproduction_number,
                  "peak_I": float(np.max(result["I"])),
                  "final_R": float(result["R"][-1])}


def step_seir(cfg, ctx):
    """SEIR model simulation, figure and summary file."""
    result = SEIRModel(cfg["seir"]).run_simulation()
    plot_seir(result, IMAGES_DIR / "SEIR_model_result.png")
    _write_seir_summary(result, DATA_OUT_DIR / "seir_summary.txt")
    ctx["seir"] = {"R0": result["R0_basic"],
                   "peak_I": float(np.max(result["I"]))}


def step_data(cfg, ctx):
    """Load Hubei data, compute S, E, I, R and write standardized files."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        ctx["notes"].append(f"raw data unavailable at {RAW_DATA_FILE}; "
                            "data-driven steps were skipped")
        return
    population = cfg["data"]["population"]
    series, dates = processor.preprocess(population, cfg["data"]["latent_days"])
    ctx["series_issues"] = check_series_consistency(series, population)
    processor.save_processed(series, DATA_OUT_DIR)
    ctx["series"] = series
    ctx["dates"] = dates
    ctx["population"] = population


def step_estimation(cfg, ctx):
    """Fit SI, SIR and SEIR models to the observed data."""
    if "series" not in ctx:
        return
    estimator = ParameterEstimator(ctx["population"], ctx["series"],
                                   cfg["data"]["fit_dt"])
    fits = {}
    for name in ("SI", "SIR", "SEIR"):
        try:
            fits[name] = estimator.fit(name)
        except Exception as exc:  # keep fitting the remaining models
            logger.error("estimation of %s failed: %s", name, exc)
            ctx["errors"].append(f"estimation {name}: {exc}")
            fits[name] = None
    ctx["fits"] = fits
    write_parameter_estimation(fits, RESULTS_DIR / "parameter_estimation.txt")


def step_comparison(cfg, ctx):
    """Compute MSE and MAE of fitted models."""
    if "series" not in ctx or not ctx.get("fits"):
        return
    rows = compare_models(ctx["series"], ctx["fits"], ctx["population"],
                          cfg["data"]["fit_dt"])
    write_model_comparison(rows, RESULTS_DIR / "model_comparison.txt")
    ctx["comparison"] = rows


def step_sensitivity(cfg, ctx):
    """Sensitivity analysis of the SEIR model (fitted base if available)."""
    base = dict(cfg["seir"])
    if "series" in ctx:
        series = ctx["series"]
        base.update({"N": ctx["population"], "S0": float(series["S"][0]),
                     "E0": float(series["E"][0]), "I0": float(series["I"][0]),
                     "R0": float(series["R"][0]),
                     "days": len(series["S"]) - 1})
        fit = (ctx.get("fits") or {}).get("SEIR")
        if fit:
            base.update(fit["parameters"])
    ctx["sensitivity"] = sensitivity_analysis(
        base, RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt")


def step_isolation(cfg, ctx):
    """Isolation model with and without the isolation rate q."""
    iso_cfg = dict(cfg["isolation"])
    with_model = IsolationSEIRModel(iso_cfg)
    with_model.solve_ode()
    without_model = IsolationSEIRModel(dict(iso_cfg, q=0.0))
    without_model.solve_ode()
    with_res = with_model.as_dict()
    without_res = without_model.as_dict()
    plot_isolation_comparison(with_res, without_res,
                              IMAGES_DIR / "isolation_comparison.png")
    peak_with = float(np.max(with_res["I"]))
    peak_without = float(np.max(without_res["I"]))
    reduction = ((1.0 - peak_with / peak_without) * 100.0
                 if peak_without > 0 else 0.0)

    def cumulative(res):
        total = (res["S"] + res["E"] + res["I"] + res["Sq"] + res["Eq"]
                 + res["H"] + res["R"])
        return float((total - res["S"] - res["Sq"])[-1])

    ctx["isolation"] = {"peak_I_with": peak_with,
                        "peak_I_without": peak_without,
                        "peak_reduction_pct": reduction,
                        "cumulative_with": cumulative(with_res),
                        "cumulative_without": cumulative(without_res)}


def step_spatial(cfg, ctx):
    """Spatial Brownian simulation with and without isolation."""
    spatial_cfg = dict(cfg["spatial"])
    check_parameter_ranges(spatial_cfg, {"beta": (0.0, 1.0), "v1": (0.0, 1.0),
                                         "v2": (0.0, 1.0)})
    frame_interval = int(spatial_cfg.get("frame_interval", 5))
    iso_model = SpatialBrownianModel(dict(spatial_cfg, isolation_enabled=True))
    iso_hist = iso_model.run_simulation(frame_interval=frame_interval)
    plot_spatial_timeseries(iso_hist,
                            IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(iso_model.frames, FRAMES_DIR)

    no_model = SpatialBrownianModel(dict(spatial_cfg, isolation_enabled=False))
    no_hist = no_model.run_simulation()
    total = iso_model.num_individuals
    ctx["spatial"] = {
        "peak_I_with": float(np.max(iso_hist["I"])),
        "peak_I_without": float(np.max(no_hist["I"])),
        "ever_with": float(total - iso_hist["S"][-1]),
        "ever_without": float(total - no_hist["S"][-1]),
        "frames": len(frames),
    }


def step_latent(cfg, ctx):
    """Latent period infectiousness comparison."""
    ctx["latent"] = latent_period_comparison(
        cfg["seir"], RESULTS_DIR / "latent_period_comparison.txt")


def step_report(cfg, ctx):
    """Write the analysis summary report."""
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", ctx)


STEPS = (
    ("SI model", step_si),
    ("SIR model", step_sir),
    ("SEIR model", step_seir),
    ("data processing", step_data),
    ("parameter estimation", step_estimation),
    ("model comparison", step_comparison),
    ("sensitivity analysis", step_sensitivity),
    ("isolation model", step_isolation),
    ("spatial simulation", step_spatial),
    ("latent period comparison", step_latent),
    ("analysis report", step_report),
)


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion infectious disease models")
    parser.add_argument("--config", default=None,
                        help="optional JSON configuration file overriding defaults")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the full program. Returns 0 on success, 1 if any step failed."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config(args.config)
    ensure_output_dirs()
    save_config(cfg, CONFIG_FILE)
    ctx = {"config": cfg, "notes": [], "errors": []}
    for name, step in STEPS:
        try:
            step(cfg, ctx)
            logger.info("completed: %s", name)
        except Exception as exc:  # one failing module must not stop the rest
            logger.exception("step '%s' failed", name)
            ctx["errors"].append(f"{name}: {exc}")
    return 1 if ctx["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
