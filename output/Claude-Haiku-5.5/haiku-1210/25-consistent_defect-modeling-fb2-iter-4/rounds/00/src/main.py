"""Main entry point: runs every model, the real-data pipeline, evaluations and reports.

Usage:  python src/main.py
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config as settings  # noqa: E402
import numpy as np  # noqa: E402

from data_processing import DataProcessor  # noqa: E402
from evaluation import (  # noqa: E402
    check_result_consistency,
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
    summarize_sensitivity,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (  # noqa: E402
    ISOLATION_STRATEGIES,
    SpatialBrownianModel,
)
from parameter_estimation import ParameterEstimator  # noqa: E402
from reporting import (  # noqa: E402
    write_analysis_summary,
    write_csv,
    write_json,
    write_latent_comparison,
    write_matching_log,
    write_model_comparison,
    write_parameter_estimation,
    write_table,
    write_text_lines,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def _peak(series):
    index = int(np.argmax(series))
    return float(series[index]), index


def _safe(label, func, *args):
    """Run one pipeline stage; log failures so that the remaining stages still execute."""
    try:
        return func(*args)
    except Exception:  # noqa: BLE001
        logger.exception("stage '%s' failed", label)
        return None


def demonstrate_validation() -> None:
    """Show the parameter validator on deliberately wrong SIR configurations."""
    cases = {
        "negative beta": {"beta": -0.1},
        "gamma = 0": {"gamma": 0.0},
        "abnormal initial conditions": {"S0": 5000},
        "incorrect time parameter": {"days": 0},
        "abnormal population": {"N": -10, "S0": -11},
    }
    for label, override in cases.items():
        try:
            model = SIRModel({**settings.SIR_CONFIG, **override})
            logger.info("validation [%s]: accepted; warnings=%s", label, model.warnings)
        except ValueError as exc:
            logger.info("validation [%s]: rejected -> %s", label, exc)


def run_classic_models() -> dict:
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(settings.SI_CONFIG).run_simulation()
    plot_si_result(si_result, settings.IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(settings.SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, settings.IMAGES_DIR / "SIR_model_result.png",
                    sir_model.basic_reproduction_number)
    logger.info("SIR R0 = %.3f", sir_model.basic_reproduction_number)

    seir_model = SEIRModel(settings.SEIR_CONFIG)
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, settings.IMAGES_DIR / "SEIR_model_result.png")
    peak, peak_day = _peak(seir_result["I"])
    write_text_lines(settings.PROCESSED_DATA_DIR / "seir_summary.txt", [
        "SEIR model summary",
        f"R0_basic (beta*r/gamma): {seir_result['R0_basic']:.4f}",
        f"peak infectious: {peak:.2f} on day {peak_day}",
        f"final recovered: {seir_result['R'][-1]:.2f}",
        f"final susceptible: {seir_result['S'][-1]:.2f}",
    ])
    return {"SI": si_result, "SIR": sir_result, "SEIR": seir_result,
            "SIR_R0": sir_model.basic_reproduction_number}


def run_isolation_experiment() -> dict:
    """Seven-state isolation model with and without isolation measures."""
    base = dict(settings.ISOLATION_CONFIG)
    before_cfg = dict(base, q=0.0, lambda_val=0.0, alpha=0.0)  # no isolation measures
    before = IsolationSEIRModel(before_cfg).results()
    after = IsolationSEIRModel(base).results()
    plot_isolation_comparison(before, after, settings.IMAGES_DIR / "isolation_comparison.png")
    return {"before": before, "after": after}


def run_spatial_experiments() -> dict:
    """Spatial Brownian model under each isolation strategy; frames for the combined policy."""
    outcomes = {}
    rows = []
    for strategy in ISOLATION_STRATEGIES:
        model = SpatialBrownianModel(strategy.apply(settings.SPATIAL_CONFIG))
        history = model.run_simulation()
        peak_infected, peak_day = _peak(history["I"])
        ever_infected = float(model.num_individuals - history["S"][-1])
        rows.append({
            "strategy": strategy.name,
            "peak_infectious": peak_infected,
            "peak_day": peak_day,
            "ever_infected": ever_infected,
            "max_isolated": int(np.max(history["isolated"])),
        })
        outcomes[strategy.name] = (history, model)

    baseline = next(r for r in rows if r["strategy"] == "no_isolation")
    for row in rows:
        reduction = 0.0
        if baseline["ever_infected"] > 0:
            reduction = (1.0 - row["ever_infected"] / baseline["ever_infected"]) * 100.0
        row["reduction_vs_no_isolation_pct"] = reduction
    write_table(
        settings.RESULTS_DIR / "spatial_isolation_analysis.txt",
        "Spatial isolation strategy comparison (inhibition of transmission)",
        rows,
        ["strategy", "peak_infectious", "peak_day", "ever_infected",
         "max_isolated", "reduction_vs_no_isolation_pct"],
    )

    combined_history, combined_model = outcomes["combined_isolation"]
    plot_spatial_timeseries(combined_history,
                            settings.IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(combined_model.snapshots, settings.SPATIAL_FRAMES_DIR,
                                 combined_model.grid_size)
    logger.info("saved %d spatial frames", len(frames))
    return {"rows": rows}


def run_data_pipeline():
    """Real-data pipeline: load, match columns, preprocess, write data files and fit models."""
    processor = DataProcessor()
    if not processor.load_raw_data(settings.EXCEL_DATA_PATH):
        logger.error("could not load %s: %s", settings.EXCEL_DATA_PATH,
                     "; ".join(processor.integrity_report()))
        return None, None
    write_matching_log(settings.RESULTS_DIR / "column_matching_log.txt",
                       processor.match_log + [""] + processor.integrity_report())
    processor.save_raw_csv(settings.PROCESSED_DATA_DIR / "raw_epidemic_data.csv")
    states = processor.preprocess(settings.HUBEI_POPULATION)
    DataProcessor.write_state_files(states, settings.PROCESSED_DATA_DIR)

    estimator = ParameterEstimator(method="least_squares", tolerance=1e-8, max_iterations=500)
    fits = estimator.fit_all(states, settings.HUBEI_POPULATION)
    write_parameter_estimation(settings.RESULTS_DIR / "parameter_estimation.txt", fits,
                               estimator.method)
    return states, fits


def run_evaluations(states, fits) -> dict:
    """Model comparison, sensitivity analysis and latent-period comparison."""
    summary = {}
    if states is not None and fits:
        comparison = compare_models(states["I"], fits)
        write_model_comparison(settings.RESULTS_DIR / "model_comparison.txt", comparison)
        summary["comparison"] = comparison

    sensitivity = sensitivity_analysis()
    write_csv(settings.RESULTS_DIR / "sensitivity_analysis.csv", sensitivity,
              ["parameter", "scenario", "value", "peak_infectious", "peak_day",
               "final_size", "impact_score"])
    ranking = summarize_sensitivity(sensitivity)
    write_table(settings.RESULTS_DIR / "sensitivity_analysis_summary.txt",
                "Sensitivity ranking (SEIR peak infectious count)", ranking,
                ["rank", "parameter", "impact_score"])
    summary["sensitivity"] = ranking

    latent = latent_period_comparison()
    write_latent_comparison(settings.RESULTS_DIR / "latent_period_comparison.txt", latent)
    summary["latent"] = latent
    return summary


def build_report(classic, isolation, spatial, states, fits, evaluation) -> None:
    """Write output/reports/analysis_summary.txt."""
    sections = []

    fit_lines = []
    if fits:
        for name, fit in fits.items():
            fit_lines.append(f"{name}: success={fit.success}, RMSE(I)={fit.rmse:.2f}")
    else:
        fit_lines.append("real-data fits unavailable")
    sections.append(("Model fit assessment", fit_lines))

    est_lines = []
    for name, fit in (fits or {}).items():
        for est in fit.estimates:
            est_lines.append(f"{name} {est.parameter_name} = {est.fitted_value:.6g} "
                             f"(std error {est.error:.3g})")
    sections.append(("Parameter estimation results", est_lines or ["not available"]))

    comparison = evaluation.get("comparison", []) if evaluation else []
    acc_lines = [f"{r['model']}: MSE={r['mse']:.4g}, MAE={r['mae']:.4g}" for r in comparison]
    sections.append(("Prediction accuracy analysis", acc_lines or ["not available"]))

    sens = evaluation.get("sensitivity", []) if evaluation else []
    sens_lines = [f"rank {r['rank']}: {r['parameter']} (impact {r['impact_score']:.3f})"
                  for r in sens]
    sections.append(("Sensitivity analysis results", sens_lines or ["not available"]))

    if comparison:
        best_mse = comparison[0]["model"]
        best_mae = min(comparison, key=lambda r: r["mae"])["model"]
        conclusion = [f"lowest MSE: {best_mse}; lowest MAE: {best_mae}"]
    else:
        conclusion = ["model comparison unavailable"]
    if isolation:
        before_peak, _ = _peak(isolation["before"]["I"])
        after_peak, _ = _peak(isolation["after"]["I"])
        conclusion.append(f"isolation peak infectious: {before_peak:.1f} -> {after_peak:.1f}")
    if spatial:
        for row in spatial["rows"]:
            conclusion.append(f"spatial {row['strategy']}: ever infected {row['ever_infected']:.0f}, "
                              f"reduction {row['reduction_vs_no_isolation_pct']:.1f}%")
    sections.append(("Model comparison conclusions", conclusion))

    if classic:
        seir = classic["SEIR"]
        peak, day = _peak(seir["I"])
        sections.append(("Classic model results", [
            f"SIR R0 = {classic['SIR_R0']:.3f}",
            f"SEIR R0_basic = {seir['R0_basic']:.3f}, peak infectious {peak:.1f} on day {day}",
        ]))
    write_analysis_summary(settings.REPORTS_DIR / "analysis_summary.txt", sections)


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    start = time.time()
    settings.ensure_output_dirs()
    write_json(settings.get_all_parameters(), settings.CONFIG_DIR / "model_config.json")

    demonstrate_validation()
    classic = _safe("classic models", run_classic_models)
    isolation = _safe("isolation model", run_isolation_experiment)
    spatial = _safe("spatial model", run_spatial_experiments)
    states, fits = _safe("real-data pipeline", run_data_pipeline) or (None, None)
    evaluation = _safe("evaluation", run_evaluations, states, fits) or {}

    if classic:
        for name, result in (("SI", classic["SI"]), ("SIR", classic["SIR"]),
                             ("SEIR", classic["SEIR"])):
            issues = check_result_consistency(result, settings.SEIR_CONFIG["N"]
                                              if name == "SEIR" else settings.SI_CONFIG["N"])
            logger.info("consistency check %s: %s", name, issues or "ok")
    if isolation:
        issues = check_result_consistency(isolation["after"], settings.ISOLATION_CONFIG["N"])
        logger.info("consistency check isolation model: %s", issues or "ok")

    _safe("report", build_report, classic, isolation, spatial, states, fits, evaluation)
    logger.info("pipeline finished in %.1f s", time.time() - start)
    return 0


if __name__ == "__main__":
    sys.exit(main())
