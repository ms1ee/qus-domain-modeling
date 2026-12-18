"""Main entry point: runs all models, data analysis, evaluation and reporting.

Usage (from the project root):
    python src/main.py [--data PATH] [--seed N] [--no-spatial] [--log-level LEVEL]
"""

import argparse
import logging
import os
import sys

import numpy as np

from config import (
    CONFIG_DIR,
    CONFIG_FILE,
    DEFAULT_SEED,
    HUBEI_POPULATION,
    IMAGES_DIR,
    PROCESSED_DIR,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    setup_logging,
)
from data_management import (
    check_result_consistency,
    ensure_directories,
    save_json,
    write_text,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_models,
    latent_period_comparison,
    r_squared,
    run_sensitivity_analysis,
    run_spatial_strategies,
)
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from parameter_estimation import run_parameter_estimation, write_estimation_report
from reporting import write_analysis_summary
from visualization import (
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic.main")

ISOLATION_STATES = ("S", "E", "I", "R", "Sq", "Eq", "H")


def _write_seir_summary(path, model, result):
    lines = [
        "SEIR model summary",
        f"N = {model.N}",
        f"beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}, r = {model.r}",
        f"basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"peak infectious I = {result['I'].max():.2f} at day {int(np.argmax(result['I']))}",
        f"final recovered R = {result['R'][-1]:.2f}",
        f"final susceptible S = {result['S'][-1]:.2f}",
    ]
    write_text(path, lines)


def run_pipeline(data_path=RAW_DATA_PATH, seed=DEFAULT_SEED, include_spatial=True):
    """Execute the full study and write all output artifacts."""
    setup_logging()
    ensure_directories([IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DIR,
                        RESULTS_DIR, REPORTS_DIR, CONFIG_DIR])
    np.random.seed(seed)
    sections = []
    configs = {}
    consistency_lines = []

    # 1. Classic models (SI, SIR, SEIR)
    si_model = SIModel()
    si_res = si_model.run_simulation()
    plot_si(si_res, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    configs["SI"] = si_model.config
    consistency_lines += _check(si_res, si_model.N, ["S", "I"], "SI")

    sir_model = SIRModel()
    sir_res = sir_model.run_simulation()
    plot_sir(sir_res, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    configs["SIR"] = sir_model.config
    consistency_lines += _check(sir_res, sir_model.N, ["S", "I", "R"], "SIR")

    seir_model = SEIRModel()
    seir_res = seir_model.run_simulation()
    plot_seir(seir_res, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    _write_seir_summary(os.path.join(PROCESSED_DIR, "seir_summary.txt"), seir_model, seir_res)
    configs["SEIR"] = seir_model.config
    consistency_lines += _check(seir_res, seir_model.N, ["S", "E", "I", "R"], "SEIR")

    sections.append(("Classic model results", [
        f"SI: final S = {si_res['S'][-1]:.1f}, final I = {si_res['I'][-1]:.1f}",
        f"SIR: R0 = {sir_model.basic_reproduction_number():.3f}, "
        f"peak I = {sir_res['I'].max():.1f}, final R = {sir_res['R'][-1]:.1f}",
        f"SEIR: R0 = {seir_res['R0_basic']:.3f}, "
        f"peak I = {seir_res['I'].max():.1f}, final R = {seir_res['R'][-1]:.1f}",
    ]))

    # 2. Real data: loading, matching, preprocessing, estimation
    dp = DataProcessor()
    series = None
    if dp.load_raw_data(data_path):
        integrity = dp.check_integrity()
        dp.save_raw_csv(os.path.join(PROCESSED_DIR, "raw_data.csv"))
        series = dp.preprocess(HUBEI_POPULATION)
        dp.save_compartments(PROCESSED_DIR)
        consistency_lines += check_result_consistency(
            series, HUBEI_POPULATION, ["S", "E", "I", "R"]) or ["compartments consistent"]
        sections.append(("Data loading and field matching", [
            f"mapping accuracy = {100.0 * dp.mapping_accuracy:.1f}%",
            *dp.match_log,
            f"integrity issues: {len(integrity)}",
            *integrity,
        ]))
    else:
        sections.append(("Data loading and field matching", [
            f"could not load {data_path}; real-data steps were skipped"]))

    estimates = None
    if series is not None:
        estimates = run_parameter_estimation(series, HUBEI_POPULATION)
        n_days = len(series["I"])
        write_estimation_report(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                                estimates, HUBEI_POPULATION, n_days)
        sections.append(("Parameter estimation", [
            f"{name}: " + ", ".join(f"{p}={v:.5f}" for p, v in est["params"].items())
            + f" (RMSE={est['RMSE']:.2f})"
            for name, est in estimates.items()
        ]))

        observed_i = series["I"]
        persistence = np.concatenate([[observed_i[0]], observed_i[:-1]])
        predictions = {name: est["predicted_I"] for name, est in estimates.items()}
        predictions["persistence_baseline"] = persistence
        rows = compare_models(observed_i, predictions,
                              os.path.join(RESULTS_DIR, "model_comparison.txt"))
        fit_lines = [f"{name}: R2 = {r_squared(observed_i, pred):.4f}"
                     for name, pred in predictions.items()]
        sections.append(("Model fit assessment", fit_lines))
        sections.append(("Model comparison conclusions", [
            f"best model by MSE: {rows[0]['model']}" if rows else "no comparison available",
            *[f"{r['model']}: MSE={r['MSE']:.2f}, MAE={r['MAE']:.2f}" for r in rows],
        ]))

    # 3. Improved isolation SEIR model
    iso_model = IsolationSEIRModel(dict(ISO_DEFAULTS))
    iso_with = iso_model.solve_ode()
    no_iso = IsolationSEIRModel({**ISO_DEFAULTS, "q": 0.0, "lambda_val": 0.0})
    iso_without = no_iso.solve_ode()
    plot_isolation_comparison(iso_with, iso_without,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    configs["IsolationSEIR"] = iso_model.config
    peak_with = float(iso_with["I"].max())
    peak_without = float(iso_without["I"].max())
    total_with = float(iso_with["R"][-1] + iso_with["H"][-1] + iso_with["I"][-1])
    total_without = float(iso_without["R"][-1] + iso_without["H"][-1] + iso_without["I"][-1])
    for name, res in (("with isolation", iso_with), ("without isolation", iso_without)):
        consistency_lines += _check(res, iso_model.N, list(ISOLATION_STATES),
                                    f"isolation SEIR ({name})")
    sections.append(("Isolation mechanism", [
        f"peak I with isolation = {peak_with:.2f}, without = {peak_without:.2f}",
        f"peak reduction = {100.0 * (1 - peak_with / max(peak_without, 1e-12)):.2f}%",
        f"ever-infected reduction = {100.0 * (1 - total_with / max(total_without, 1e-12)):.2f}%",
    ]))

    # 4. Latent-period infectiousness comparison
    latent = latent_period_comparison({}, 0.5,
                                      os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    sections.append(("Latent-period infectiousness", [
        f"peak I without latent infectiousness = "
        f"{latent['no_latent_infectiousness']['peak_I']:.2f}",
        f"peak I with latent infectiousness = "
        f"{latent['latent_infectiousness']['peak_I']:.2f}",
    ]))

    # 5. Sensitivity analysis
    run_sensitivity_analysis({}, os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
                             os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    sections.append(("Sensitivity analysis", [
        "See results/sensitivity_analysis.csv and results/sensitivity_analysis_summary.txt"]))

    # 6. Spatial Brownian model
    spatial_lines = ["spatial model skipped (--no-spatial)"]
    if include_spatial:
        results, metrics = run_spatial_strategies(
            {}, seed, os.path.join(RESULTS_DIR, "spatial_isolation_comparison.txt"))
        plot_spatial_timeseries(results, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
        frames = save_spatial_frames(results["no_isolation"]["snapshots"],
                                     50, SPATIAL_FRAMES_DIR)
        spatial_lines = [
            f"frames saved: {len(frames)}",
            *[f"{name}: final infected total = {m['final_infected_total']}, "
              f"peak I = {m['peak_I']}, reduction = {m['reduction_vs_no_isolation']:.3f}"
              for name, m in metrics.items()],
        ]
        spatial_res = results["full_isolation"]
        consistency_lines += _check(spatial_res, spatial_res["S"][0] + spatial_res["E"][0]
                                    + spatial_res["I"][0] + spatial_res["R"][0],
                                    ["S", "E", "I", "R"], "spatial model")
    sections.append(("Spatial Brownian transmission", spatial_lines))

    # 7. Configuration and consistency records
    save_json(configs, CONFIG_FILE)
    sections.append(("Result consistency checks", consistency_lines or ["all checks passed"]))

    report_path = os.path.join(REPORTS_DIR, "analysis_summary.txt")
    write_analysis_summary(report_path, sections)
    logger.info("pipeline complete; report written to %s", report_path)
    return report_path


def _check(result, population, keys, label):
    """Run consistency checks on a result and return printable lines."""
    issues = check_result_consistency(result, population, keys)
    if not issues:
        return [f"{label}: consistent"]
    return [f"{label}: {issue}" for issue in issues]


def main(argv=None):
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic study")
    parser.add_argument("--data", default=RAW_DATA_PATH, help="path to epidemic data (xlsx/csv)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed")
    parser.add_argument("--no-spatial", action="store_true", help="skip the spatial model")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    args = parser.parse_args(argv)
    setup_logging(getattr(logging, args.log_level.upper(), logging.INFO))
    try:
        run_pipeline(args.data, args.seed, include_spatial=not args.no_spatial)
    except Exception as exc:  # report unexpected failures without a traceback dump
        logger.error("pipeline failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
