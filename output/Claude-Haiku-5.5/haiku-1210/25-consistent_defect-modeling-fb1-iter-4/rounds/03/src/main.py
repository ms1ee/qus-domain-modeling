"""Main entry point: runs every model, the data pipeline, the spatial simulation,
the evaluation studies and writes the analysis report.

Usage (from the project root):
    python src/main.py
"""

import logging
import os
import sys
import time

import numpy as np

# Make sibling packages importable when run as a script.
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import config  # noqa: E402
from config import (  # noqa: E402
    HUBEI_POPULATION,
    IMAGES_DIR,
    ISOLATION_SEIR_PARAMS,
    LATENT_PERIOD_DAYS,
    PROCESSED_DATA_DIR,
    RAW_CSV_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SEIR_PARAMS,
    SIR_PARAMS,
    SPATIAL_FRAMES_DIR,
    SPATIAL_PARAMS,
    EXCEL_DATA_PATH,
)
from data_management import check_result_consistency, write_model_config, write_text  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_isolation_strategies,
    compare_latent_infectiousness,
    compare_predictions,
    sensitivity_analysis,
    write_isolation_strategy_comparison,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    fit_si,
    fit_seir,
    fit_sir,
    write_parameter_estimation,
)
from reporting import write_analysis_summary  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


# ----------------------------------------------------------------- pipeline steps
def run_si_step(ctx):
    """SI model: simulate and plot (PRD 2.1)."""
    model = SIModel()
    result = model.run_simulation()
    plot_si_result(result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    issues = check_result_consistency(result, model.N, label="SI")
    ctx["si"] = {"result": result, "N": model.N, "issues": issues}


def run_sir_step(ctx):
    """SIR model: validate, simulate, compute R0 and plot (PRD 2.1)."""
    model = SIRModel()
    result = model.run_simulation()
    plot_sir_result(result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    issues = check_result_consistency(result, model.N, label="SIR")
    ctx["sir"] = {
        "result": result,
        "N": model.N,
        "R0": model.basic_reproduction_number(),
        "issues": issues,
    }
    logger.info("SIR basic reproduction number R0 = %.3f", ctx["sir"]["R0"])


def run_seir_step(ctx):
    """SEIR model: simulate, plot and write a summary file (PRD 2.1)."""
    model = SEIRModel()
    result = model.run_simulation()
    plot_seir_result(result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    issues = check_result_consistency(result, model.N, label="SEIR")
    infected = result["I"]
    summary = [
        f"Total population N: {model.N}",
        f"Transmission rate beta: {model.beta}",
        f"Contact rate r: {model.r}",
        f"Incubation-to-infection rate sigma: {model.sigma}",
        f"Recovery rate gamma: {model.gamma}",
        f"Simulation days: {model.days}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious count: {infected.max():.2f} on day {int(np.argmax(infected))}",
        f"Final epidemic size: {model.N - result['S'][-1]:.2f}",
        f"Consistency issues: {len(issues)}",
    ]
    write_text(os.path.join(PROCESSED_DATA_DIR, "seir_summary.txt"), "\n".join(summary) + "\n")
    ctx["seir"] = {"result": result, "N": model.N}


def run_real_data_step(ctx):
    """Real data: load, preprocess, write compartment files and estimate parameters."""
    processor = DataProcessor()
    if not processor.load_raw_data(EXCEL_DATA_PATH):
        logger.error("Real-data analysis skipped: data could not be loaded")
        ctx["fits"] = []
        ctx["observed"] = None
        return

    processor.save_raw_csv(RAW_CSV_PATH)
    compartments = processor.compute_compartments(HUBEI_POPULATION, LATENT_PERIOD_DAYS)
    processor.write_compartment_files(compartments, PROCESSED_DATA_DIR)
    observed = processor.observed_arrays()
    E_obs, I_obs, R_obs = observed["E"], observed["I"], observed["R"]

    fits = [
        fit_si(I_obs, HUBEI_POPULATION),
        fit_sir(I_obs, R_obs, HUBEI_POPULATION),
        fit_seir(E_obs, I_obs, R_obs, HUBEI_POPULATION),
    ]
    notes = [
        f"Data rows: {len(processor.raw_data)}",
        f"Column mapping accuracy: {processor.mapping_accuracy:.2f}",
        f"Assumed population N: {HUBEI_POPULATION}",
        f"Latent period used for E: {LATENT_PERIOD_DAYS} days",
    ]
    notes.extend(f"Column match: {line}" for line in processor.match_log)
    notes.extend(f"Integrity: {line}" for line in processor.integrity_issues)
    write_parameter_estimation(os.path.join(RESULTS_DIR, "parameter_estimation.txt"), fits, notes)

    ctx["fits"] = fits
    ctx["observed"] = observed
    ctx["data_notes"] = notes


def run_isolation_step(ctx):
    """Seven-state isolation SEIR model: baseline vs isolation comparison (PRD 2.3)."""
    isolation = IsolationSEIRModel(dict(ISOLATION_SEIR_PARAMS))
    iso_result = isolation.solve_ode()

    baseline_config = dict(ISOLATION_SEIR_PARAMS)
    baseline_config.update(q=0.0, lambda_val=0.0, deltaH=0.0, alpha=0.0, deltaI=0.0, gammaI=0.0)
    baseline = IsolationSEIRModel(baseline_config)
    base_result = baseline.solve_ode()

    plot_isolation_comparison(base_result, iso_result, os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    issues = check_result_consistency(iso_result, isolation.N, label="isolation SEIR")
    ctx["isolation"] = {
        "baseline": base_result,
        "isolation": iso_result,
        "N": isolation.N,
        "issues": issues,
    }


def run_spatial_step(ctx):
    """Spatial Brownian model: simulate, write frames and time series (PRD 2.4)."""
    model = SpatialBrownianModel()
    history = model.run_simulation(record_frames=True)
    save_spatial_frames(model.frames, SPATIAL_FRAMES_DIR, model.grid_size)
    plot_spatial_timeseries(history, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    ctx["spatial"] = {"history": history, "N": model.num_individuals}
    model.frames = []  # release snapshot memory


def run_evaluation_step(ctx):
    """Sensitivity, prediction accuracy, latent period and isolation strategy studies (PRD 2.5)."""
    rows = sensitivity_analysis()
    write_sensitivity_outputs(
        rows,
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )
    ctx["sensitivity"] = rows

    fits = ctx.get("fits") or []
    observed = ctx.get("observed")
    if fits and observed is not None:
        predictions = {fit.model_name: fit.predicted["I"] for fit in fits if "I" in fit.predicted}
        metrics = compare_predictions(observed["I"], predictions)
        ctx["metrics"] = metrics
        write_model_comparison(
            os.path.join(RESULTS_DIR, "model_comparison.txt"),
            metrics,
            note="Predictions of fitted models against observed infectious counts (I = C - D - recovered).",
        )
    else:
        ctx["metrics"] = []
        write_text(
            os.path.join(RESULTS_DIR, "model_comparison.txt"),
            "Model comparison not available: real data could not be loaded.\n",
        )

    latent_rows = compare_latent_infectiousness()
    write_latent_comparison(os.path.join(RESULTS_DIR, "latent_period_comparison.txt"), latent_rows)
    ctx["latent"] = latent_rows

    strategy_rows = compare_isolation_strategies()
    write_isolation_strategy_comparison(
        os.path.join(RESULTS_DIR, "spatial_isolation_strategies.txt"), strategy_rows
    )
    ctx["strategies"] = strategy_rows


def run_report_step(ctx):
    """Write output/reports/analysis_summary.txt (PRD 2.6)."""
    si = ctx.get("si")
    sir = ctx.get("sir")
    seir = ctx.get("seir")
    isolation = ctx.get("isolation")
    spatial = ctx.get("spatial")

    sections = []
    model_lines = []
    if si:
        model_lines.append(f"SI: final infected {si['result']['I'][-1]:.1f} of {si['N']}")
    if sir:
        model_lines.append(f"SIR: R0 = {sir['R0']:.3f}; peak infected {sir['result']['I'].max():.1f}")
    if seir:
        model_lines.append(
            f"SEIR: R0 = {seir['result']['R0_basic']:.3f}; peak infected {seir['result']['I'].max():.1f}"
        )
    if isolation:
        model_lines.append(
            f"Isolation SEIR: peak infected with isolation {isolation['isolation']['I'].max():.1f}, "
            f"without isolation {isolation['baseline']['I'].max():.1f}"
        )
    sections.append(("Model fit assessment", model_lines))

    sections.append(("Data preprocessing and column matching", ctx.get("data_notes", [])))

    estimate_lines = []
    for fit in ctx.get("fits", []):
        estimate_lines.append(f"{fit.model_name}: RMSE {fit.rmse:.3f} (best method: {fit.best_method})")
        for est in fit.estimates:
            if est.estimation_method == fit.best_method:
                estimate_lines.append(
                    f"  {est.parameter_name} = {est.fitted_value:.6f} +/- {est.error:.6f}"
                )
    sections.append(("Parameter estimation results", estimate_lines))

    metric_lines = [
        f"{m.modelName}: MSE {m.mse:.2f}, MAE {m.mae:.2f}" for m in ctx.get("metrics", [])
    ]
    if metric_lines:
        metric_lines.append(f"Best prediction model: {ctx['metrics'][0].modelName}")
    sections.append(("Prediction accuracy analysis", metric_lines))

    sens_lines = []
    for row in ctx.get("sensitivity", []):
        sens_lines.append(
            f"{row['parameter']} ({row['perturbation_ratio']:+.0%}): "
            f"final size change {row['relative_change_final_size']:+.4f}"
        )
    sections.append(("Sensitivity analysis", sens_lines))

    latent = ctx.get("latent", [])
    strategies = ctx.get("strategies", [])
    conclusion_lines = []
    if len(latent) == 2:
        conclusion_lines.append(
            f"Infectiousness during the latent period raises total infections from "
            f"{latent[0].totalInfected:.0f} to {latent[1].totalInfected:.0f}."
        )
    if strategies:
        best = min(strategies, key=lambda row: row["total_infected"])
        worst = max(strategies, key=lambda row: row["total_infected"])
        conclusion_lines.append(
            f"Spatial isolation: lowest total infections with '{best['strategy']}' "
            f"({best['total_infected']:.0f}); highest with '{worst['strategy']}' "
            f"({worst['total_infected']:.0f})."
        )
    if isolation:
        conclusion_lines.append(
            "Isolation of susceptibles, exposed and infectious individuals reduces the infectious peak."
        )
    sections.append(("Model comparison conclusions", conclusion_lines))

    write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"), sections)


# ------------------------------------------------------------------ orchestration
STEPS = [
    ("SI model", run_si_step),
    ("SIR model", run_sir_step),
    ("SEIR model", run_seir_step),
    ("Real data modelling", run_real_data_step),
    ("Isolation SEIR model", run_isolation_step),
    ("Spatial Brownian model", run_spatial_step),
    ("Model evaluation", run_evaluation_step),
    ("Analysis report", run_report_step),
]


def main():
    """Run all steps. Each step is isolated so one failure does not stop the others."""
    config.configure_logging()
    config.ensure_output_dirs()
    try:
        write_model_config()
    except OSError as exc:
        logger.error("Could not write model configuration: %s", exc)

    ctx = {}
    failures = []
    for name, step in STEPS:
        start = time.perf_counter()
        try:
            step(ctx)
            logger.info("%s finished in %.2f s", name, time.perf_counter() - start)
        except Exception:  # keep running the remaining steps
            logger.exception("Step failed: %s", name)
            failures.append(name)

    if failures:
        logger.error("Completed with failed steps: %s", ", ".join(failures))
        return 1
    logger.info("All steps completed. Outputs are in %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
