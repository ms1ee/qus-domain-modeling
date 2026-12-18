"""Main entry point.

Runs the classic SI, SIR and SEIR models, the real-data pipeline and parameter
estimation, the isolation SEIR model, the spatial Brownian-motion model, the
evaluation studies, and writes every output described in PRD section 5.5.

Usage (from the project root):
    python src/main.py [--config path/to/overrides.json] [--skip-spatial]
"""

import argparse
import logging
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analysis_report import write_analysis_summary  # noqa: E402
from config import (  # noqa: E402
    CONFIG_DIR,
    IMAGES_DIR,
    PROCESSED_DIR,
    RAW_CSV_PATH,
    RAW_EXCEL_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    DEFAULT_PARAMS,
    ensure_output_dirs,
    load_config_overrides,
    save_default_configs,
)
from data_processing import DataProcessor  # noqa: E402
from evaluation import (  # noqa: E402
    run_isolation_comparison,
    run_latent_period_comparison,
    run_model_comparison,
    run_sensitivity_analysis,
    run_spatial_strategy_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402,F401
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    ParameterEstimator,
    simulate_model,
    write_estimation_report,
)
from plotting import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_frame,
    plot_spatial_timeseries,
)
from validation import check_result_consistency  # noqa: E402

logger = logging.getLogger("main")

FRAME_INTERVAL_DAYS = 5


def run_stage(name, func, *args, **kwargs):
    """Run one pipeline stage; log and swallow exceptions so later stages still run."""
    logger.info("=== %s ===", name)
    try:
        return func(*args, **kwargs)
    except Exception:  # keep the rest of the pipeline running
        logger.exception("stage '%s' failed", name)
        return None


def _seir_summary_lines(result):
    infected = result["I"]
    peak = int(np.argmax(infected))
    return [
        f"Days simulated: {len(result['time']) - 1}",
        f"Basic reproduction number (beta*r/gamma): {result['R0_basic']:.4f}",
        f"Peak infectious: {infected[peak]:.2f} on day {peak}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final exposed: {result['E'][-1]:.2f}",
        f"Final infectious: {result['I'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]


def run_classic_models():
    """SI, SIR and SEIR simulations with their figures."""
    results = {}
    si_result = SIModel().run_simulation()
    plot_si_model(si_result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    results["SI"] = si_result

    sir_result = SIRModel().run_simulation()
    plot_sir_model(sir_result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    results["SIR"] = sir_result

    seir_result = SEIRModel().run_simulation()
    plot_seir_model(seir_result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    results["SEIR"] = seir_result

    with open(os.path.join(PROCESSED_DIR, "seir_summary.txt"), "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write("\n".join(_seir_summary_lines(seir_result)) + "\n")

    for name, res in results.items():
        issues = check_result_consistency(res, DEFAULT_PARAMS[name]["N"])
        for issue in issues:
            logger.warning("%s consistency: %s", name, issue)
    return results


def run_data_pipeline():
    """Load the Hubei data, derive S, E, I, R and write the standardized files."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_EXCEL_PATH):
        logger.error("real-data pipeline skipped: could not load %s", RAW_EXCEL_PATH)
        return None
    processor.save_raw_csv(RAW_CSV_PATH)
    processor.compute_daily_states()
    for issue in processor.check_integrity():
        logger.warning("data integrity: %s", issue)
    processor.save_processed(PROCESSED_DIR)
    processor.write_match_log(os.path.join(RESULTS_DIR, "column_matching_log.txt"))
    return processor.observations()


def run_parameter_estimation(observations):
    """Fit SI, SIR and SEIR to the observed data and write the estimation report."""
    settings = DEFAULT_PARAMS["ESTIMATION"]
    estimator = ParameterEstimator(settings["algorithm"], settings["max_iterations"])
    N = observations["N"]
    results = [
        estimator.fit_si(observations, N),
        estimator.fit_sir(observations, N),
        estimator.fit_seir(observations, N),
    ]
    write_estimation_report(
        os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
        results,
        estimator.algorithmName,
        f"{RAW_EXCEL_PATH} (derived S, E, I, R)",
    )
    return results


def run_prediction_comparison(observations, estimates):
    """Simulate each fitted model from the observed initial state and compare errors."""
    predictions = {}
    N = observations["N"]
    days = len(observations["I"]) - 1
    initial = {"E0": observations["E"][0], "I0": observations["I"][0], "R0": observations["R"][0]}
    for result in estimates:
        params = {est.parameterName: est.fittedValue for est in result.estimates}
        predictions[result.modelName] = simulate_model(result.modelName, params, initial, N, days)
    return run_model_comparison(
        observations["I"], observations["R"], predictions,
        os.path.join(RESULTS_DIR, "model_comparison.txt"),
    )


def run_isolation_stage():
    """Isolation SEIR model with and without isolation measures."""
    result = run_isolation_comparison()
    plot_isolation_comparison(
        result["baseline"], result["isolated"],
        os.path.join(IMAGES_DIR, "isolation_comparison.png"),
    )
    return result


def run_spatial_stage():
    """Spatial Brownian-motion simulation, frames and time series."""
    model = SpatialBrownianModel({"seed": 2024})
    result = model.run_simulation(record_frames=True)
    plot_spatial_timeseries(result, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))

    frame_index = 0
    for snapshot in result["snapshots"]:
        if snapshot["day"] % FRAME_INTERVAL_DAYS != 0:
            continue
        plot_spatial_frame(
            snapshot, model.grid_size,
            os.path.join(SPATIAL_FRAMES_DIR, f"frame_{frame_index}.png"),
        )
        frame_index += 1
    logger.info("saved %d spatial frames", frame_index)
    return result


def run_evaluation_stage():
    """Sensitivity, latent-period and spatial-strategy studies."""
    sensitivity = run_sensitivity_analysis(
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )
    latent = run_latent_period_comparison(
        os.path.join(RESULTS_DIR, "latent_period_comparison.txt"),
    )
    strategies = run_spatial_strategy_comparison(
        os.path.join(RESULTS_DIR, "spatial_isolation_strategies.csv"),
    )
    return {"sensitivity": sensitivity, "latent": latent, "strategies": strategies}


def build_report(classic, estimates, errors, isolation, spatial, evaluation):
    """Assemble the sections of output/reports/analysis_summary.txt."""
    sections = []

    fit_lines = []
    if classic:
        for name in ("SI", "SIR", "SEIR"):
            res = classic.get(name)
            if res is not None:
                fit_lines.append(
                    f"{name}: final recovered={res['R'][-1] if 'R' in res else float('nan'):.2f}"
                    if "R" in res else
                    f"{name}: final infectious={res['I'][-1]:.2f}"
                )
    if estimates:
        for result in estimates:
            fit_lines.append(f"{result.modelName} fit RMSE on observed data: {result.rmse:.2f}")
    sections.append(("Model fit assessment", fit_lines))

    param_lines = []
    for result in estimates or []:
        for est in result.estimates:
            param_lines.append(
                f"{result.modelName} {est.parameterName} = {est.fittedValue:.6f} (SE {est.error:.6f})"
            )
    sections.append(("Parameter estimation results", param_lines))

    error_lines = []
    for item in errors or []:
        error_lines.append(f"{item.modelName}: MSE={item.mse:.4f}, MAE={item.mae:.4f}")
    if errors:
        best = min(errors, key=lambda item: item.mse)
        error_lines.append(f"Most accurate model by MSE: {best.modelName}")
    sections.append(("Prediction accuracy analysis", error_lines))

    sens_lines = []
    for item in (evaluation or {}).get("sensitivity", []) or []:
        sens_lines.append(
            f"{item['model']} {item['parameter']}: peak index={item['sensitivity_peak']:.4f}, "
            f"final index={item['sensitivity_final']:.4f}"
        )
    sections.append(("Sensitivity analysis results", sens_lines))

    conclusion_lines = []
    if isolation:
        base_peak = float(np.max(isolation["baseline"]["I"]))
        iso_peak = float(np.max(isolation["isolated"]["I"]))
        conclusion_lines.append(
            f"Isolation reduces the peak of infectious individuals from {base_peak:.2f} to {iso_peak:.2f}"
        )
    for row in (evaluation or {}).get("strategies", []) or []:
        conclusion_lines.append(
            f"Spatial strategy {row['strategy']}: mean peak infected={row['mean_peak_infected']:.1f}, "
            f"mean final recovered={row['mean_final_recovered']:.1f}"
        )
    if spatial is not None:
        conclusion_lines.append(
            f"Spatial baseline run: final recovered={spatial['R'][-1]:.0f} of {int(spatial['S'][0] + spatial['I'][0] + spatial['E'][0] + spatial['R'][0])}"
        )
    sections.append(("Model comparison conclusions", conclusion_lines))
    return sections


def main(argv=None):
    parser = argparse.ArgumentParser(description="Infectious disease Markov/Brownian model study")
    parser.add_argument("--config", help="JSON file overriding default model parameters")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the agent-based spatial simulation and its comparisons")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    save_default_configs(os.path.join(CONFIG_DIR, "model_parameters.json"))

    if args.config:
        try:
            load_config_overrides(args.config)
            logger.info("applied configuration overrides from %s", args.config)
        except ValueError as exc:
            logger.error("invalid configuration: %s", exc)
            return 1

    classic = run_stage("classic models (SI, SIR, SEIR)", run_classic_models)
    observations = run_stage("real-data pipeline", run_data_pipeline)
    estimates = None
    errors = None
    if observations is not None:
        estimates = run_stage("parameter estimation", run_parameter_estimation, observations)
        if estimates:
            errors = run_stage("prediction comparison", run_prediction_comparison,
                               observations, estimates)
    isolation = run_stage("isolation SEIR model", run_isolation_stage)
    spatial = None
    evaluation = {}
    if not args.skip_spatial:
        spatial = run_stage("spatial Brownian model", run_spatial_stage)
    evaluation = run_stage("evaluation studies", run_evaluation_stage) or {}

    sections = build_report(classic, estimates, errors, isolation, spatial, evaluation)
    run_stage("analysis report", write_analysis_summary,
              os.path.join(REPORTS_DIR, "analysis_summary.txt"), sections)
    logger.info("pipeline finished; outputs written to %s", os.path.dirname(IMAGES_DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main())
