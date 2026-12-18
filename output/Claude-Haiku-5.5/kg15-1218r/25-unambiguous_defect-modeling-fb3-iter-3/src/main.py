"""Command-line entry point that runs every module of the project.

Usage:
    python src/main.py [--config path/to/overrides.json] [--skip-spatial]

Each stage is executed independently: a failing stage is logged and the remaining
stages still run. Outputs are written to output/ (see config.py).
"""

import argparse
import logging
import os
import sys
from datetime import datetime

import numpy as np

import config
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectivity,
    compare_predictions,
    run_sensitivity_analysis,
    summarize_epidemic,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel, build_no_isolation_config
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from visualization import (
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frame,
)

LOGGER = logging.getLogger("epidemic_main")


def setup_logging():
    """Configure console logging for the whole run."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def run_stage(name, func, *args, **kwargs):
    """Run one pipeline stage; log failures and return None instead of aborting."""
    LOGGER.info("== %s", name)
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # keep the other stages running
        LOGGER.error("%s failed: %s", name, exc)
        return None


# ---------------------------------------------------------------- classic models
def check_unusual_sir_parameters(base):
    """Show that unusual SIR parameters are rejected with ValueError, not a crash."""
    lines = []
    for override in ({"gamma": 0.0}, {"beta": -0.05}):
        trial = dict(base)
        trial.update(override)
        try:
            SIRModel(trial).run_simulation()
            lines.append(f"SIR parameters {override} accepted")
        except ValueError as exc:
            LOGGER.warning("unusual SIR parameters %s rejected: %s", override, exc)
            lines.append(f"SIR parameters {override} rejected: {exc}")
    return lines


def run_classic_models(params):
    """Run SI, SIR and SEIR models, produce plots and the SEIR summary file."""
    lines = []

    si_result = SIModel(params["SI"]).run_simulation()
    plot_si_result(si_result, os.path.join(config.IMAGES_DIR, "SI_model_result.png"))
    lines.append(f"SI: final infectious I = {si_result['I'][-1]:.1f} "
                 f"of N = {params['SI']['N']}")

    sir_model = SIRModel(params["SIR"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, os.path.join(config.IMAGES_DIR, "SIR_model_result.png"))
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
                 f"peak I = {sir_result['I'].max():.1f}, "
                 f"final R = {sir_result['R'][-1]:.1f}")
    lines += check_unusual_sir_parameters(params["SIR"])

    seir_model = SEIRModel(params["SEIR"])
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, os.path.join(config.IMAGES_DIR, "SEIR_model_result.png"))
    summary = summarize_epidemic(seir_result)
    seir_lines = [
        "SEIR model summary",
        "=" * 40,
        f"N = {seir_model.N:.0f}",
        f"Basic reproduction number R0 = {summary['R0']:.4f}",
        f"Peak infectious count = {summary['peak_I']:.2f} on day {summary['peak_day']}",
        f"Final recovered count = {summary['final_size']:.2f}",
        f"Days simulated = {seir_model.days}",
    ]
    with open(os.path.join(config.PROCESSED_DATA_DIR, "seir_summary.txt"),
              "w", encoding="utf-8") as handle:
        handle.write("\n".join(seir_lines) + "\n")
    lines.append(f"SEIR: R0 = {summary['R0']:.3f}, peak I = {summary['peak_I']:.1f} "
                 f"on day {summary['peak_day']}")
    return lines


# --------------------------------------------------------------- real data study
def run_real_data_pipeline(params):
    """Load the Hubei data, estimate parameters and compare model predictions."""
    real = params["REAL_DATA"]
    population = float(real["population"])
    processor = DataProcessor(population=population)
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        LOGGER.error("real data could not be loaded from %s; skipping real-data study",
                     config.RAW_DATA_FILE)
        return None
    for issue in processor.validate_raw_data():
        LOGGER.warning("data check: %s", issue)
    processor.preprocess(incubation_days=real["incubation_days"])
    processor.write_standard_files(config.PROCESSED_DATA_DIR)
    obs = processor.get_observations()

    estimator = ParameterEstimator(method=real["method"],
                                   tolerance=real["tolerance"],
                                   max_iterations=real["max_iterations"])
    sir_fit = estimator.fit_sir(obs, population)
    seir_fit = estimator.fit_seir(obs, population)
    metadata = {
        "Source file": config.RAW_DATA_FILE,
        "Rows x columns": f"{processor.row_count} x {processor.column_count}",
        "Population N": f"{population:.0f}",
        "Optimisation method": real["method"],
        "Observed series": "daily active infected I and removed R",
    }
    write_estimation_report(os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"),
                            [sir_fit, seir_fit], metadata)

    observed_i = obs["I"]
    persistence = np.concatenate(([observed_i[0]], observed_i[:-1]))
    errors = compare_predictions(observed_i, {
        "SIR": sir_fit.predictions["I"],
        "SEIR": seir_fit.predictions["I"],
        "Persistence baseline": persistence,
    })
    best = write_model_comparison(os.path.join(config.RESULTS_DIR, "model_comparison.txt"),
                                  errors, "active infected I")

    lines = []
    for fit in (sir_fit, seir_fit):
        params_text = ", ".join(f"{r.parameter_name}={r.fitted_value:.4g}"
                                f"(se {r.error:.2g})" for r in fit.results)
        lines.append(f"{fit.model_name} fit: {params_text}; RMSE={fit.rmse:.2f}")
        rel = fit.rmse / max(float(np.max(observed_i)), 1.0)
        verdict = "good" if rel < 0.1 else "moderate" if rel < 0.3 else "poor"
        lines.append(f"{fit.model_name} fit quality: {verdict} "
                     f"(RMSE is {100 * rel:.1f}% of the peak observed I)")
    for err in errors:
        lines.append(f"{err.model_name}: MSE={err.mse:.2f}, MAE={err.mae:.2f}")
    lines.append(f"Best prediction model by MSE: {best.model_name}")
    return lines


# ------------------------------------------------------------------- isolation
def run_isolation_pipeline(params):
    """Compare the seven-state isolation model with and without isolation."""
    iso_cfg = params["ISOLATION_SEIR"]
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()
    baseline = IsolationSEIRModel(build_no_isolation_config(iso_cfg))
    baseline.solve_ode()
    plot_isolation_comparison(baseline, isolated,
                              os.path.join(config.IMAGES_DIR, "isolation_comparison.png"))
    base_peak = float(baseline.I.max())
    iso_peak = float(isolated.I.max())
    reduction = 100.0 * (1.0 - iso_peak / base_peak) if base_peak > 0 else 0.0
    return [
        f"Peak infectious without isolation: {base_peak:.1f} on day "
        f"{int(np.argmax(baseline.I))}",
        f"Peak infectious with isolation: {iso_peak:.1f} on day "
        f"{int(np.argmax(isolated.I))}",
        f"Peak reduction by isolation: {reduction:.1f}%",
        f"Recovered at day {isolated.days}: without isolation {baseline.R[-1]:.1f}, "
        f"with isolation {isolated.R[-1]:.1f}",
    ]


# --------------------------------------------------------------------- spatial
def _frame_writer(interval):
    """Return a callback that saves a spatial frame every ``interval`` days."""
    def callback(day, model):
        if day % interval == 0:
            path = os.path.join(config.SPATIAL_FRAMES_DIR, "frame_%d.png" % day)
            save_spatial_frame(model.individuals, day, model.grid_size, path)
    return callback


def run_spatial_pipeline(params):
    """Run the Brownian spatial model for every isolation strategy."""
    spatial = params["SPATIAL"]
    lines = []
    reference_history = None
    last_history = None
    for strategy in params["ISOLATION_STRATEGIES"]:
        trial = dict(spatial)
        trial.update({"v1": strategy["v1"], "v2": strategy["v2"],
                      "isolation_duration": strategy["isolation_duration"]})
        model = SpatialBrownianModel(trial)
        is_reference = bool(strategy.get("reference", False))
        callback = _frame_writer(int(spatial["frame_interval"])) if is_reference else None
        np.random.seed(int(spatial["seed"]))
        history = model.run_simulation(frame_callback=callback)
        last_history = history
        if is_reference:
            reference_history = history
        peak_idx = int(np.argmax(history["I"]))
        lines.append(
            f"{strategy['name']}: peak I = {history['I'][peak_idx]:.0f} on day "
            f"{int(history['time'][peak_idx])}, final R = {history['R'][-1]:.0f}, "
            f"final E+I = {(history['E'][-1] + history['I'][-1]):.0f}")
    if reference_history is None:
        reference_history = last_history
    plot_spatial_timeseries(reference_history,
                            os.path.join(config.IMAGES_DIR, "spatial_brownian_timeseries.png"))
    no_iso = next((ln for ln in lines if ln.startswith("no_isolation")), None)
    if no_iso is not None:
        lines.append("Isolation strategies are compared against the no_isolation run "
                     "(same random seed).")
    return lines


# ------------------------------------------------------------ evaluation studies
def run_sensitivity_pipeline(params):
    """Run the SEIR sensitivity analysis and write CSV and summary."""
    sens = params["SENSITIVITY"]
    csv_path = os.path.join(config.RESULTS_DIR, "sensitivity_analysis.csv")
    df, indices = run_sensitivity_analysis(
        params["SEIR"], csv_path,
        parameters=tuple(sens["parameters"]),
        perturbations=tuple(float(p) for p in sens["perturbations"]))
    write_sensitivity_summary(
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"), df, indices)
    lines = [f"{name}: S(peak I)={vals['peak_I']:.3f}, S(final size)={vals['final_size']:.3f}"
             for name, vals in indices.items()]
    return lines


def run_latent_pipeline(params):
    """Compare SEIR models with and without infectiousness during incubation."""
    rows = compare_latent_infectivity(params["SEIR"],
                                      params["LATENT"]["latent_infectivity"])
    write_latent_comparison(os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt"),
                            rows)
    base, latent = rows
    return [f"Peak infected without latent infectiousness: {base['peak_I']:.1f}",
            f"Peak infected with latent infectiousness: {latent['peak_I']:.1f}",
            f"Final size without: {base['final_size']:.1f}, with: {latent['final_size']:.1f}"]


# ------------------------------------------------------------------- reporting
def write_analysis_summary(path, sections):
    """Write the analysis summary report. ``sections`` is a list of (title, lines)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    out = ["Analysis summary", f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for title, body in sections:
        out.append(title)
        out.append("-" * len(title))
        if body:
            out.extend(body)
        else:
            out.append("Not available (see the log for the reason).")
        out.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out))
    return path


def build_report_sections(results):
    """Translate the stage results into report sections."""
    def lines_of(key):
        return results.get(key) or []

    return [
        ("1. Classic model results", lines_of("classic")),
        ("2. Model fit assessment and parameter estimation", lines_of("real")),
        ("3. Isolation strategy analysis (seven-state model)", lines_of("isolation")),
        ("4. Spatial Brownian model (isolation strategies)", lines_of("spatial")),
        ("5. Sensitivity analysis (SEIR)", lines_of("sensitivity")),
        ("6. Latent-period infectiousness comparison", lines_of("latent")),
    ]


# ------------------------------------------------------------------------ main
def main(argv=None):
    """Run the complete project. Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion "
                                     "infectious disease modelling.")
    parser.add_argument("--config", default=None,
                        help="optional JSON file overriding default parameters")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the (slowest) spatial Brownian simulation")
    args = parser.parse_args(argv)

    setup_logging()
    config.ensure_directories()
    try:
        params = config.load_parameters(args.config)
    except ValueError as exc:
        LOGGER.error("invalid configuration: %s", exc)
        return 2
    try:
        config.save_json_config(params, config.CONFIG_FILE)
    except OSError as exc:
        LOGGER.warning("could not save parameter file: %s", exc)

    results = {}
    results["classic"] = run_stage("Classic models (SI, SIR, SEIR)",
                                   run_classic_models, params)
    results["real"] = run_stage("Real data modelling and estimation",
                                run_real_data_pipeline, params)
    results["isolation"] = run_stage("Isolation SEIR model",
                                     run_isolation_pipeline, params)
    if not args.skip_spatial:
        results["spatial"] = run_stage("Spatial Brownian model",
                                       run_spatial_pipeline, params)
    results["sensitivity"] = run_stage("Sensitivity analysis",
                                       run_sensitivity_pipeline, params)
    results["latent"] = run_stage("Latent-period comparison",
                                  run_latent_pipeline, params)
    run_stage("Analysis summary report", write_analysis_summary,
              os.path.join(config.REPORTS_DIR, "analysis_summary.txt"),
              build_report_sections(results))
    LOGGER.info("run finished; outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
