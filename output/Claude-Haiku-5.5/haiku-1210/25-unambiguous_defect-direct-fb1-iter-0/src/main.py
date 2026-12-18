"""Main entry point for the epidemic modelling project.

Run with ``python src/main.py``. Every step is executed even if an earlier
step fails; failures are logged and reported in the analysis summary.
"""

from __future__ import annotations

import logging
import sys

import numpy as np

import settings
from analysis import (run_isolation_comparison,
                      run_latent_period_comparison,
                      run_sensitivity_analysis,
                      run_spatial_isolation_scenarios, summarize_isolation,
                      summarize_latent, summarize_sensitivity,
                      summarize_spatial, write_sensitivity_csv)
from data_processing import (DataProcessor, backup_raw_data,
                             series_to_arrays)
from model_comparison import evaluate_predictions, write_model_comparison
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir, write_parameter_report
from reporting import (format_table, write_analysis_summary,
                       write_seir_summary, write_text)
from visualization import (plot_isolation_comparison, plot_seir_model,
                           plot_si_model, plot_sir_model,
                           plot_spatial_frames, plot_spatial_timeseries)

logger = logging.getLogger("epidemic")


def setup_logging():
    """Configure console logging for the whole program."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def run_step(name, func, *args):
    """Run one pipeline step; returns its value or None on failure."""
    logger.info("Starting step: %s", name)
    try:
        value = func(*args)
    except Exception:  # keep the pipeline running; the error is logged
        logger.exception("Step failed: %s", name)
        return None
    logger.info("Finished step: %s", name)
    return value


def run_classic_models(params):
    """SI, SIR and SEIR simulations with their figures."""
    images = settings.IMAGES_DIR
    si_result = SIModel(params["si"]).run_simulation()
    plot_si_model(si_result, images / "SI_model_result.png")

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, images / "SIR_model_result.png",
                   beta=sir_model.beta, gamma=sir_model.gamma)
    logger.info("SIR basic reproduction number R0 = %.4f",
                sir_model.basic_reproduction_number())

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, images / "SEIR_model_result.png")
    write_seir_summary(settings.PROCESSED_DIR / "seir_summary.txt",
                       seir_result, seir_model.N)
    return {"si": si_result, "sir": sir_result, "sir_model": sir_model,
            "seir": seir_result, "seir_model": seir_model}


def run_real_data_pipeline(params):
    """Load real data, derive S/E/I/R, estimate parameters and compare."""
    data_params = params["data"]
    population = float(data_params["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(settings.RAW_DATA_FILE):
        raise RuntimeError(f"cannot load {settings.RAW_DATA_FILE}")
    backup_raw_data(settings.RAW_DATA_FILE, settings.BACKUP_DIR)
    processor.clean_data()
    series = processor.compute_seir_series(
        population, data_params["exposed_lead_days"])
    processor.save_standard_series(series, settings.PROCESSED_DIR)
    observed = series_to_arrays(series)
    n_days = len(series)

    estimates = {}
    for label, fitter in (("SIR", fit_sir), ("SEIR", fit_seir)):
        try:
            estimates[label] = fitter(observed, population)
        except (ValueError, RuntimeError) as exc:
            logger.error("%s parameter estimation failed: %s", label, exc)
    write_parameter_report(estimates,
                           settings.RESULTS_DIR / "parameter_estimation.txt",
                           population, n_days)

    predictions = {"persistence baseline": np.concatenate(
        ([observed["I"][0]], observed["I"][:-1]))}
    for label, result in estimates.items():
        predictions[f"{label} fit"] = result["predicted"]["I"]
    comparison = evaluate_predictions(observed["I"], predictions)
    write_model_comparison(comparison,
                           settings.RESULTS_DIR / "model_comparison.txt",
                           "active infectious cases I(t)", n_days)
    return {"processor": processor, "estimates": estimates,
            "comparison": comparison, "series": series}


def run_isolation_pipeline(params):
    """Seven-state isolation model with and without isolation."""
    baseline, isolated = run_isolation_comparison(params["isolation"])
    plot_isolation_comparison(baseline, isolated,
                              settings.IMAGES_DIR / "isolation_comparison.png")
    return {"baseline": baseline, "isolated": isolated,
            "population": params["isolation"]["N"]}


def run_spatial_pipeline(params):
    """Spatial Brownian simulation, animation frames and isolation scenarios."""
    spatial_params = dict(params["spatial"])
    frame_interval = int(spatial_params.pop("frame_interval", 5))
    model = SpatialBrownianModel(spatial_params)
    result = model.run_simulation(record_snapshots=True)
    plot_spatial_timeseries(result,
                            settings.IMAGES_DIR /
                            "spatial_brownian_timeseries.png")
    frames = plot_spatial_frames(result["snapshots"], model.grid_size,
                                 settings.SPATIAL_FRAMES_DIR, frame_interval)
    result.pop("snapshots", None)
    scenarios = run_spatial_isolation_scenarios(spatial_params)
    write_text(settings.RESULTS_DIR / "spatial_isolation_scenarios.txt",
               summarize_spatial(scenarios))
    return {"result": result, "scenarios": scenarios,
            "frames": len(frames)}


def run_sensitivity_pipeline(params):
    """SEIR sensitivity analysis: CSV data and summary text."""
    rows = run_sensitivity_analysis(params["seir"])
    write_sensitivity_csv(rows,
                          settings.RESULTS_DIR / "sensitivity_analysis.csv")
    write_text(settings.RESULTS_DIR / "sensitivity_analysis_summary.txt",
               summarize_sensitivity(rows))
    return rows


def run_latent_pipeline(params):
    """Latent-period infectiousness comparison."""
    rows = run_latent_period_comparison(params["seir"])
    write_text(settings.RESULTS_DIR / "latent_period_comparison.txt",
               summarize_latent(rows, params["seir"]["days"]))
    return rows


def build_report_sections(params, classic, real, isolation, spatial,
                          sensitivity_rows, latent_rows, failures):
    """Assemble the sections of the analysis summary."""
    sections = []

    lines = []
    if classic:
        si, sir, seir = classic["si"], classic["sir"], classic["seir"]
        lines.append(f"SI: final infectious I(T) = {si['I'][-1]:.2f} "
                     f"out of N = {params['si']['N']}")
        lines.append(
            f"SIR: R0 = beta/gamma = "
            f"{classic['sir_model'].basic_reproduction_number():.3f}; peak "
            f"infectious = {sir['I'].max():.2f} (day "
            f"{int(np.argmax(sir['I']))})")
        lines.append(
            f"SEIR: R0 = {seir['R0_basic']:.3f}; peak infectious = "
            f"{seir['I'].max():.2f} (day {int(np.argmax(seir['I']))}); "
            f"final susceptible = {seir['S'][-1]:.2f}")
    else:
        lines.append("Not available: the classic models failed (see log).")
    sections.append(("Classic infectious disease models", lines))

    lines = []
    if real:
        issues = real["processor"].issues
        lines.append("Data integrity: " + ("no issues found" if not issues
                                           else "; ".join(issues)))
        for label, est in real["estimates"].items():
            params_text = ", ".join(f"{k} = {v:.4g}"
                                    for k, v in est["parameters"].items())
            lines.append(f"{label}: {params_text}, R0 = {est['R0']:.4g}")
            for name, value in est["std_errors"].items():
                lines.append(f"  standard error of {name}: {value:.3g}")
        if not real["estimates"]:
            lines.append("No parameter estimates could be produced.")
    else:
        lines.append("Not available: real-data pipeline failed (see log).")
    sections.append(("Parameter estimation results", lines))

    lines = []
    if real:
        for label, est in real["estimates"].items():
            m = est["metrics"]
            lines.append(f"{label}: RMSE(I) = {m['rmse_I']:.4g}, "
                         f"R^2(I) = {m['r2_I']:.4f}, RMSE(R) = "
                         f"{m['rmse_R']:.4g}, R^2(R) = {m['r2_R']:.4f}")
    if not lines:
        lines.append("Not available.")
    sections.append(("Model fit assessment", lines))

    lines = []
    if real and real["comparison"]:
        lines.extend(format_table(real["comparison"],
                                  ["model", "MSE", "RMSE", "MAE", "n"]))
    else:
        lines.append("Not available.")
    sections.append(("Prediction accuracy", lines))

    lines = (summarize_sensitivity(sensitivity_rows)
             if sensitivity_rows else ["Not available."])
    sections.append(("Sensitivity analysis", lines))

    lines = []
    if isolation:
        lines.extend(summarize_isolation(isolation["baseline"],
                                         isolation["isolated"],
                                         isolation["population"]))
    if spatial:
        lines.append("")
        lines.extend(summarize_spatial(spatial["scenarios"]))
    if latent_rows:
        lines.append("")
        lines.extend(summarize_latent(latent_rows, params["seir"]["days"]))
    if not lines:
        lines.append("Not available.")
    sections.append(("Model comparison conclusions", lines))

    if real and real["comparison"]:
        best = real["comparison"][0]["model"]
        sections.append(("Overall conclusion", [
            f"Best prediction accuracy on active infections: {best}.",
            "The isolation, spatial and latent-period results above quantify "
            "how interventions and latent infectiousness change outcomes.",
        ]))
    if failures:
        sections.append(("Failed steps", [", ".join(failures)]))
    return sections


def main(argv=None):
    """Run the complete pipeline. Returns 0 on full success, 1 otherwise."""
    setup_logging()
    settings.ensure_directories()
    params = settings.load_configuration()
    failures = []

    def step(name, func, *args):
        value = run_step(name, func, *args)
        if value is None:
            failures.append(name)
        return value

    classic = step("classic models", run_classic_models, params)
    real = step("real data pipeline", run_real_data_pipeline, params)
    isolation = step("isolation comparison", run_isolation_pipeline, params)
    spatial = step("spatial simulation", run_spatial_pipeline, params)
    sensitivity_rows = step("sensitivity analysis",
                            run_sensitivity_pipeline, params)
    latent_rows = step("latent period comparison", run_latent_pipeline,
                       params)

    sections = build_report_sections(params, classic, real, isolation,
                                     spatial, sensitivity_rows or None,
                                     latent_rows, failures)
    step("analysis report", write_analysis_summary,
         settings.REPORTS_DIR / "analysis_summary.txt", sections)

    if failures:
        logger.error("Completed with failed steps: %s", ", ".join(failures))
        return 1
    logger.info("All steps completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
