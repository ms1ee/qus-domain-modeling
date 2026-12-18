"""Main entry point: runs every model, the data pipeline, evaluation and reporting.

Usage (from the project root):
    python src/main.py [--config config/model_parameters.json] [--data data/epidemic_data.xlsx]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

from config import (EPIDEMIC_DATA_FILE, FRAMES_DIR, IMAGES_DIR, PARAMETER_FILE,
                    PROCESSED_DIR, REPORTS_DIR, RESULTS_DIR, ensure_output_dirs,
                    load_parameters, save_parameters)
from data_processing import DataProcessor
from model_evaluation import (compare_isolation_strategies, compare_latent_infectiousness,
                              compare_models, run_sensitivity)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel, set_random_seed
from parameter_estimation import estimate_all, write_estimation_report
from report import write_analysis_summary, write_seir_summary
from visualization import (plot_isolation_comparison, plot_seir, plot_si, plot_sir,
                           plot_spatial_frame, plot_spatial_timeseries)

logger = logging.getLogger("covid_markov")

ISOLATION_STRATEGIES = {
    "no_isolation": (0.0, 0.0),
    "exposed_only": (1.0 / 5.0, 0.0),
    "infectious_only": (0.0, 1.0 / 3.0),
    "both": (1.0 / 5.0, 1.0 / 3.0),
}


def _safe(status: dict, name: str, func, *args, **kwargs):
    """Run one pipeline step; failures are logged and recorded, not raised."""
    try:
        value = func(*args, **kwargs)
        status[name] = "ok"
        return value
    except Exception:  # keep the pipeline running and report the failure
        logger.exception("Step '%s' failed", name)
        status[name] = "failed"
        return None


def _run_si(params: dict) -> dict:
    sim = SIModel(params["si"]).run_simulation()
    plot_si(sim, IMAGES_DIR / "SI_model_result.png")
    return sim


def _run_sir(params: dict) -> dict:
    model = SIRModel(params["sir"])
    sim = model.run_simulation()
    plot_sir(sim, IMAGES_DIR / "SIR_model_result.png")
    logger.info("SIR basic reproduction number R0 = %.3f", model.R0)
    return {"sim": sim, "R0": model.R0}


def _run_seir(params: dict) -> dict:
    model = SEIRModel(params["seir"])
    sim = model.run_simulation()
    plot_seir(sim, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(sim, model.N, PROCESSED_DIR / "seir_summary.txt")
    return sim


def _run_data(params: dict, data_path: Path) -> dict:
    processor = DataProcessor(population=params["population"],
                              latent_days=params["latent_days"])
    if not processor.load_raw_data(data_path):
        raise RuntimeError(f"raw data could not be loaded from {data_path}")
    processed = processor.compute_daily_compartments()
    issues = processor.validate_processed()
    for issue in issues:
        logger.warning("Consistency check: %s", issue)
    processor.save_processed(PROCESSED_DIR)
    estimates = estimate_all(processed, params["population"])
    write_estimation_report(estimates, RESULTS_DIR / "parameter_estimation.txt")
    comparison = compare_models(estimates, RESULTS_DIR / "model_comparison.txt")
    return {"processed": processed, "estimates": estimates,
            "comparison": comparison, "issues": issues,
            "quality": processor.quality_log}


def _run_isolation(params: dict) -> dict:
    iso_cfg = dict(params["isolation"])
    base_cfg = dict(iso_cfg, q=0.0, lambda_val=0.0, alpha=0.0, deltaH=0.0)
    baseline_model = IsolationSEIRModel(base_cfg)
    isolation_model = IsolationSEIRModel(iso_cfg)
    baseline = baseline_model.results()
    isolation = isolation_model.results()
    plot_isolation_comparison(baseline, isolation, IMAGES_DIR / "isolation_comparison.png")
    return {"baseline": baseline, "isolation": isolation}


def _run_spatial(params: dict) -> dict:
    spatial_cfg = dict(params["spatial"])
    interval = max(1, int(params["spatial_frame_interval"]))
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    grid = float(spatial_cfg["grid_size"])

    def save_frame(index: int, model: SpatialBrownianModel) -> None:
        if index % interval == 0:
            plot_spatial_frame(model.individuals, index, grid,
                               FRAMES_DIR / ("frame_%d.png" % index))

    set_random_seed(int(params["random_seed"]))
    model = SpatialBrownianModel(spatial_cfg)
    sim = model.run_simulation(frame_callback=save_frame)
    plot_spatial_timeseries(sim, IMAGES_DIR / "spatial_brownian_timeseries.png")
    strategies = compare_isolation_strategies(spatial_cfg, ISOLATION_STRATEGIES,
                                              int(params["random_seed"]),
                                              RESULTS_DIR / "spatial_isolation_strategies.txt")
    return {"sim": sim, "strategies": strategies}


def _run_sensitivity(params: dict) -> dict:
    return run_sensitivity(params["seir"], float(params["sensitivity"]["variation"]),
                           RESULTS_DIR / "sensitivity_analysis.csv",
                           RESULTS_DIR / "sensitivity_analysis_summary.txt")


def _run_latent(params: dict) -> dict:
    return compare_latent_infectiousness(params["seir"],
                                         float(params["latent_infectivity_comparison"]),
                                         RESULTS_DIR / "latent_period_comparison.txt")


def _fmt(values: dict) -> str:
    return ", ".join(f"{k}={v:.4g}" for k, v in values.items())


def build_sections(ctx: dict) -> list[tuple[str, list[str]]]:
    """Assemble the sections of output/reports/analysis_summary.txt."""
    sections: list[tuple[str, list[str]]] = []
    sections.append(("Pipeline status", [f"{k}: {v}" for k, v in ctx["status"].items()]))

    fit = []
    if ctx.get("sir"):
        fit.append(f"SIR basic reproduction number R0 = beta/gamma = {ctx['sir']['R0']:.3f}")
    if ctx.get("seir"):
        peak = float(np.max(ctx["seir"]["I"]))
        fit.append(f"SEIR R0 = {ctx['seir']['R0_basic']:.3f}, peak infectious = {peak:.1f}")
    if ctx.get("si"):
        fit.append(f"SI final infectious = {ctx['si']['I'][-1]:.1f} of "
                   f"{float(ctx['si']['S'][0] + ctx['si']['I'][0]):.0f}")
    sections.append(("Model fit assessment (simulated models)", fit))

    data_ctx = ctx.get("data")
    est_lines, pred_lines, qual_lines = [], [], []
    if data_ctx:
        for name in ("si", "sir", "seir"):
            est = data_ctx["estimates"].get(name)
            if est:
                est_lines.append(f"{name.upper()}: {_fmt(est['parameters'])}; "
                                 f"RMSE(I)={est['rmse'].get('I', float('nan')):.2f}")
            else:
                est_lines.append(f"{name.upper()}: estimation failed")
        for model, metrics in data_ctx["comparison"].items():
            pred_lines.append(f"{model}: " + "; ".join(
                f"{var} MSE={m['mse']:.2f} MAE={m['mae']:.2f}" for var, m in metrics.items()))
        if data_ctx["comparison"]:
            best = min(data_ctx["comparison"].items(),
                       key=lambda kv: kv[1].get("I", {}).get("mse", np.inf))[0]
            pred_lines.append(f"Best model on active cases I: {best}")
        qual_lines = list(data_ctx["quality"]) + list(data_ctx["issues"])
    else:
        est_lines.append("Real data unavailable; estimation skipped.")
    sections.append(("Parameter estimation results", est_lines))
    sections.append(("Prediction accuracy analysis", pred_lines))
    sections.append(("Data quality notes", qual_lines))

    sens = ctx.get("sensitivity")
    if sens:
        ranking = sorted(sens["elasticity"].items(),
                         key=lambda kv: -abs(np.nan_to_num(kv[1]["final_size"])))
        sens_lines = [f"{name}: elasticity(final size)={e['final_size']:.3f}"
                      for name, e in ranking]
        sections.append(("Sensitivity analysis results", sens_lines))
    else:
        sections.append(("Sensitivity analysis results", ["not available"]))

    comp_lines = []
    if ctx.get("latent"):
        for name, m in ctx["latent"].items():
            comp_lines.append(f"{name}: peak={m['peak_infected']:.1f}, "
                              f"final size={m['final_size']:.4f}")
    if ctx.get("isolation"):
        base = ctx["isolation"]["baseline"]
        iso = ctx["isolation"]["isolation"]
        comp_lines.append(f"Isolation: peak infectious {np.max(base['I']):.1f} -> "
                          f"{np.max(iso['I']):.1f}; final R {base['R'][-1]:.1f} -> "
                          f"{iso['R'][-1]:.1f}")
    if ctx.get("spatial"):
        for name, m in ctx["spatial"]["strategies"].items():
            comp_lines.append(f"Spatial {name}: total infected={m['total_infected']:.0f}, "
                              f"peak={m['peak_infected']:.0f}")
    sections.append(("Model comparison conclusions", comp_lines))
    return sections


def run_pipeline(params: dict, data_path: Path | str = EPIDEMIC_DATA_FILE) -> dict:
    """Execute every module of the project and write all outputs."""
    ensure_output_dirs()
    status: dict[str, str] = {}
    ctx: dict = {"status": status}
    seed = int(params["random_seed"])
    np.random.seed(seed)
    set_random_seed(seed)

    ctx["si"] = _safe(status, "SI model", _run_si, params)
    ctx["sir"] = _safe(status, "SIR model", _run_sir, params)
    ctx["seir"] = _safe(status, "SEIR model", _run_seir, params)
    ctx["data"] = _safe(status, "Data processing and estimation", _run_data, params,
                        Path(data_path))
    ctx["isolation"] = _safe(status, "Isolation SEIR model", _run_isolation, params)
    ctx["spatial"] = _safe(status, "Spatial Brownian model", _run_spatial, params)
    ctx["sensitivity"] = _safe(status, "Sensitivity analysis", _run_sensitivity, params)
    ctx["latent"] = _safe(status, "Latent-period comparison", _run_latent, params)

    sections = build_sections(ctx)
    _safe(status, "Analysis report", write_analysis_summary,
          REPORTS_DIR / "analysis_summary.txt", sections)
    return ctx


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian epidemic models")
    parser.add_argument("--config", default=str(PARAMETER_FILE),
                        help="JSON parameter file (created with defaults if missing)")
    parser.add_argument("--data", default=str(EPIDEMIC_DATA_FILE),
                        help="Hubei COVID-19 Excel file")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    params = load_parameters(args.config)
    if not Path(args.config).exists():
        save_parameters(params, args.config)
        logger.info("Wrote default parameters to %s", args.config)
    ctx = run_pipeline(params, args.data)
    failed = [k for k, v in ctx["status"].items() if v != "ok"]
    if failed:
        logger.warning("Completed with failed steps: %s", ", ".join(failed))
    else:
        logger.info("All steps completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
