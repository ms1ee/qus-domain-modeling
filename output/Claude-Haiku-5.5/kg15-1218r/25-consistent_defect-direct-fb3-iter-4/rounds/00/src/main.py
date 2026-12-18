"""Main entry point: runs every model, the data pipeline, parameter
estimation, the isolation and spatial experiments, the evaluation and the
report.

Usage:  python src/main.py
"""

import logging
import sys

from config import (DEFAULT_PARAMETERS, EPIDEMIC_DATA_PATH, HUBEI_POPULATION,
                    IMAGES_DIR, LATENT_DAYS, MODEL_CONFIG_PATH,
                    PROCESSED_DATA_DIR, RAW_CSV_PATH, REPORTS_DIR,
                    RESULTS_DIR, SPATIAL_FRAMES_DIR, BACKUP_DIR,
                    ensure_output_dirs, save_json)
from data_processing import (DataProcessor, backup_file,
                             check_data_integrity, compute_compartments,
                             save_processed_series)
from model_evaluation import (latent_period_comparison, prediction_errors,
                              run_sensitivity, write_analysis_report,
                              write_model_comparison,
                              write_sensitivity_outputs,
                              check_compartment_consistency)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (fit_seir, fit_sir,
                                  write_estimation_report)
from visualization import (plot_isolation_comparison, plot_seir, plot_si,
                           plot_sir, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("main")

ISOLATION_DEFAULTS = DEFAULT_PARAMETERS["isolation"]
SPATIAL_DEFAULTS = DEFAULT_PARAMETERS["spatial"]


def setup_logging():
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")


def run_basic_models():
    """Run SI, SIR and SEIR with the PRD parameters and plot them."""
    results = {}
    si_result = SIModel().run_simulation()
    plot_si(si_result, IMAGES_DIR / "SI_model_result.png")
    results["si"] = si_result

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, IMAGES_DIR / "SIR_model_result.png")
    logger.info("SIR basic reproduction number R0 = %.3f",
                sir_model.basic_reproduction_number)
    results["sir"] = sir_result

    seir_result = SEIRModel().run_simulation()
    plot_seir(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, PROCESSED_DATA_DIR / "seir_summary.txt")
    results["seir"] = seir_result
    return results


def write_seir_summary(result, path):
    """Write a short text summary of the SEIR simulation."""
    lines = ["SEIR simulation summary", "=" * 30,
             f"R0 (beta*r/gamma) = {result['R0_basic']:.4f}",
             f"final susceptible = {result['S'][-1]:.2f}",
             f"final exposed     = {result['E'][-1]:.2f}",
             f"final infectious  = {result['I'][-1]:.2f}",
             f"final recovered   = {result['R'][-1]:.2f}",
             f"peak infectious   = {result['I'].max():.2f} on day "
             f"{int(result['time'][result['I'].argmax()])}"]
    try:
        PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        logger.error("Could not write SEIR summary: %s", exc)


def demonstrate_parameter_checks():
    """Exercise the SIR edge cases and return the messages for the report."""
    messages = []
    try:
        model = SIRModel({"gamma": 0.0})
        model.run_simulation()
        messages.append("gamma = 0 accepted: R0 is infinite and the "
                        "simulation runs (SI behaviour).")
    except ValueError as exc:
        messages.append(f"unexpected error for gamma = 0: {exc}")

    bad_cases = [
        ("negative beta", {"beta": -0.1}),
        ("negative gamma", {"gamma": -0.1}),
        ("inconsistent initial conditions", {"N": 1000, "S0": 900,
                                             "I0": 1, "R0": 0}),
        ("non-integer days", {"days": 10.5}),
        ("invalid time step", {"dt": 0.3}),
        ("non-numeric N", {"N": "abc"}),
    ]
    for label, config in bad_cases:
        try:
            SIRModel(config)
            messages.append(f"{label}: NOT detected")
        except ValueError as exc:
            messages.append(f"{label}: detected -> {exc}")
    for line in messages:
        logger.info(line)
    return messages


def run_data_pipeline():
    """Load, match, check and preprocess the Hubei data.

    Returns (compartment DataFrame, DataProcessor) or None when the data
    file cannot be loaded.
    """
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_DATA_PATH):
        logger.error("Real data could not be loaded from %s; "
                     "data-based steps are skipped.", EPIDEMIC_DATA_PATH)
        return None
    for line in processor.match_log:
        logger.info(line)
    processor.save_raw_csv(RAW_CSV_PATH)
    backup_file(EPIDEMIC_DATA_PATH, BACKUP_DIR)

    issues = check_data_integrity(processor.raw_data)
    for issue in issues:
        logger.warning("data integrity: %s", issue)

    population = DEFAULT_PARAMETERS["data"]["population"]
    compartments = compute_compartments(processor.raw_data, population,
                                        LATENT_DAYS)
    save_processed_series(compartments, PROCESSED_DATA_DIR)
    return compartments, processor, issues


def run_estimation_and_comparison(compartments):
    """Fit SIR and SEIR to the data, then compare predictions with data."""
    n_pop = float(HUBEI_POPULATION)
    obs_i = compartments["I"].to_numpy(dtype=float)
    obs_r = compartments["R"].to_numpy(dtype=float)
    e0 = float(compartments["E"].iloc[0])
    n_days = len(obs_i)

    sir_fit = fit_sir(obs_i, obs_r, n_pop)
    seir_fit = fit_seir(obs_i, obs_r, n_pop, e0=e0)
    write_estimation_report(sir_fit, seir_fit,
                            RESULTS_DIR / "parameter_estimation.txt")

    i0 = float(obs_i[0])
    r0 = float(obs_r[0])
    sir_pred = SIRModel({"N": n_pop, "beta": sir_fit["beta"],
                         "gamma": sir_fit["gamma"], "I0": i0, "R0": r0,
                         "days": n_days - 1, "dt": 1.0}).run_simulation()
    seir_pred = SEIRModel({"N": n_pop, "beta": seir_fit["beta_eff"],
                           "r": 1.0, "sigma": seir_fit["sigma"],
                           "gamma": seir_fit["gamma"],
                           "S0": n_pop - e0 - i0 - r0, "E0": e0,
                           "I0": i0, "R0": r0, "days": n_days - 1,
                           "dt": 1.0}).run_simulation()
    naive = [obs_i[0]] + list(obs_i[:-1])

    predictions = {"SIR (fitted)": sir_pred["I"],
                   "SEIR (fitted)": seir_pred["I"],
                   "Naive last-value": naive}
    metrics = write_model_comparison(obs_i, predictions,
                                     RESULTS_DIR / "model_comparison.txt")
    consistent = check_compartment_consistency(
        {"S": compartments["S"].to_numpy(), "E": compartments["E"].to_numpy(),
         "I": obs_i, "R": obs_r}, ["S", "E", "I", "R"], n_pop)
    return {"sir": sir_fit, "seir": seir_fit, "metrics": metrics,
            "consistent": consistent}


def run_isolation_experiment():
    """Compare the isolation model with and without isolation measures."""
    base = dict(ISOLATION_DEFAULTS)
    scenarios = {}
    no_isolation = dict(base, q=0.0)
    strong = dict(base, q=1e-4)
    for label, cfg in (("no isolation (q=0)", no_isolation),
                       ("PRD isolation (q=1e-6)", base),
                       ("strong isolation (q=1e-4)", strong)):
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        scenarios[label] = {"time": model.time, "I": model.I, "H": model.H,
                            "R": model.R}
    plot_isolation_comparison(scenarios, IMAGES_DIR / "isolation_comparison.png")
    peaks = {label: float(res["I"].max()) for label, res in scenarios.items()}
    return peaks


def run_spatial_experiment():
    """Run the spatial Brownian model with and without isolation."""
    with_iso = SpatialBrownianModel(dict(SPATIAL_DEFAULTS, seed=42))
    res_iso = with_iso.run_simulation(snapshot_every=5)
    no_iso = SpatialBrownianModel(dict(SPATIAL_DEFAULTS, seed=42,
                                       v1=0.0, v2=0.0))
    res_no = no_iso.run_simulation()

    plot_spatial_timeseries(res_iso,
                            IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(res_iso["snapshots"], SPATIAL_FRAMES_DIR,
                                 with_iso.grid_size)
    summary = {
        "frames_written": len(frames),
        "peak_I_with_isolation": float(res_iso["I"].max()),
        "peak_I_without_isolation": float(res_no["I"].max()),
        "final_R_with_isolation": float(res_iso["R"][-1]),
        "final_R_without_isolation": float(res_no["R"][-1]),
    }
    return summary


def run_evaluation():
    """Sensitivity analysis and latent-period comparison."""
    sir_base = {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None,
                "I0": 1, "R0": 0, "days": 100, "dt": 1.0}
    seir_base = dict(DEFAULT_PARAMETERS["seir"], S0=9999)
    seir_base.pop("r", None)
    seir_base["r"] = DEFAULT_PARAMETERS["seir"]["r"]
    seir_base["dt"] = 1.0

    frames = [run_sensitivity("SIR", sir_base, ["beta", "gamma"]),
              run_sensitivity("SEIR", seir_base,
                              ["beta", "sigma", "gamma", "r"])]
    import pandas as pd
    sensitivity_df = pd.concat(frames, ignore_index=True)
    write_sensitivity_outputs(sensitivity_df,
                              RESULTS_DIR / "sensitivity_analysis.csv",
                              RESULTS_DIR / "sensitivity_analysis_summary.txt")

    latent = latent_period_comparison(seir_base,
                                      RESULTS_DIR / "latent_period_comparison.txt")
    return latent


def write_report(sections):
    """Write output/reports/analysis_summary.txt."""
    return write_analysis_report(sections, REPORTS_DIR / "analysis_summary.txt")


def main(argv=None):
    """Run the complete workflow. Returns a process exit code."""
    setup_logging()
    ensure_output_dirs()
    save_json(DEFAULT_PARAMETERS, MODEL_CONFIG_PATH)
    sections = []

    try:
        basic = run_basic_models()
        sections.append(("Classic models", [
            f"SI final infected: {basic['si']['I'][-1]:.2f}",
            f"SIR R0 = beta/gamma = {0.05 / 0.1:.3f}",
            f"SIR peak infected: {basic['sir']['I'].max():.2f}",
            f"SEIR peak infected: {basic['seir']['I'].max():.2f}",
            f"SEIR R0 = {basic['seir']['R0_basic']:.3f}",
        ]))
    except (ValueError, OSError, RuntimeError) as exc:
        logger.error("Basic model run failed: %s", exc)
        sections.append(("Classic models", [f"failed: {exc}"]))

    sections.append(("Parameter validation checks", demonstrate_parameter_checks()))

    try:
        pipeline = run_data_pipeline()
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        logger.error("Data pipeline failed: %s", exc)
        pipeline = None
    if pipeline is None:
        sections.append(("Real data modelling", ["data could not be loaded"]))
    else:
        compartments, processor, issues = pipeline
        lines = [f"column mapping accuracy: {processor.mapping_accuracy:.0%}"]
        lines += processor.match_log
        lines.append(f"integrity issues: {len(issues)}")
        lines += issues
        try:
            est = run_estimation_and_comparison(compartments)
            sir_fit, seir_fit = est["sir"], est["seir"]
            lines += [
                f"SIR fit: beta={sir_fit['beta']:.4f}, "
                f"gamma={sir_fit['gamma']:.4f}, R0={sir_fit['R0']:.3f}, "
                f"RMSE(I)={sir_fit['rmse_I']:.2f}",
                f"SEIR fit: beta*r={seir_fit['beta_eff']:.4f}, "
                f"sigma={seir_fit['sigma']:.4f}, "
                f"gamma={seir_fit['gamma']:.4f}, "
                f"R0={seir_fit['R0']:.3f}, RMSE(I)={seir_fit['rmse_I']:.2f}",
                "model comparison (MSE/MAE):",
            ]
            for name, m in est["metrics"].items():
                lines.append(f"  {name}: MSE={m['MSE']:.2f}, MAE={m['MAE']:.2f}")
            lines.append(f"compartment consistency: {est['consistent']}")
        except (ValueError, RuntimeError) as exc:
            logger.error("Parameter estimation failed: %s", exc)
            lines.append(f"parameter estimation failed: {exc}")
        sections.append(("Real data modelling and parameter estimation", lines))

    try:
        peaks = run_isolation_experiment()
        sections.append(("Isolation SEIR model", [
            f"peak infectious {label}: {value:.2f}" for label, value
            in peaks.items()]))
    except (ValueError, RuntimeError) as exc:
        logger.error("Isolation experiment failed: %s", exc)
        sections.append(("Isolation SEIR model", [f"failed: {exc}"]))

    try:
        spatial = run_spatial_experiment()
        sections.append(("Spatial Brownian model", [
            f"{key}: {value}" for key, value in spatial.items()]))
    except (ValueError, RuntimeError, OSError) as exc:
        logger.error("Spatial experiment failed: %s", exc)
        sections.append(("Spatial Brownian model", [f"failed: {exc}"]))

    try:
        latent = run_evaluation()
        lines = []
        for name, m in latent.items():
            lines.append(f"{name}: peak I = {m['peak_I']:.2f}, "
                         f"total infected = {m['total_infected']:.2f}")
        lines.append("Sensitivity results: output/results/"
                     "sensitivity_analysis.csv")
        sections.append(("Sensitivity and latent period study", lines))
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        logger.error("Evaluation failed: %s", exc)
        sections.append(("Sensitivity and latent period study", [f"failed: {exc}"]))

    write_report(sections)
    logger.info("Workflow finished. Outputs are in the output/ directory.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
