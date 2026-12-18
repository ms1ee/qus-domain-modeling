"""Main entry point: runs all models, the real-data pipeline, evaluation and reporting.

Usage:
    python src/main.py [--data PATH] [--frame-interval N] [--skip-spatial]
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

import config
import model_evaluation as evaluation
import parameter_estimation as estimation
import visualization as viz
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from report import write_analysis_summary

logger = logging.getLogger("epidemic")


def _add(sections, title, *lines):
    """Append lines to the named report section."""
    sections.setdefault(title, []).extend(lines)


def run_classic_models(sections):
    """Run SI, SIR and SEIR models and save their figures."""
    si = SIModel(config.SI_CONFIG).run_simulation()
    viz.plot_si_result(si, config.IMAGES_DIR / "SI_model_result.png")
    _add(sections, "Model fit assessment",
         "SI: final infected = {:.1f} of {}".format(si["I"][-1], config.SI_CONFIG["N"]))

    sir_model = SIRModel(config.SIR_CONFIG)
    sir = sir_model.run_simulation()
    viz.plot_sir_result(sir, config.IMAGES_DIR / "SIR_model_result.png")
    _add(sections, "Model fit assessment",
         "SIR: R0 = {:.3f}, peak I = {:.1f} on day {}, final R = {:.1f}".format(
             sir_model.basic_reproduction_number(), sir["I"].max(),
             int(sir["I"].argmax()), sir["R"][-1]))

    seir_model = SEIRModel(config.SEIR_CONFIG)
    seir = seir_model.run_simulation()
    viz.plot_seir_result(seir, config.IMAGES_DIR / "SEIR_model_result.png")
    summary_lines = [
        "SEIR model summary (PRD parameters)",
        "R0_basic = {:.4f}".format(seir["R0_basic"]),
        "peak I = {:.2f} on day {}".format(seir["I"].max(), int(seir["I"].argmax())),
        "final S = {:.2f}, final E = {:.4f}, final I = {:.4f}, final R = {:.2f}".format(
            seir["S"][-1], seir["E"][-1], seir["I"][-1], seir["R"][-1]),
    ]
    (config.PROCESSED_DIR / "seir_summary.txt").parent.mkdir(parents=True, exist_ok=True)
    (config.PROCESSED_DIR / "seir_summary.txt").write_text(
        "\n".join(summary_lines) + "\n", encoding="utf-8")
    _add(sections, "Model fit assessment", *summary_lines[1:])


def run_real_data(data_path, sections):
    """Load the Hubei data, write standardised files, fit models and compare them."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        logger.error("could not load data from %s; real-data steps skipped", data_path)
        _add(sections, "Data loading", "data could not be loaded from {}".format(data_path))
        return
    _add(sections, "Data loading", *processor.match_log)
    issues = processor.check_integrity()
    _add(sections, "Data loading", *(["integrity issues: " + i for i in issues] or
                                      ["integrity check passed"]))
    processor.clean_data()
    comp = processor.compute_compartments(config.HUBEI_POPULATION,
                                          config.LATENT_DAYS_FOR_EXPOSED_PROXY)
    processor.save_raw_csv(config.PROCESSED_DIR / "raw_epidemic_data.csv")
    processor.write_processed_files(config.PROCESSED_DIR)

    N = config.HUBEI_POPULATION
    E_obs, I_obs, R_obs = comp["E"], comp["I"], comp["R"]
    fits = []
    for method in estimation.METHODS:
        fits.append(estimation.fit_sir(I_obs, R_obs, N, method))
        fits.append(estimation.fit_seir(E_obs, I_obs, R_obs, N, method))
    estimation.write_parameter_estimation(fits, config.RESULTS_DIR / "parameter_estimation.txt")
    for fit in fits:
        _add(sections, "Parameter estimation",
             "{} ({}): {} ; R0 = {:.4g} ; relative RMSE(I) = {:.4f}".format(
                 fit["model"], fit["method"],
                 ", ".join("{}={:.4g}".format(k, v) for k, v in fit["params"].items()),
                 fit["basic_R0"], fit["relative_rmse_I"]))

    observed = {"I": I_obs, "R": R_obs}
    predictions = {}
    for fit in fits:
        if fit["method"] == "least_squares":
            predictions["{} ({})".format(fit["model"], fit["method"])] = {
                "I": fit["prediction"]["I"], "R": fit["prediction"]["R"]}
    predictions["Persistence baseline"] = {
        "I": np.concatenate([[I_obs[0]], I_obs[:-1]]),
        "R": np.concatenate([[R_obs[0]], R_obs[:-1]]),
    }
    rows = evaluation.build_comparison_rows(observed, predictions)
    notes = []
    best_I = min([r for r in rows if r["variable"] == "I"], key=lambda r: r["MSE"])
    notes.append("Best model for I by MSE: {}".format(best_I["model"]))
    evaluation.write_model_comparison(rows, config.RESULTS_DIR / "model_comparison.txt", notes)
    for row in rows:
        _add(sections, "Prediction accuracy", "{} [{}]: MSE = {:.4g}, MAE = {:.4g}".format(
            row["model"], row["variable"], row["MSE"], row["MAE"]))
    _add(sections, "Model comparison conclusions", *notes)


def run_isolation(sections):
    """Run the isolation SEIR model with and without isolation measures."""
    isolated_cfg = dict(config.ISOLATION_CONFIG)
    baseline_cfg = dict(config.ISOLATION_CONFIG, q=0.0, lambda_val=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(isolated_cfg)
    isolated.solve_ode()
    base_arr = baseline.as_dict()
    iso_arr = isolated.as_dict()
    viz.plot_isolation_comparison(base_arr, iso_arr, config.IMAGES_DIR / "isolation_comparison.png")
    peak_base = base_arr["I"].max()
    peak_iso = iso_arr["I"].max()
    reduction = 1.0 - peak_iso / peak_base if peak_base > 0 else float("nan")
    _add(sections, "Isolation measures",
         "peak I without isolation = {:.2f}, with isolation = {:.2f} (reduction {:.1%})".format(
             peak_base, peak_iso, reduction),
         "final cumulative removed without isolation = {:.1f}, with isolation = {:.1f}".format(
             base_arr["R"][-1], iso_arr["R"][-1]),
         "final population sum check (should equal N): {:.3f}".format(
             float(sum(iso_arr[k][-1] for k in ("S", "E", "I", "Sq", "Eq", "H", "R")))))


def run_spatial(sections, frame_interval):
    """Run the spatial Brownian model, save frames, time series and strategy analysis."""
    model = SpatialBrownianModel(config.SPATIAL_CONFIG)
    result = model.run_simulation()
    viz.plot_spatial_timeseries(result, config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = viz.save_spatial_frames(model, config.SPATIAL_FRAMES_DIR, frame_interval)
    _add(sections, "Spatial transmission",
         "final counts: S={}, E={}, I={}, R={}".format(
             result["S"][-1], result["E"][-1], result["I"][-1], result["R"][-1]),
         "peak infected = {} on step {}".format(int(result["I"].max()), int(result["I"].argmax())),
         "animation frames written: {}".format(len(frames)))
    _, lines = evaluation.run_isolation_strategy_analysis(
        config.RESULTS_DIR / "spatial_isolation_strategies.txt", config.SPATIAL_CONFIG)
    _add(sections, "Isolation strategy analysis", *lines[2:])


def run_sensitivity(sections):
    """Run parameter sensitivity analysis for SIR and SEIR."""
    lines = evaluation.run_sensitivity_analysis(
        config.RESULTS_DIR / "sensitivity_analysis.csv",
        config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
        config.SIR_CONFIG, config.SEIR_CONFIG)
    _add(sections, "Sensitivity analysis", *lines[2:])


def run_latent_period(sections):
    """Compare SEIR with and without infectiousness during the incubation period."""
    lines, _ = evaluation.run_latent_period_comparison(
        config.RESULTS_DIR / "latent_period_comparison.txt", config.SEIR_CONFIG)
    _add(sections, "Latent period comparison", *lines[2:])


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = argparse.ArgumentParser(description="Epidemic model study runner")
    parser.add_argument("--data", type=Path, default=config.EXCEL_DATA_PATH,
                        help="path to the Hubei COVID-19 Excel/CSV file")
    parser.add_argument("--frame-interval", type=int, default=5,
                        help="save a spatial animation frame every N steps")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian model")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.ensure_output_dirs()
    config.save_json(config.all_configs(), config.CONFIG_DIR / "model_config.json")

    sections = {}
    steps = [
        ("classic models", lambda: run_classic_models(sections)),
        ("real data pipeline", lambda: run_real_data(args.data, sections)),
        ("isolation SEIR", lambda: run_isolation(sections)),
        ("sensitivity analysis", lambda: run_sensitivity(sections)),
        ("latent period comparison", lambda: run_latent_period(sections)),
    ]
    if not args.skip_spatial:
        steps.append(("spatial Brownian model",
                      lambda: run_spatial(sections, args.frame_interval)))

    errors = []
    for name, step in steps:
        try:
            step()
            logger.info("completed: %s", name)
        except Exception as exc:  # keep going so one failure does not stop the study
            logger.exception("step failed: %s", name)
            errors.append("{}: {}".format(name, exc))
    if errors:
        _add(sections, "Errors encountered", *errors)

    report_path = write_analysis_summary(config.REPORTS_DIR / "analysis_summary.txt",
                                         list(sections.items()))
    logger.info("analysis report written to %s", report_path)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
