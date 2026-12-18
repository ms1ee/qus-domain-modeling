"""Command-line entry point: runs all models, the data pipeline and the analyses.

Usage:  python src/main.py [--data PATH] [--frame-interval N] [--log-level LEVEL]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (IMAGES_DIR, PARAMETER_FILE, PROCESSED_DATA_DIR,  # noqa: E402
                    RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, SPATIAL_FRAMES_DIR,
                    HUBEI_POPULATION, ensure_directories, read_json, setup_logging,
                    write_json)
from data_processing import DataProcessor  # noqa: E402
from evaluation import (compare_models, run_latent_period_comparison,  # noqa: E402
                        run_sensitivity_analysis, write_analysis_summary)
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from models.validation import check_result_consistency  # noqa: E402
from parameter_estimation import (ParameterEstimator,  # noqa: E402
                                  write_estimation_report)
from visualization import (plot_isolation_comparison, plot_seir,  # noqa: E402
                           plot_si, plot_sir, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("main")


def load_parameters() -> dict:
    """Load model parameter sections from the JSON configuration file.

    The file is created with the built-in PRD defaults when it does not exist.
    """
    defaults = {"SI": SI_DEFAULTS, "SIR": SIR_DEFAULTS, "SEIR": SEIR_DEFAULTS,
                "ISOLATION": ISO_DEFAULTS, "SPATIAL": SPATIAL_DEFAULTS}
    stored = read_json(PARAMETER_FILE)
    if not stored:
        write_json(PARAMETER_FILE, defaults)
        logger.info("Wrote default parameter file to %s", PARAMETER_FILE)
    return {name: {**values, **(stored.get(name) if isinstance(stored.get(name), dict) else {})}
            for name, values in defaults.items()}


def _log_issues(label: str, issues: list[str]) -> None:
    if issues:
        for issue in issues:
            logger.warning("%s consistency check: %s", label, issue)
    else:
        logger.info("%s consistency check passed", label)


def run_si(params: dict):
    model = SIModel(params["SI"])
    result = model.run_simulation()
    _log_issues("SI", check_result_consistency(result, model.N, ("S", "I")))
    plot_si(result, IMAGES_DIR / "SI_model_result.png")
    return result


def run_sir(params: dict):
    # Demonstrate the parameter validation mechanism with invalid configurations.
    bad_configs = [
        {"beta": -0.1},
        {"gamma": 0},
        {"days": 0},
        {"N": 0},
        {"I0": -5},
    ]
    for bad in bad_configs:
        try:
            SIRModel(bad)
        except ValueError as exc:
            logger.warning("Rejected invalid SIR configuration %s: %s", bad, exc)
    model = SIRModel(params["SIR"])
    result = model.run_simulation()
    logger.info("SIR basic reproduction number R0 = beta/gamma = %.4f",
                model.basic_reproduction_number)
    _log_issues("SIR", check_result_consistency(result, model.N, ("S", "I", "R")))
    plot_sir(result, IMAGES_DIR / "SIR_model_result.png")
    return result


def run_seir(params: dict):
    model = SEIRModel(params["SEIR"])
    result = model.run_simulation()
    _log_issues("SEIR", check_result_consistency(result, model.N, ("S", "E", "I", "R")))
    plot_seir(result, IMAGES_DIR / "SEIR_model_result.png")
    peak = int(np.argmax(result["I"]))
    summary = [
        "SEIR model summary",
        f"Population N: {model.N}",
        f"beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, r={model.r}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious: {result['I'][peak]:.2f} on day {peak}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]
    (PROCESSED_DATA_DIR / "seir_summary.txt").write_text("\n".join(summary) + "\n",
                                                         encoding="utf-8")
    return result


def _solve_isolation(overrides: dict) -> dict:
    model = IsolationSEIRModel(overrides)
    model.solve_ode()
    return {"time": np.arange(model.days + 1, dtype=float), "S": model.S, "E": model.E,
            "I": model.I, "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}


def run_isolation(params: dict) -> dict:
    iso = params["ISOLATION"]
    before = _solve_isolation({**iso, "isolation_enabled": False})
    after = _solve_isolation({**iso, "isolation_enabled": True})
    plot_isolation_comparison(before, after, IMAGES_DIR / "isolation_comparison.png")
    return {"before": before, "after": after}


def run_spatial(params: dict, frame_interval: int) -> dict:
    base = params["SPATIAL"]
    with_iso = SpatialBrownianModel({**base, "isolation_enabled": True,
                                     "store_frames": True}).run_simulation()
    without = SpatialBrownianModel({**base, "isolation_enabled": False,
                                    "store_frames": False}).run_simulation()
    plot_spatial_timeseries({"With isolation": with_iso, "Without isolation": without},
                            IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(with_iso["frames"], int(base["grid_size"]),
                                 SPATIAL_FRAMES_DIR, every=frame_interval)
    return {"with": with_iso, "without": without, "frame_count": len(frames)}


def run_data_pipeline(params: dict, data_path: Path) -> dict:
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        raise RuntimeError(f"cannot load epidemic data from {data_path}")
    daily = processor.compute_daily_series(HUBEI_POPULATION)
    files = processor.export_standard_files(PROCESSED_DATA_DIR)

    estimator = ParameterEstimator(HUBEI_POPULATION)
    infected = daily["I"].to_numpy(dtype=float)
    removed = daily["R"].to_numpy(dtype=float)
    exposed = daily["E"].to_numpy(dtype=float)
    sir_fit = estimator.fit("SIR", infected, removed)
    seir_fit = estimator.fit("SEIR", infected, removed, exposed=exposed)
    write_estimation_report([sir_fit, seir_fit], RESULTS_DIR / "parameter_estimation.txt",
                            HUBEI_POPULATION)

    predictions = {
        "SIR": estimator.predict(sir_fit, infected, removed),
        "SEIR": estimator.predict(seir_fit, infected, removed, exposed),
    }
    rows = compare_models(infected, removed, predictions, RESULTS_DIR / "model_comparison.txt")
    return {"processor": processor, "daily": daily, "files": files,
            "estimates": [sir_fit, seir_fit], "comparison": rows}


def run_evaluation(params: dict) -> dict:
    table, elasticities = run_sensitivity_analysis(
        params["SEIR"], RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent = run_latent_period_comparison(params["SEIR"],
                                          RESULTS_DIR / "latent_period_comparison.txt")
    return {"sensitivity_rows": len(table), "elasticities": elasticities, "latent": latent}


def write_report(params: dict, isolation, spatial, data, evaluation, failures: list[str]) -> str:
    """Assemble output/reports/analysis_summary.txt from the results of all steps."""
    sections: dict[str, list[str]] = {}

    fit_lines: list[str] = []
    if isolation:
        peak_before = float(np.max(isolation["before"]["I"]))
        peak_after = float(np.max(isolation["after"]["I"]))
        change = (peak_after - peak_before) / peak_before * 100 if peak_before > 0 else 0.0
        fit_lines.append(f"Isolation: peak infectious {peak_before:.1f} -> {peak_after:.1f} "
                         f"({change:+.1f}%); isolation is "
                         f"{'effective' if peak_after < peak_before else 'not effective'}.")
    if spatial:
        peak_w = float(np.max(spatial["with"]["I"]))
        peak_wo = float(np.max(spatial["without"]["I"]))
        fit_lines.append(f"Spatial model: peak infectious with isolation {peak_w:.1f}, "
                         f"without isolation {peak_wo:.1f}; final removed "
                         f"{spatial['with']['R'][-1]:.0f} vs {spatial['without']['R'][-1]:.0f}.")
    if data:
        fit_lines.append(f"Data fit: SIR RMSE {data['estimates'][0].error:.2f} persons, "
                         f"SEIR RMSE {data['estimates'][1].error:.2f} persons.")
        fit_lines.append(f"Column matching accuracy: {data['processor'].match_accuracy:.0%}")
    sections["Model fit assessment"] = fit_lines or ["Data-driven fit not available."]

    est_lines: list[str] = []
    if data:
        for est in data["estimates"]:
            est_lines.append(f"{est.model_name}: beta={est.fitted_beta:.6f}, "
                             f"gamma={est.fitted_gamma:.6f}"
                             + (f", sigma={est.fitted_sigma:.6f}" if est.fitted_sigma else "")
                             + f", RMSE={est.error:.2f}, algorithm={est.algorithm}")
    sections["Parameter estimation results"] = est_lines or ["Not available (data not loaded)."]

    pred_lines: list[str] = []
    if data:
        for row in data["comparison"]:
            pred_lines.append(f"{row['model']}: MSE={row['MSE']:.4e}, MAE={row['MAE']:.4e}")
    sections["Prediction accuracy analysis"] = pred_lines or ["Not available (data not loaded)."]

    sens_lines: list[str] = []
    if evaluation:
        ranked = sorted(evaluation["elasticities"].items(),
                        key=lambda item: abs(item[1]) if item[1] == item[1] else -1.0,
                        reverse=True)
        sens_lines += [f"{name}: elasticity {value:.4f}" for name, value in ranked]
    sections["Sensitivity analysis results"] = sens_lines or ["Not available."]

    concl: list[str] = []
    if data:
        best = min(data["comparison"], key=lambda r: r["MSE"])
        concl.append(f"Best-fitting model on the Hubei data: {best['model']}.")
    if evaluation:
        latent = evaluation["latent"]
        concl.append(f"Latent infectiousness raises the SEIR peak by "
                     f"{latent['difference']:.2f} individuals.")
    sections["Model comparison conclusions"] = concl or ["Not available."]

    sections["Data integrity notes"] = (
        data["processor"].check_integrity() if data else ["No data loaded."])
    sections["Failures"] = failures or ["None"]
    return write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)


def _attempt(label: str, failures: list[str], func, *args):
    """Run one pipeline step; record failures so the remaining steps still execute."""
    try:
        return func(*args)
    except Exception as exc:  # keep the program running and report the failure
        logger.error("%s failed: %s", label, exc)
        failures.append(f"{label}: {exc}")
        return None


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Infectious disease model suite")
    parser.add_argument("--data", type=Path, default=RAW_DATA_FILE,
                        help="path to the Hubei COVID-19 Excel file")
    parser.add_argument("--frame-interval", type=int, default=5,
                        help="save a spatial frame every N days")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    setup_logging(getattr(logging, args.log_level.upper(), logging.INFO))
    ensure_directories()
    params = load_parameters()
    failures: list[str] = []

    _attempt("SI model", failures, run_si, params)
    _attempt("SIR model", failures, run_sir, params)
    _attempt("SEIR model", failures, run_seir, params)
    isolation = _attempt("Isolation SEIR model", failures, run_isolation, params)
    spatial = _attempt("Spatial Brownian model", failures, run_spatial, params,
                       args.frame_interval)
    data = _attempt("Data pipeline", failures, run_data_pipeline, params, args.data)
    evaluation = _attempt("Model evaluation", failures, run_evaluation, params)
    _attempt("Analysis report", failures, write_report, params, isolation, spatial,
             data, evaluation, failures)

    if failures:
        logger.error("Completed with %d failure(s)", len(failures))
        return 1
    logger.info("All steps completed; outputs written to %s", RESULTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
