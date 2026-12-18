"""Entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py
"""

import logging
import sys

import numpy as np

import visualization as viz
import report
from config import (
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    CONFIG_FILE,
    ensure_directories,
    load_config,
    save_config,
    setup_logging,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_models,
    format_comparison,
    latent_period_comparison,
    sensitivity_analysis,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_all, format_estimates
from validators import check_result_consistency

logger = logging.getLogger("main")


def _run_stage(title, func, sections, *args):
    """Run one pipeline stage; failures are logged and reported, not propagated."""
    try:
        func(sections, *args)
    except Exception as exc:  # keep the remaining stages running
        logger.exception("stage '%s' failed", title)
        sections.append((title, [f"FAILED: {exc}"]))


def stage_basic_models(cfg, sections):
    """SI, SIR (with edge-case handling) and SEIR simulations."""
    si_model = SIModel(cfg["si"])
    si_result = si_model.run_simulation()
    check_result_consistency(si_result, si_model.N, compartments=("S", "I"))
    viz.plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")
    sections.append(("SI model", [
        f"N = {si_model.N:.0f}, beta = {si_model.beta}, r = {si_model.r}, days = {si_model.days}",
        f"final S = {si_result['S'][-1]:.2f}, final I = {si_result['I'][-1]:.2f}",
        f"peak I = {si_result['I'].max():.2f} on day {int(np.argmax(si_result['I']))}",
    ]))

    sir_lines = []
    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    check_result_consistency(sir_result, sir_model.N, compartments=("S", "I", "R"))
    viz.plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")
    sir_lines.append(f"R0 = beta/gamma = {sir_model.basic_reproduction_number:.4f}")
    sir_lines.append(f"peak I = {sir_result['I'].max():.2f}, final R = {sir_result['R'][-1]:.2f}")
    for label, override in (("zero recovery rate", {"gamma": 0.0}),
                            ("negative transmission rate", {"beta": -0.05})):
        try:
            SIRModel({**cfg["sir"], **override}).run_simulation()
            sir_lines.append(f"edge case ({label}): accepted")
        except ValueError as exc:
            sir_lines.append(f"edge case ({label}): rejected with ValueError: {exc}")
    sections.append(("SIR model", sir_lines))

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    check_result_consistency(seir_result, seir_model.N)
    viz.plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    peak_index = int(np.argmax(seir_result["I"]))
    summary = [
        f"N = {seir_model.N:.0f}, beta = {seir_model.beta}, sigma = {seir_model.sigma}, "
        f"gamma = {seir_model.gamma}, r = {seir_model.r}",
        f"R0 (basic) = {seir_result['R0_basic']:.4f}",
        f"peak I = {seir_result['I'][peak_index]:.2f} on day {peak_index}",
        f"final R = {seir_result['R'][-1]:.2f}",
    ]
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "seir_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    sections.append(("SEIR model", summary))


def stage_real_data(cfg, sections):
    """Load, preprocess, estimate parameters, and compare models on real data."""
    data_cfg = cfg["data"]
    population = float(data_cfg["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        sections.append(("Real data and parameter estimation", [
            f"Raw data file {RAW_DATA_FILE} could not be loaded; real-data modules skipped.",
        ]))
        return
    try:
        processor.backup_raw_data()
    except OSError as exc:
        logger.warning("backup of raw data failed: %s", exc)
    processed = processor.preprocess(population, int(data_cfg["incubation_days"]))
    processor.save_processed(PROCESSED_DIR)
    integrity = list(processor.integrity_issues)
    integrity += check_result_consistency(
        {k: processed[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")},
        population,
    )

    results = estimate_all(processed, population)
    estimation_path = RESULTS_DIR / "parameter_estimation.txt"
    estimation_path.parent.mkdir(parents=True, exist_ok=True)
    estimation_lines = format_estimates(results, population, len(processed))
    estimation_path.write_text("\n".join(estimation_lines) + "\n", encoding="utf-8")

    rows, n_train = compare_models(processed, population, float(data_cfg["train_fraction"]))
    write_model_comparison(rows, n_train, len(processed), RESULTS_DIR / "model_comparison.txt")
    predictions = {name: res["prediction"][:, res["I_index"]] for name, res in results.items()}
    if predictions:
        viz.plot_real_data_fit(processed["I"].to_numpy(float), predictions,
                               IMAGES_DIR / "real_data_fit.png")

    sections.append(("Real data preprocessing", [
        f"Column matching: {len(processor.match_log)} decisions logged",
        *[f"  {line}" for line in processor.match_log],
        f"Integrity issues: {len(integrity)}",
        *[f"  {issue}" for issue in integrity],
        f"Processed days: {len(processed)}, population N = {population:,.0f}",
    ]))
    sections.append(("Parameter estimation", estimation_lines))
    sections.append(("Prediction accuracy and model comparison",
                     format_comparison(rows, n_train, len(processed))))


def stage_isolation(cfg, sections):
    """Isolation SEIR model with and without isolation measures."""
    iso_cfg = dict(cfg["isolation_seir"])
    with_model = IsolationSEIRModel(iso_cfg)
    with_result = with_model.solve_ode()
    check_result_consistency(with_result, with_model.N,
                             compartments=("S", "E", "I", "Sq", "Eq", "H", "R"))
    without_model = IsolationSEIRModel({**iso_cfg, "q": 0.0, "alpha": 0.0, "lambda_val": 0.0})
    without_result = without_model.solve_ode()
    viz.plot_isolation_comparison(with_result, without_result, IMAGES_DIR / "isolation_comparison.png")

    def metrics(res):
        total = res["E"] + res["Eq"] + res["I"] + res["H"] + res["R"]
        return (float(res["I"].max()), int(np.argmax(res["I"])), float(total[-1]),
                float(res["H"].max()))

    peak_w, day_w, total_w, hosp_w = metrics(with_result)
    peak_wo, day_wo, total_wo, hosp_wo = metrics(without_result)
    reduction = 1.0 - total_w / total_wo if total_wo > 0 else float("nan")
    sections.append(("Isolation mechanism (SEIR with isolation)", [
        f"Peak infectious with isolation    = {peak_w:.2f} (day {day_w})",
        f"Peak infectious without isolation = {peak_wo:.2f} (day {day_wo})",
        f"Cumulative infected with isolation    = {total_w:.2f}",
        f"Cumulative infected without isolation = {total_wo:.2f}",
        f"Relative reduction in cumulative infections = {reduction:.2%}",
        f"Peak hospital occupancy with / without = {hosp_w:.2f} / {hosp_wo:.2f}",
    ]))


def stage_spatial(cfg, sections):
    """Spatial Brownian model with and without isolation strategies."""
    spatial_cfg = dict(cfg["spatial"])
    model = SpatialBrownianModel(spatial_cfg)
    history = model.run_simulation()
    baseline_model = SpatialBrownianModel({**spatial_cfg, "v1": 0.0, "v2": 0.0})
    baseline = baseline_model.run_simulation()
    viz.plot_spatial_timeseries(history, IMAGES_DIR / "spatial_brownian_timeseries.png",
                                baseline=baseline)
    frames = viz.plot_spatial_frames(model.snapshots, model.grid_size, FRAMES_DIR)
    sections.append(("Spatial Brownian transmission", [
        f"Individuals = {model.num_individuals}, grid = {model.grid_size}x{model.grid_size}, "
        f"sigma = {model.sigma}, beta = {model.beta}, distance = {model.transmission_distance}",
        f"Isolation: v1 = {model.v1:.4f}, v2 = {model.v2:.4f}, duration = {model.isolation_duration} days",
        f"Peak infectious with isolation    = {history['peak_infected']:.1f} (day {history['peak_day']})",
        f"Peak infectious without isolation = {baseline['peak_infected']:.1f} (day {baseline['peak_day']})",
        f"Cumulative infected with isolation    = {history['cumulative_infected'][-1]:.0f}",
        f"Cumulative infected without isolation = {baseline['cumulative_infected'][-1]:.0f}",
        f"Animation frames written: {len(frames)}",
    ]))


def stage_evaluation(cfg, sections):
    """Sensitivity analysis and latent-period infectiousness comparison."""
    factors = tuple(cfg["sensitivity"]["factors"])
    table, elasticities, baseline = sensitivity_analysis(cfg["seir"], factors)
    write_sensitivity_outputs(
        table, elasticities, baseline,
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    rows = latent_period_comparison(cfg["seir"])
    write_latent_comparison(rows, RESULTS_DIR / "latent_period_comparison.txt")
    sections.append(("Sensitivity analysis", [
        f"Baseline final size = {baseline['final_size_fraction']:.4f}, R0 = {baseline['R0_basic']:.4f}",
        *[f"  {p}: final-size elasticity = {e['final_size_fraction']:+.4f}"
          for p, e in elasticities.items()],
    ]))
    sections.append(("Latent-period infectiousness", [
        *[f"  eps = {r['latent_infectiousness']:.2f}: R0 = {r['R0_basic']:.4f}, "
          f"final size = {r['final_size_fraction']:.4f}" for r in rows],
    ]))


def main():
    """Run the complete pipeline and return a process exit code."""
    setup_logging()
    ensure_directories()
    cfg = load_config(CONFIG_FILE)
    save_config(cfg, CONFIG_FILE)

    sections = []
    _run_stage("Basic models", stage_basic_models, sections, cfg)
    _run_stage("Real data and parameter estimation", stage_real_data, sections, cfg)
    _run_stage("Isolation mechanism", stage_isolation, sections, cfg)
    _run_stage("Spatial Brownian transmission", stage_spatial, sections, cfg)
    _run_stage("Sensitivity and latent-period analysis", stage_evaluation, sections, cfg)

    report.write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("pipeline finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
