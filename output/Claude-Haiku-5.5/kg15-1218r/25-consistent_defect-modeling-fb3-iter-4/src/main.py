"""Main entry point: runs every model, the real-data analysis, the evaluation
and writes all figures, data files, results and the analysis report.

Usage (from the project root):  python src/main.py
"""
from __future__ import annotations

import logging
import os
import sys

# Allow "python src/main.py" to find the sibling packages.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (  # noqa: E402
    DATA_OUTPUT_DIR,
    DPI,
    EPIDEMIC_DATA_FILE,
    FRAMES_DIR,
    IMAGES_DIR,
    REPORTS_DIR,
    RESULTS_DIR,
    default_configuration,
    ensure_directories,
    save_json,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    ModelEvaluator,
    SensitivityAnalysis,
    compare_latent_infectiousness,
    summarize_epidemic,
    write_text_report,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from visualization import Visualizer  # noqa: E402

logger = logging.getLogger("main")


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def _safe(label: str, func, *args):
    """Run one pipeline stage; log any failure and continue with the next stage."""
    try:
        logger.info("=== %s ===", label)
        return func(*args)
    except Exception:  # noqa: BLE001 - keep the pipeline running
        logger.exception("Stage '%s' failed", label)
        return None


# --------------------------------------------------------------- classic models
def edge_case_demo() -> None:
    """Show that invalid SIR inputs are reported clearly instead of crashing."""
    for label, cfg in (
        ("gamma=0", {"gamma": 0}),
        ("negative beta", {"beta": -0.05}),
        ("population N=0", {"N": 0, "S0": 0, "I0": 0}),
        ("bad time step", {"dt": 2.0}),
    ):
        try:
            model = SIRModel(cfg)
            logger.info("SIR edge case '%s' accepted; R0=%s", label,
                        model.basic_reproduction_number)
        except ValueError as exc:
            logger.warning("SIR edge case '%s' rejected: %s", label, exc)


def run_basic_models(cfg: dict, viz: Visualizer) -> dict:
    si = SIModel(cfg["si"]).run_simulation()
    viz.plot_si(si, "SI_model_result.png")

    edge_case_demo()
    sir_model = SIRModel(cfg["sir"])
    sir = sir_model.run_simulation()
    viz.plot_sir(sir, "SIR_model_result.png")
    logger.info("SIR basic reproduction number R0 = %.3f", sir_model.basic_reproduction_number)

    seir_model = SEIRModel(cfg["seir"])
    seir = seir_model.run_simulation()
    viz.plot_seir(seir, "SEIR_model_result.png")
    seir_summary = summarize_epidemic(seir["time"], seir["I"], seir["R"])
    write_text_report(os.path.join(DATA_OUTPUT_DIR, "seir_summary.txt"), [(
        "SEIR model summary",
        [f"basic_reproduction_number\t{seir['R0_basic']:.4f}",
         f"peak_infected\t{seir_summary['peak_infected']:.2f}",
         f"peak_day\t{seir_summary['peak_day']:.0f}",
         f"final_recovered\t{seir_summary['final_recovered']:.2f}",
         f"final_susceptible\t{seir['S'][-1]:.2f}"],
    )])
    return {"si_final_infected": float(si["I"][-1]),
            "sir_R0": sir_model.basic_reproduction_number,
            "seir": seir_summary}


# ------------------------------------------------------------------- real data
def run_data_analysis(cfg: dict) -> dict | None:
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_DATA_FILE):
        logger.error("Real-data analysis skipped: %s could not be loaded", EPIDEMIC_DATA_FILE)
        return None
    processor.save_raw_csv(os.path.join(DATA_OUTPUT_DIR, "raw_data.csv"))
    processor.write_mapping_log(os.path.join(DATA_OUTPUT_DIR, "column_mapping_log.txt"))
    data = processor.preprocess(cfg["data"]["population"], cfg["data"]["incubation_days"])
    processor.save_processed(DATA_OUTPUT_DIR)

    estimator = ParameterEstimator(algorithm="trf", convergence_tolerance=1e-8, fit_dt=0.1)
    outcomes = estimator.estimate_all(data)
    write_estimation_report(os.path.join(RESULTS_DIR, "parameter_estimation.txt"), outcomes, data)
    return {"processed": data, "outcomes": outcomes,
            "mapping_accuracy": processor.mapping_accuracy}


def run_evaluation(summary: dict) -> dict | None:
    path = os.path.join(RESULTS_DIR, "model_comparison.txt")
    data_result = summary.get("data")
    if not data_result:
        write_text_report(path, [("Model prediction comparison",
                                  ["Real data unavailable; comparison skipped."])])
        return None
    predictions = {
        name: outcome.predicted_I
        for name, outcome in data_result["outcomes"].items()
        if outcome.predicted_I is not None
    }
    if len(predictions) < 2:
        write_text_report(path, [("Model prediction comparison",
                                  ["Fewer than two successful fits; comparison skipped."])])
        return None
    evaluator = ModelEvaluator()
    metrics = evaluator.evaluate(data_result["processed"]["I"], predictions)
    evaluator.write_comparison(path, metrics)
    return {name: {"mse": m.mse, "mae": m.mae} for name, m in metrics.items()}


# ------------------------------------------------------------------- extensions
def run_isolation(cfg: dict, viz: Visualizer) -> dict:
    baseline_cfg = dict(cfg["isolation"])
    baseline_cfg["q"] = 0.0  # no isolation measures
    curves = {}
    for label, model_cfg in (("baseline", baseline_cfg), ("isolation", cfg["isolation"])):
        model = IsolationSEIRModel(model_cfg)
        model.solve_ode()
        curves[label] = {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
                         "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}
    viz.plot_isolation_comparison(curves["baseline"], curves["isolation"],
                                  "isolation_comparison.png")
    peak_base = float(curves["baseline"]["I"].max())
    peak_iso = float(curves["isolation"]["I"].max())
    logger.info("Isolation peak infectious: %.1f (baseline) vs %.1f (isolation)",
                peak_base, peak_iso)
    return {"peak_baseline": peak_base, "peak_isolation": peak_iso,
            "final_R_baseline": float(curves["baseline"]["R"][-1]),
            "final_R_isolation": float(curves["isolation"]["R"][-1])}


def run_spatial(cfg: dict, viz: Visualizer) -> dict:
    no_isolation = dict(cfg["spatial"], v1=0.0, v2=0.0)
    baseline_model = SpatialBrownianModel(no_isolation)
    baseline = baseline_model.run_simulation()
    isolated_model = SpatialBrownianModel(cfg["spatial"])
    isolated = isolated_model.run_simulation()
    viz.plot_spatial_timeseries(baseline, isolated, "spatial_brownian_timeseries.png")
    frames = viz.save_spatial_frames(isolated_model.history, FRAMES_DIR, interval=5,
                                     grid_size=cfg["spatial"]["grid_size"])
    logger.info("Saved %d spatial animation frames", len(frames))
    return {"peak_baseline": float(baseline["I"].max()),
            "peak_isolation": float(isolated["I"].max()),
            "total_infected_baseline": float(baseline["R"][-1] + baseline["I"][-1]),
            "total_infected_isolation": float(isolated["R"][-1] + isolated["I"][-1]),
            "frames": len(frames)}


def run_sensitivity(cfg: dict) -> dict:
    analysis = SensitivityAnalysis()
    df = analysis.run(cfg["sir"], cfg["seir"])
    variation = analysis.variation_summary(df)
    analysis.write_outputs(df, variation,
                           os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
                           os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    return variation


def run_latent(cfg: dict) -> dict:
    return compare_latent_infectiousness(cfg["seir"],
                                         os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))


def write_report(summary: dict) -> None:
    sections: list[tuple[str, list[str]]] = []

    data_result = summary.get("data")
    if data_result:
        accuracy = data_result["mapping_accuracy"]
        sections.append(("Data preparation", [
            f"Column mapping accuracy: {100 * accuracy:.1f}%",
            f"Days analysed: {len(data_result['processed']['time'])}",
        ]))
        fit_lines = []
        for name, outcome in data_result["outcomes"].items():
            fit_lines.append(f"{name}: success={outcome.success}, RMSE={outcome.rmse:.4g}")
            for res in outcome.results:
                fit_lines.append(f"  {res.parameter_name} = {res.fitted_value:.6g} "
                                 f"(std. error {res.error:.4g})")
        sections.append(("Model fit assessment and parameter estimation", fit_lines))
    else:
        sections.append(("Model fit assessment and parameter estimation",
                         ["Real data unavailable; fitting skipped."]))

    metrics = summary.get("evaluation")
    if metrics:
        sections.append(("Prediction accuracy", [
            f"{name}: MSE={m['mse']:.4g}, MAE={m['mae']:.4g}" for name, m in metrics.items()
        ]))

    sensitivity = summary.get("sensitivity")
    if sensitivity:
        sections.append(("Sensitivity analysis", [
            f"{key}: relative peak range={entry['peak_infected']:.4f}"
            for key, entry in sensitivity.items()
        ]))

    latent = summary.get("latent")
    if latent:
        without = latent["without_latent_infectiousness"]
        with_lat = latent["with_latent_infectiousness"]
        sections.append(("Latent-period infectiousness", [
            f"Peak infected without: {without['peak_infected']:.1f}, with: "
            f"{with_lat['peak_infected']:.1f}",
            f"Final recovered without: {without['final_recovered']:.1f}, with: "
            f"{with_lat['final_recovered']:.1f}",
        ]))

    isolation = summary.get("isolation")
    if isolation:
        sections.append(("Isolation effect", [
            f"Peak infectious without isolation: {isolation['peak_baseline']:.1f}",
            f"Peak infectious with isolation: {isolation['peak_isolation']:.1f}",
        ]))

    spatial = summary.get("spatial")
    if spatial:
        sections.append(("Spatial Brownian simulation", [
            f"Peak infectious without isolation: {spatial['peak_baseline']:.1f}",
            f"Peak infectious with isolation: {spatial['peak_isolation']:.1f}",
            f"Total ever infected without isolation: {spatial['total_infected_baseline']:.0f}",
            f"Total ever infected with isolation: {spatial['total_infected_isolation']:.0f}",
        ]))

    conclusions = ["Isolation and spatial results support the value of early isolation."]
    if metrics:
        best = min(metrics.items(), key=lambda item: item[1]["mse"])[0]
        conclusions.append(f"Best model by MSE on the Hubei data: {best}.")
    sections.append(("Conclusions", conclusions))

    write_text_report(os.path.join(REPORTS_DIR, "analysis_summary.txt"), sections)


def main() -> int:
    setup_logging()
    ensure_directories()
    cfg = default_configuration()
    save_json(cfg, os.path.join(DATA_OUTPUT_DIR, "model_config.json"))
    viz = Visualizer(IMAGES_DIR, DPI)

    summary: dict = {}
    summary["basic"] = _safe("classic models", run_basic_models, cfg, viz)
    summary["data"] = _safe("real data analysis", run_data_analysis, cfg)
    summary["evaluation"] = _safe("model evaluation", run_evaluation, summary)
    summary["isolation"] = _safe("isolation SEIR", run_isolation, cfg, viz)
    summary["spatial"] = _safe("spatial Brownian model", run_spatial, cfg, viz)
    summary["sensitivity"] = _safe("sensitivity analysis", run_sensitivity, cfg)
    summary["latent"] = _safe("latent period comparison", run_latent, cfg)
    _safe("analysis report", write_report, summary)
    logger.info("Pipeline finished. Outputs are in the 'output' directory.")
    return 0


if __name__ == "__main__":
    setup_logging()
    sys.exit(main())
