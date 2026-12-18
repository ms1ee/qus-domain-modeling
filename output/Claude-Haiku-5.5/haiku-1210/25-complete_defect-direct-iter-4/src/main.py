"""Command line entry point: runs all models, analyses and writes outputs.

Usage (from the project root):
    python src/main.py

Stages that cannot run (for example when the Hubei Excel file is missing) are
logged and skipped; the remaining stages still run.
"""

from __future__ import annotations

import logging
import sys

import numpy as np

from config_manager import (DATA_OUT_DIR, FRAMES_DIR, IMAGES_DIR, RAW_DATA_FILE,
                            REPORTS_DIR, RESULTS_DIR, load_config)
from data_processing import DataProcessor
from model_evaluation import (compare_models, latent_period_comparison,
                              sensitivity_analysis, summarize_epidemic,
                              summarize_sensitivity)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator
from reporting import (write_analysis_summary, write_csv, write_latent_comparison,
                       write_model_comparison, write_parameter_estimation,
                       write_seir_summary)
from validation import (check_dataframe_integrity, check_result_consistency)
from visualization import (plot_isolation_comparison, plot_observed_vs_fitted,
                           plot_seir, plot_si, plot_sir,
                           plot_spatial_timeseries, save_spatial_frames)

LOGGER = logging.getLogger("main")


def setup_logging() -> None:
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for path in (IMAGES_DIR, FRAMES_DIR, DATA_OUT_DIR, RESULTS_DIR,
                 REPORTS_DIR):
        path.mkdir(parents=True, exist_ok=True)


def run_classic_models(cfg: dict) -> dict:
    """Run the SI, SIR and SEIR models and produce their figures."""
    results = {}

    si_res = SIModel(cfg["si"]).run_simulation()
    plot_si(si_res, IMAGES_DIR / "SI_model_result.png")
    results["SI"] = si_res

    sir_model = SIRModel(cfg["sir"])
    sir_res = sir_model.run_simulation()
    plot_sir(sir_res, IMAGES_DIR / "SIR_model_result.png")
    results["SIR"] = sir_res
    results["R0_SIR"] = sir_model.basic_reproduction_number()
    LOGGER.info("SIR basic reproduction number R0 = %.4f", results["R0_SIR"])

    seir_model = SEIRModel(cfg["seir"])
    seir_res = seir_model.run_simulation()
    plot_seir(seir_res, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_res, DATA_OUT_DIR / "seir_summary.txt")
    results["SEIR"] = seir_res
    return results


def run_real_data(cfg: dict) -> dict | None:
    """Process the Hubei data, estimate parameters and compare models.

    Returns:
        dict with keys "arrays", "dates", "population", "fits", "comparison",
        or None if the data cannot be used.
    """
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        LOGGER.warning("real data unavailable; skipping data-based analysis")
        return None
    processor.clean_data()
    population = float(cfg["real_data"]["population"])
    compartments = processor.compute_compartments(
        population, int(cfg["real_data"]["latent_days"]))
    processor.save_standardized(DATA_OUT_DIR)

    issues = check_dataframe_integrity(
        processor.processed_data,
        ["date", "cumulative_confirmed", "cumulative_deaths",
         "cumulative_recovered"])
    for issue in issues:
        LOGGER.warning("data check: %s", issue)

    arrays = {key: compartments[key].to_numpy(dtype=float)
              for key in ("S", "E", "I", "R")}
    estimator = ParameterEstimator(arrays, population)
    fits = estimator.fit_all()
    write_parameter_estimation(fits, population,
                               RESULTS_DIR / "parameter_estimation.txt")

    predictions = {name: fit["predicted_I"]
                   for name, fit in fits.items() if fit is not None}
    comparison = []
    if predictions:
        comparison = compare_models(arrays["I"], predictions)
        write_model_comparison(comparison, RESULTS_DIR / "model_comparison.txt")
    plot_observed_vs_fitted(compartments["date"].to_numpy(), arrays["I"],
                            predictions,
                            IMAGES_DIR / "real_data_fit.png")
    return {"arrays": arrays, "dates": compartments["date"].to_numpy(),
            "population": population, "fits": fits,
            "comparison": comparison}


def seir_config_from_fit(real: dict | None, cfg: dict) -> dict:
    """Return the SEIR baseline: fitted to the data when available."""
    base = dict(cfg["seir"])
    if real is None:
        return base
    fit = real["fits"].get("SEIR")
    if fit is None:
        return base
    arrays = real["arrays"]
    return {
        "N": real["population"],
        "beta": fit["params"]["beta"],
        "sigma": fit["params"]["sigma"],
        "gamma": fit["params"]["gamma"],
        "S0": float(arrays["S"][0]),
        "E0": float(arrays["E"][0]),
        "I0": float(arrays["I"][0]),
        "R0": float(arrays["R"][0]),
        "days": len(arrays["I"]) - 1,
        "dt": 1.0,
    }


def run_isolation(cfg: dict) -> dict:
    """Run the isolation SEIR model with and without isolation measures."""
    iso_cfg = dict(cfg["isolation_seir"])
    base_cfg = dict(iso_cfg, q=0.0, gamma=0.0, deltaI=0.0, deltaH=0.0,
                    lambda_val=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(base_cfg).as_dict()
    isolated_model = IsolationSEIRModel(iso_cfg)
    isolated = isolated_model.as_dict()
    plot_isolation_comparison(baseline, isolated, isolated_model.N,
                              IMAGES_DIR / "isolation_comparison.png")
    peak_base = float(np.max(baseline["I"]))
    peak_iso = float(np.max(isolated["I"]))
    return {"peak_baseline": peak_base, "peak_isolated": peak_iso,
            "peak_reduction_pct": 100.0 * (peak_base - peak_iso) / peak_base
            if peak_base > 0 else float("nan"),
            "final_infected_baseline": float(
                isolated_model.N - baseline["S"][-1] - baseline["Sq"][-1]),
            "final_infected_isolated": float(
                isolated_model.N - isolated["S"][-1] - isolated["Sq"][-1])}


def run_spatial(cfg: dict) -> dict:
    """Run the spatial Brownian model with and without isolation."""
    sp_cfg = dict(cfg["spatial"])
    model = SpatialBrownianModel(sp_cfg)
    iso_res = model.run_simulation()
    save_spatial_frames(model.snapshots, model.grid_size, FRAMES_DIR,
                        interval=int(sp_cfg.get("frame_interval", 5)))

    base_cfg = dict(sp_cfg, v1=0.0, v2=0.0)
    base_model = SpatialBrownianModel(base_cfg)
    base_res = base_model.run_simulation()
    plot_spatial_timeseries(iso_res, IMAGES_DIR / "spatial_brownian_timeseries.png",
                            baseline=base_res)

    peak_base = float(np.max(base_res["I"]))
    peak_iso = float(np.max(iso_res["I"]))
    return {
        "peak_no_isolation": peak_base,
        "peak_with_isolation": peak_iso,
        "peak_reduction_pct": 100.0 * (peak_base - peak_iso) / peak_base
        if peak_base > 0 else float("nan"),
        "final_size_no_isolation": float(
            base_model.num_individuals - base_res["S"][-1]),
        "final_size_with_isolation": float(
            model.num_individuals - iso_res["S"][-1]),
        "max_isolated": float(np.max(iso_res["isolated"])),
    }


def run_sensitivity(seir_base: dict, cfg: dict) -> tuple:
    """Run the sensitivity analysis and write its CSV and summary files."""
    sens_cfg = cfg["sensitivity"]
    df = sensitivity_analysis(seir_base, sens_cfg["parameters"],
                              sens_cfg["relative_changes"])
    write_csv(df, RESULTS_DIR / "sensitivity_analysis.csv")
    lines = summarize_sensitivity(df)
    write_analysis_summary([("Sensitivity analysis", lines)],
                           RESULTS_DIR / "sensitivity_analysis_summary.txt")
    return df, lines


def build_report(classic: dict, real: dict | None, isolation: dict,
                 spatial: dict, sens_lines: list, latent: dict) -> None:
    """Assemble and write the analysis summary report."""
    sections = []

    fit_lines = []
    if real is not None:
        for name, fit in real["fits"].items():
            if fit is None:
                fit_lines.append(f"{name}: fit unavailable")
            else:
                fit_lines.append(f"{name}: R2 = {fit['r2']:.4f}, "
                                 f"RMSE = {fit['rmse']:.4g}")
    else:
        fit_lines.append("Real data not available; fit assessment skipped.")
    sections.append(("Model fit assessment", fit_lines))

    param_lines = []
    if real is not None:
        for name, fit in real["fits"].items():
            if fit is None:
                continue
            values = ", ".join(f"{k}={v:.5g}" for k, v in fit["params"].items())
            param_lines.append(f"{name}: {values}")
    sections.append(("Parameter estimation results", param_lines))

    pred_lines = []
    if real is not None and real["comparison"]:
        for row in real["comparison"]:
            pred_lines.append(f"{row['model']}: MSE={row['mse']:.4g}, "
                              f"MAE={row['mae']:.4g}")
    sections.append(("Prediction accuracy", pred_lines))

    sections.append(("Sensitivity analysis results", sens_lines))

    comp_lines = []
    if real is not None and real["comparison"]:
        comp_lines.append(f"Best model by MSE on observed I: "
                          f"{real['comparison'][0]['model']}")
    comp_lines.append(f"Isolation: peak infectious reduced by "
                      f"{isolation['peak_reduction_pct']:.2f}%")
    comp_lines.append(f"Spatial Brownian model: peak infectious reduced by "
                      f"{spatial['peak_reduction_pct']:.2f}% with isolation")
    comp_lines.append(f"SIR R0 = {classic['R0_SIR']:.4f}")
    sections.append(("Model comparison conclusions", comp_lines))

    latent_lines = [f"{label}: peak={s['peak_infectious']:.4f}, "
                    f"final size={s['final_size']:.4f}"
                    for label, s in latent.items()]
    sections.append(("Latent period infectiousness", latent_lines))
    write_analysis_summary(sections, REPORTS_DIR / "analysis_summary.txt")


def main(argv=None) -> int:
    """Run the full program.

    Returns:
        0 on completion (individual stage failures are logged).
    """
    del argv  # no command line options
    setup_logging()
    ensure_output_dirs()
    cfg = load_config()

    classic = run_classic_models(cfg)
    for name in ("SI", "SIR", "SEIR"):
        issues = check_result_consistency(
            classic[name], ["S", "I"] if name == "SI" else
            (["S", "I", "R"] if name == "SIR" else ["S", "E", "I", "R"]))
        for issue in issues:
            LOGGER.warning("%s result: %s", name, issue)

    real = None
    try:
        real = run_real_data(cfg)
    except (ValueError, RuntimeError) as exc:
        LOGGER.error("real data analysis failed: %s", exc)

    seir_base = seir_config_from_fit(real, cfg)
    isolation = run_isolation(cfg)
    spatial = run_spatial(cfg)

    try:
        _, sens_lines = run_sensitivity(seir_base, cfg)
    except ValueError as exc:
        LOGGER.error("sensitivity analysis failed: %s", exc)
        sens_lines = [f"Sensitivity analysis failed: {exc}"]

    latent = latent_period_comparison(seir_base)
    write_latent_comparison(latent, RESULTS_DIR / "latent_period_comparison.txt")

    build_report(classic, real, isolation, spatial, sens_lines, latent)
    LOGGER.info("all outputs written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
