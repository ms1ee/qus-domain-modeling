"""Program entry point.

Runs every model, the real-data pipeline, the parameter estimation, the
evaluation studies and the spatial simulation, then writes all outputs
described in the PRD.  Each stage is isolated: a failing stage is logged and
the remaining stages still run.

Usage (from the project root):
    python src/main.py
"""

from __future__ import annotations

import logging
import sys
import time

import numpy as np

from config import (
    CONFIG_FILE,
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    load_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    compare_predictions,
    run_sensitivity_analysis,
    run_spatial_isolation_comparison,
    summarise_sensitivity,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (
    best_estimate,
    estimate_seir,
    estimate_sir,
    predict_series,
    write_estimation_file,
)
from reporting import (
    write_analysis_summary,
    write_latent_comparison,
    write_model_comparison,
    write_seir_summary,
)
from validation import check_parameters, check_result_consistency, log_issues
from visualization import (
    make_frame_callback,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
)
from model_evaluation import outcome_metrics

logger = logging.getLogger("main")


def setup_logging() -> None:
    """Configure console logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def ensure_output_dirs() -> None:
    """Create the output directory tree."""
    for directory in (IMAGES_DIR, FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def run_stage(name: str, status: dict, func, *args, **kwargs):
    """Execute one pipeline stage, recording success or failure in ``status``."""
    try:
        result = func(*args, **kwargs)
        status[name] = "ok" if result is not None else "skipped"
        return result
    except Exception:  # keep the other stages running; the traceback is logged
        logger.exception("Stage '%s' failed", name)
        status[name] = "failed"
        return None


# ------------------------------------------------------------ stages
def run_si(conf: dict):
    model = SIModel(conf["si"])
    result = model.run_simulation()
    plot_si_result(result, IMAGES_DIR / "SI_model_result.png")
    return {"result": result, "N": model.N}


def run_sir(conf: dict):
    model = SIRModel(conf["sir"])
    result = model.run_simulation()
    plot_sir_result(result, IMAGES_DIR / "SIR_model_result.png")
    return {"result": result, "R0": model.basic_reproduction_number, "N": model.N}


def run_sir_robustness_checks() -> dict:
    """Show that unusual parameters are rejected with ValueError instead of crashing."""
    cases = {
        "zero recovery rate (gamma=0)": {"gamma": 0.0},
        "negative transmission rate (beta=-0.05)": {"beta": -0.05},
    }
    outcomes = {}
    for label, override in cases.items():
        try:
            SIRModel(override).run_simulation()
            outcomes[label] = "accepted"
        except ValueError as exc:
            logger.warning("Rejected %s: %s", label, exc)
            outcomes[label] = f"rejected ({exc})"
    return outcomes


def run_seir(conf: dict):
    model = SEIRModel(conf["seir"])
    result = model.run_simulation()
    plot_seir_result(result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DATA_DIR / "seir_summary.txt", result, model)
    issues = check_result_consistency(result, population=model.N)
    log_issues(logger, issues)
    return {"result": result, "model": model}


def run_data_pipeline(conf: dict):
    pipeline = conf["pipeline"]
    processor = DataProcessor(
        population=pipeline["hubei_population"],
        incubation_days=pipeline["incubation_days"],
    )
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.error("Real-data analysis skipped: %s could not be used", RAW_DATA_FILE)
        return None
    processor.compute_daily_values()
    processor.save_processed_files(PROCESSED_DATA_DIR)
    return processor


def run_estimation(processor: DataProcessor, conf: dict):
    observed = processor.observed_arrays()
    population = conf["pipeline"]["hubei_population"]
    sir_estimates = estimate_sir(observed, population)
    seir_estimates = estimate_seir(observed, population)
    estimates = sir_estimates + seir_estimates
    write_estimation_file(RESULTS_DIR / "parameter_estimation.txt", estimates)
    return {
        "all": estimates,
        "SIR": best_estimate(sir_estimates),
        "SEIR": best_estimate(seir_estimates),
    }


def run_model_comparison(processor: DataProcessor, estimation: dict, population: float):
    observed = processor.observed_arrays()
    obs_i = observed["I"]
    predictions = {}
    notes = []
    for name in ("SIR", "SEIR"):
        best = estimation.get(name)
        if best is None:
            notes.append(f"{name}: no successful fit; not included.")
            continue
        series = predict_series(name, best.parameters, observed, population)
        predictions[name] = np.asarray(series["I"])
    predictions["Persistence baseline"] = np.concatenate([[obs_i[0]], obs_i[:-1]])
    rows = compare_predictions(obs_i, predictions)
    if rows:
        notes.append(f"Best model by MSE: {rows[0]['model_name']}.")
    notes.append("Observed series: active infectious cases I = confirmed - deaths - recovered.")
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", rows, notes)
    return rows


def run_latent_study(conf: dict):
    rows = compare_latent_infectiousness(conf["seir"])
    write_latent_comparison(RESULTS_DIR / "latent_period_comparison.txt", rows)
    return rows


def run_isolation(conf: dict):
    base = conf["isolation_seir"]
    with_iso = IsolationSEIRModel(base)
    with_iso.solve_ode()
    without_iso = IsolationSEIRModel(dict(base, q=0.0))
    without_iso.solve_ode()
    plot_isolation_comparison(with_iso.to_dict(), without_iso.to_dict(),
                              IMAGES_DIR / "isolation_comparison.png")
    log_issues(logger, check_result_consistency(with_iso.to_dict(), population=with_iso.N))
    return {
        "with": outcome_metrics(with_iso.to_dict(), with_iso.N),
        "without": outcome_metrics(without_iso.to_dict(), without_iso.N),
    }


def run_sensitivity(conf: dict):
    pipeline = conf["pipeline"]
    table = run_sensitivity_analysis(
        conf["seir"], pipeline["sensitivity_parameters"], pipeline["sensitivity_perturbations"]
    )
    table.to_csv(RESULTS_DIR / "sensitivity_analysis.csv", index=False)
    from reporting import write_lines
    write_lines(RESULTS_DIR / "sensitivity_analysis_summary.txt", summarise_sensitivity(table))
    return table


def run_spatial(conf: dict):
    spatial_cfg = conf["spatial"]
    callback, frames = make_frame_callback(
        FRAMES_DIR,
        interval=int(conf["pipeline"]["frame_interval"]),
        grid_size=float(spatial_cfg["grid_size"]),
    )
    scenarios = run_spatial_isolation_comparison(spatial_cfg, snapshot_callback=callback)
    plot_spatial_timeseries(scenarios["with_isolation"]["history"],
                            IMAGES_DIR / "spatial_brownian_timeseries.png")
    from reporting import write_lines
    lines = ["Spatial isolation comparison (Brownian SEIR model)", "=" * 49]
    for name, data in scenarios.items():
        m = data["metrics"]
        lines.append(
            f"{name:<20} peak infected {m['peak_infected']:.1f} (day {m['peak_day']}), "
            f"final epidemic size {m['final_size']:.1f}"
        )
    write_lines(RESULTS_DIR / "spatial_isolation_comparison.txt", lines)
    return {"scenarios": scenarios, "frames": frames}


# ------------------------------------------------------------ report
def build_sections(results: dict, status: dict) -> list[tuple[str, list[str]]]:
    """Assemble the analysis summary from the stage results."""
    sections: list[tuple[str, list[str]]] = []

    si = results.get("si")
    sir = results.get("sir")
    seir = results.get("seir")
    fit = []
    if si:
        fit.append(f"SI: final infected {si['result']['I'][-1]:.1f} of N={si['N']:.0f}.")
    if sir:
        fit.append(f"SIR: basic reproduction number R0 = {sir['R0']:.3f}.")
    if seir:
        fit.append(f"SEIR: R0 = {seir['result']['R0_basic']:.3f}, peak infectious "
                   f"{seir['result']['I'].max():.1f}.")
    sections.append(("Model fit assessment", fit or ["Classic models not available."]))

    robust = results.get("robustness") or {}
    sections.append(("Robustness checks (unusual SIR parameters)",
                     [f"{k}: {v}" for k, v in robust.items()]))

    estimation = results.get("estimation")
    est_lines = []
    if estimation:
        for est in estimation["all"]:
            params = ", ".join(f"{k}={v:.5f}" for k, v in est.parameters.items())
            est_lines.append(f"{est.model_name} [{est.method}]: {params}; "
                             f"normalised RMSE {est.normalised_rmse:.4f}")
    sections.append(("Parameter estimation results", est_lines or ["Real-data estimation not available."]))

    rows = results.get("comparison") or []
    pred_lines = [f"{r['model_name']}: MSE {r['mse']:.2f}, MAE {r['mae']:.2f}" for r in rows]
    sections.append(("Prediction accuracy", pred_lines or ["Not available."]))

    sens = results.get("sensitivity")
    sections.append(("Sensitivity analysis", summarise_sensitivity(sens)[3:] if sens is not None else ["Not available."]))

    conclusions = []
    if rows:
        conclusions.append(f"Best prediction accuracy (lowest MSE): {rows[0]['model_name']}.")
    latent = results.get("latent")
    if latent and len(latent) == 2:
        conclusions.append(
            f"Infectiousness during incubation raises the SEIR peak by "
            f"{latent[1]['peak_infected'] - latent[0]['peak_infected']:+.1f} individuals."
        )
    iso = results.get("isolation")
    if iso:
        conclusions.append(
            f"Isolation changes the peak infectious count from {iso['without']['peak_infected']:.1f} "
            f"to {iso['with']['peak_infected']:.1f} and the final size from "
            f"{iso['without']['final_size']:.1f} to {iso['with']['final_size']:.1f}."
        )
    spatial = results.get("spatial")
    if spatial:
        sc = spatial["scenarios"]
        conclusions.append(
            f"Spatial model: peak infected {sc['with_isolation']['metrics']['peak_infected']:.1f} with "
            f"isolation vs {sc['without_isolation']['metrics']['peak_infected']:.1f} without."
        )
    sections.append(("Model comparison conclusions", conclusions or ["Not available."]))

    sections.append(("Stage status", [f"{k}: {v}" for k, v in status.items()]))
    return sections


# ------------------------------------------------------------ main
def main(argv=None) -> int:
    """Run the complete project.  Returns a process exit code."""
    setup_logging()
    started = time.perf_counter()
    conf = load_config(CONFIG_FILE)
    ensure_output_dirs()
    np.random.seed(int(conf["pipeline"]["random_seed"]))
    status: dict = {}
    results: dict = {}

    for key, value in (("si", conf["si"]), ("sir", conf["sir"]), ("seir", conf["seir"])):
        issues = check_parameters(value)
        log_issues(logger, issues)

    results["si"] = run_stage("SI model", status, run_si, conf)
    results["sir"] = run_stage("SIR model", status, run_sir, conf)
    results["robustness"] = run_stage("SIR robustness checks", status, run_sir_robustness_checks)
    results["seir"] = run_stage("SEIR model", status, run_seir, conf)

    processor = run_stage("real-data pipeline", status, run_data_pipeline, conf)
    if processor is not None:
        results["estimation"] = run_stage("parameter estimation", status, run_estimation, processor, conf)
        if results["estimation"] is not None:
            results["comparison"] = run_stage(
                "model comparison", status, run_model_comparison,
                processor, results["estimation"], conf["pipeline"]["hubei_population"],
            )

    results["latent"] = run_stage("latent period comparison", status, run_latent_study, conf)
    results["isolation"] = run_stage("isolation SEIR model", status, run_isolation, conf)
    results["sensitivity"] = run_stage("sensitivity analysis", status, run_sensitivity, conf)
    results["spatial"] = run_stage("spatial Brownian model", status, run_spatial, conf)

    run_stage(
        "analysis summary", status, write_analysis_summary,
        REPORTS_DIR / "analysis_summary.txt",
        "Analysis summary: Markov chain infectious disease models with Brownian motion",
        build_sections(results, status),
    )

    elapsed = time.perf_counter() - started
    logger.info("Finished in %.1f s. Stage status: %s", elapsed, status)
    failed = [name for name, state in status.items() if state == "failed"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
