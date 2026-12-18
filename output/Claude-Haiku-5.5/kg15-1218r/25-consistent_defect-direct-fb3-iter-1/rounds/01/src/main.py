"""Main entry point: runs every model, the data pipeline, the evaluation and writes outputs.

Usage:  python src/main.py
"""

from __future__ import annotations

import logging
import sys
from typing import Callable, Dict, List

import numpy as np

import config as cfg
import model_evaluation as evaluation
import visualization as viz
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir, write_estimation_report

logger = logging.getLogger("main")


def setup_logging() -> None:
    """Log to the console and to output/reports/run_log.txt."""
    cfg.ensure_output_dirs()
    handlers = [logging.StreamHandler(sys.stdout),
                logging.FileHandler(cfg.REPORTS_DIR / "run_log.txt", mode="w", encoding="utf-8")]
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=handlers, force=True)


def demonstrate_parameter_validation() -> None:
    """Feed anomalous SIR parameters to the validator and log the error messages."""
    bad_cases: List[dict] = [
        {"beta": -0.1},
        {"gamma": -0.1},
        {"N": 0},
        {"days": 0},
        {"dt": 2.0},
        {"S0": 5000},
        {"I0": -1},
        {"gamma": 0.0},
    ]
    for case in bad_cases:
        try:
            SIRModel({**cfg.SIR_CONFIG, **case}).run_simulation()
            logger.info("Parameters %s accepted", case)
        except ValueError as exc:
            logger.info("Validation rejected %s: %s", case, exc)


def run_classic_models(context: dict) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    demonstrate_parameter_validation()

    si = SIModel(cfg.SI_CONFIG).run_simulation()
    viz.plot_si(si, cfg.IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(cfg.SIR_CONFIG)
    sir = sir_model.run_simulation()
    logger.info("SIR basic reproduction number R0 = %.3f",
                sir_model.basic_reproduction_number())
    viz.plot_sir(sir, cfg.IMAGES_DIR / "SIR_model_result.png")

    seir_model = SEIRModel(cfg.SEIR_CONFIG)
    seir = seir_model.run_simulation()
    viz.plot_seir(seir, cfg.IMAGES_DIR / "SEIR_model_result.png")
    peak_idx = int(np.argmax(seir["I"]))
    summary_lines = [
        "SEIR model summary",
        "=" * 30,
        f"Population N: {seir_model.N:g}",
        f"Basic reproduction number R0: {seir['R0_basic']:.4f}",
        f"Peak infectious: {seir['I'][peak_idx]:.2f} on day {peak_idx}",
        f"Final removed R: {seir['R'][-1]:.2f}",
        f"Final susceptible S: {seir['S'][-1]:.2f}",
    ]
    evaluation.write_lines(cfg.PROCESSED_DATA_DIR / "seir_summary.txt", summary_lines)
    context["seir"] = seir
    context["seir_N"] = seir_model.N


def run_data_pipeline(context: dict) -> None:
    """Load the epidemic workbook, derive S/E/I/R and estimate parameters."""
    processor = DataProcessor()
    if not processor.load_raw_data(cfg.EPIDEMIC_DATA_FILE):
        raise RuntimeError(f"Could not load epidemic data from {cfg.EPIDEMIC_DATA_FILE}")
    processor.save_raw_csv(cfg.PROCESSED_DATA_DIR / "raw_data.csv")
    processor.write_match_log(cfg.RESULTS_DIR / "column_matching_log.txt")
    processed = processor.preprocess(cfg.HUBEI_POPULATION, cfg.LATENT_DAYS)
    processor.save_processed(cfg.PROCESSED_DATA_DIR)

    sir_fit = fit_sir(processed)
    seir_fit = fit_seir(processed)
    write_estimation_report([sir_fit, seir_fit], cfg.RESULTS_DIR / "parameter_estimation.txt")

    context.update(processed=processed, sir_fit=sir_fit, seir_fit=seir_fit,
                   integrity=processor.integrity_issues,
                   mapping_accuracy=processor.mapping_accuracy)


def run_isolation_model(context: dict) -> None:
    """Seven-state isolation SEIR with and without isolation."""
    with_model = IsolationSEIRModel(cfg.ISOLATION_CONFIG)
    with_model.solve_ode()
    without_model = IsolationSEIRModel({**cfg.ISOLATION_CONFIG, "q": 0.0})
    without_model.solve_ode()

    def pack(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
        return {"time": model.time, "I": model.I, "H": model.H, "R": model.R,
                "Sq": model.Sq, "Eq": model.Eq}

    viz.plot_isolation_comparison(pack(with_model), pack(without_model),
                                  cfg.IMAGES_DIR / "isolation_comparison.png")
    peak_with, peak_without = float(with_model.I.max()), float(without_model.I.max())
    reduction = (peak_without - peak_with) / peak_without * 100.0 if peak_without > 0 else 0.0
    context["isolation"] = {
        "peak_I_with": peak_with,
        "peak_I_without": peak_without,
        "peak_reduction_percent": reduction,
        "final_R_with": float(with_model.R[-1]),
        "final_R_without": float(without_model.R[-1]),
    }
    logger.info("Isolation reduces peak infectious by %.2f%%", reduction)


def run_spatial_model(context: dict) -> None:
    """Spatial Brownian simulation, animation frames, and isolation strategy comparison."""
    np.random.seed(cfg.RANDOM_SEED)
    model = SpatialBrownianModel(cfg.SPATIAL_CONFIG)
    result = model.run_simulation()
    viz.plot_spatial_timeseries(result, cfg.IMAGES_DIR / "spatial_brownian_timeseries.png")
    last_day = len(model.history) - 1
    for day, (positions, codes, isolated) in enumerate(model.history):
        if day % cfg.SPATIAL_FRAME_INTERVAL == 0 or day == last_day:
            viz.save_spatial_frame(positions, codes, isolated, day, model.grid_size,
                                   cfg.SPATIAL_FRAMES_DIR / f"frame_{day}.png")

    strategy_lines = ["Spatial isolation strategy comparison", "=" * 45,
                      f"Replicates per strategy: {cfg.SPATIAL_REPLICATES}"]
    strategy_summary = {}
    for name, overrides in cfg.SPATIAL_STRATEGIES.items():
        peaks, totals = [], []
        for rep in range(cfg.SPATIAL_REPLICATES):
            np.random.seed(cfg.RANDOM_SEED + rep)
            run_model = SpatialBrownianModel({**cfg.SPATIAL_CONFIG, **overrides})
            res = run_model.run_simulation()
            peaks.append(float(res["I"].max()))
            totals.append(float(run_model.num_individuals - res["S"][-1]))
        strategy_summary[name] = {"peak_I_mean": float(np.mean(peaks)),
                                  "total_infected_mean": float(np.mean(totals))}
        strategy_lines.append(
            f"{name} (v1={overrides['v1']:.3f}, v2={overrides['v2']:.3f}): "
            f"peak I mean={np.mean(peaks):.2f} (sd {np.std(peaks):.2f}), "
            f"total infected mean={np.mean(totals):.2f} (sd {np.std(totals):.2f})")
    base = strategy_summary["no_isolation"]["total_infected_mean"]
    for name, data in strategy_summary.items():
        if base > 0:
            inhibition = (base - data["total_infected_mean"]) / base * 100.0
            strategy_lines.append(f"Inhibition of total infections by {name}: {inhibition:.2f}%")
    evaluation.write_lines(cfg.RESULTS_DIR / "spatial_isolation_strategies.txt", strategy_lines)
    context["spatial"] = {"main_run_peak_I": float(result["I"].max()),
                          "main_run_final_R": float(result["R"][-1]),
                          "strategies": strategy_summary}


def run_evaluation(context: dict) -> None:
    """Sensitivity, model comparison, latent-period comparison and consistency checks."""
    _, elasticity = evaluation.sensitivity_analysis(
        cfg.SEIR_CONFIG,
        cfg.RESULTS_DIR / "sensitivity_analysis.csv",
        cfg.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    context["elasticity"] = elasticity

    if "processed" in context:
        processed = context["processed"]
        predictions = {
            "SIR (fitted)": context["sir_fit"]["predictions"]["I"],
            "SEIR (fitted)": context["seir_fit"]["predictions"]["I"],
            "Persistence baseline": np.concatenate(
                ([processed["I"][0]], processed["I"][:-1])),
        }
        context["comparison"] = evaluation.compare_predictions(
            processed["I"], predictions, cfg.RESULTS_DIR / "model_comparison.txt")

    context["latent"] = evaluation.latent_period_comparison(
        cfg.SEIR_CONFIG, cfg.RESULTS_DIR / "latent_period_comparison.txt")
    if "seir" in context:
        context["consistency"] = evaluation.check_consistency(context["seir"],
                                                              context["seir_N"])


def write_analysis_summary(context: dict) -> None:
    """Write output/reports/analysis_summary.txt from all available results."""
    lines = ["Analysis summary", "=" * 40, ""]
    lines.append("1. Model fit assessment")
    if "sir_fit" in context:
        for fit in (context["sir_fit"], context["seir_fit"]):
            rmse_text = ", ".join(f"RMSE({k})={v:.2f}" for k, v in fit["rmse"].items())
            lines.append(f"   {fit['model']}: converged={fit['converged']}, {rmse_text}")
    else:
        lines.append("   Data-based fits not available.")
    if "consistency" in context:
        lines.append(f"   SEIR consistency check: {context['consistency']}")
    lines.append("")
    lines.append("2. Parameter estimation results")
    for key in ("sir_fit", "seir_fit"):
        if key in context:
            fit = context[key]
            params = ", ".join(f"{k}={v:.5f}" for k, v in fit["parameters"].items())
            lines.append(f"   {fit['model']}: {params}; R0={fit['R0']:.3f}")
    lines.append(f"   Data mapping accuracy: {context.get('mapping_accuracy', 0.0) * 100:.1f}%")
    issues = context.get("integrity", [])
    lines.append(f"   Data integrity issues: {issues if issues else 'none'}")
    lines.append("")
    lines.append("3. Prediction accuracy analysis")
    if "comparison" in context:
        for name, score in context["comparison"]["scores"].items():
            lines.append(f"   {name}: MSE={score['mse']:.4f}, MAE={score['mae']:.4f}")
    else:
        lines.append("   Not available.")
    lines.append("")
    lines.append("4. Sensitivity analysis results")
    for param, value in context.get("elasticity", {}).items():
        lines.append(f"   elasticity of peak infection w.r.t. {param}: {value:.4f}")
    lines.append("")
    lines.append("5. Isolation and spatial results")
    if "isolation" in context:
        iso = context["isolation"]
        lines.append(f"   Isolation peak reduction: {iso['peak_reduction_percent']:.2f}%")
    if "spatial" in context:
        for name, data in context["spatial"]["strategies"].items():
            lines.append(f"   Spatial {name}: mean total infected={data['total_infected_mean']:.1f}")
    lines.append("")
    lines.append("6. Model comparison conclusions")
    if "comparison" in context:
        lines.append(f"   Best predictive model on real data: {context['comparison']['best']}")
    if "latent" in context:
        lat = context["latent"]
        lines.append(
            "   Latent-period infectiousness raises total infections from "
            f"{lat['without_latent_infectiousness']['total_infected']:.0f} to "
            f"{lat['with_latent_infectiousness']['total_infected']:.0f}.")
    lines.append("   Models with SEIR structure capture the latent period and are preferred for "
                 "policy analysis; isolation measures reduce peak infections.")
    evaluation.write_lines(cfg.REPORTS_DIR / "analysis_summary.txt", lines)


def main() -> int:
    """Run all stages; a failing stage is logged and does not stop the others."""
    cfg.ensure_output_dirs()
    setup_logging()
    np.random.seed(cfg.RANDOM_SEED)
    cfg.save_config_json()
    context: dict = {}
    stages: List[tuple] = [
        ("classic models", run_classic_models),
        ("data pipeline", run_data_pipeline),
        ("isolation SEIR", run_isolation_model),
        ("spatial Brownian model", run_spatial_model),
        ("evaluation", run_evaluation),
    ]
    failed: List[str] = []
    for name, stage in stages:
        try:
            stage(context)
            logger.info("Stage finished: %s", name)
        except Exception:
            logger.exception("Stage failed: %s", name)
            failed.append(name)
    try:
        write_analysis_summary(context)
    except Exception:
        logger.exception("Could not write analysis summary")
        failed.append("analysis summary")
    if failed:
        logger.error("Completed with failures: %s", ", ".join(failed))
        return 1
    logger.info("All stages completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
