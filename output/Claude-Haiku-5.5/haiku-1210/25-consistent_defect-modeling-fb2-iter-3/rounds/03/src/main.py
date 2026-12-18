"""Main entry point of the project.

Run with ``python src/main.py`` from the project root. The program:

1. runs the SI, SIR and SEIR models and writes their figures;
2. loads the Hubei COVID-19 workbook, matches its columns, derives S, E, I, R
   and writes the processed data files;
3. fits SIR and SEIR parameters to the real data;
4. evaluates prediction errors, sensitivity and the latent-period effect;
5. runs the isolation SEIR model and the spatial Brownian model;
6. writes the analysis summary report.

Each stage is isolated, so a failure in one stage is logged and the others continue.
"""

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

import config as project  # noqa: E402
from data_processing import DataProcessor, HUBEI_POPULATION  # noqa: E402
from model_evaluation import (  # noqa: E402
    evaluate_predictions,
    latent_period_comparison,
    run_sensitivity_analysis,
    run_spatial_isolation_comparison,
    summarize_sensitivity,
)
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import EpidemicParameterEstimator, write_estimation_report  # noqa: E402
from parameter_validator import ParameterValidator  # noqa: E402
from report_generator import fit_assessment_lines, write_analysis_summary  # noqa: E402
from visualization import (  # noqa: E402
    plot_fit_to_data,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frame,
)

logger = logging.getLogger("main")

MODEL_PARAMETER_TEMPLATE = {
    "_comment": "Optional overrides for model parameters. Keys: SI, SIR, SEIR, ISOLATION, SPATIAL.",
    "SI": {},
    "SIR": {},
    "SEIR": {},
    "ISOLATION": {},
    "SPATIAL": {},
}


def _run_stage(name, func, *args, **kwargs):
    """Run one pipeline stage; log and swallow exceptions so other stages continue."""
    logger.info("=== %s ===", name)
    try:
        return func(*args, **kwargs)
    except Exception:  # noqa: BLE001 - keep the pipeline running and report the failure
        logger.exception("stage '%s' failed", name)
        return None


def _check_consistency(result, population, keys, label):
    """Run result consistency checks and log the outcome."""
    issues = ParameterValidator().check_result_consistency(result, population, keys)
    if issues:
        for issue in issues:
            logger.warning("%s consistency: %s", label, issue)
    else:
        logger.info("%s: result consistency checks passed", label)
    return issues


def _seir_summary_lines(model, result):
    """Text summary of an SEIR run."""
    infectious = result["I"]
    return [
        "SEIR simulation summary",
        "=" * 40,
        f"N = {model.N}",
        f"beta = {model.beta}",
        f"sigma = {model.sigma}",
        f"gamma = {model.gamma}",
        f"contact rate r = {model.r}",
        f"basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"peak infectious = {float(infectious.max()):.2f} on day {int(np.argmax(infectious))}",
        f"final susceptible = {float(result['S'][-1]):.2f}",
        f"final recovered = {float(result['R'][-1]):.2f}",
    ]


def run_classic_models(overrides):
    """Run SI, SIR and SEIR models and save their figures."""
    si = SIModel(overrides.get("SI"))
    si_result = si.run_simulation()
    _check_consistency(si_result, si.N, ["S", "I"], "SI")
    plot_si_result(si_result, os.path.join(project.IMAGES_DIR, "SI_model_result.png"))

    sir = SIRModel(overrides.get("SIR"))
    sir_result = sir.run_simulation()
    _check_consistency(sir_result, sir.N, ["S", "I", "R"], "SIR")
    plot_sir_result(sir_result, os.path.join(project.IMAGES_DIR, "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %s", sir.basic_reproduction_number)

    seir = SEIRModel(overrides.get("SEIR"))
    seir_result = seir.run_simulation()
    _check_consistency(seir_result, seir.N, ["S", "E", "I", "R"], "SEIR")
    plot_seir_result(seir_result, os.path.join(project.IMAGES_DIR, "SEIR_model_result.png"))
    write_lines = project.write_lines
    write_lines(os.path.join(project.DATA_OUTPUT_DIR, "seir_summary.txt"),
                _seir_summary_lines(seir, seir_result))


def run_real_data_pipeline():
    """Load the Hubei workbook and write the processed data files."""
    processor = DataProcessor(population=HUBEI_POPULATION)
    if not processor.load_raw_data(project.EPIDEMIC_DATA_FILE):
        logger.error("real data unavailable; data-driven stages are skipped")
        return None
    logger.info("field mapping accuracy: %.0f%%", 100.0 * processor.mapping_accuracy)
    processor.save_raw_csv(os.path.join(project.DATA_OUTPUT_DIR, "raw_epidemic_data.csv"))
    processor.compute_compartments(incubation_days=5)
    processor.write_processed_files(project.DATA_OUTPUT_DIR)
    return processor


def run_data_estimation_and_evaluation(processor, context):
    """Estimate parameters, evaluate predictions and draw the fit figure."""
    comp = processor.compartments
    observed_i = comp["I"]
    observed_r = comp["R"]
    estimator = EpidemicParameterEstimator(
        population=processor.population,
        observed_infectious=observed_i,
        observed_recovered=observed_r,
        initial_exposed=comp["E"][0],
    )
    results = estimator.fit_all()
    meta = [
        f"data source: {processor.source_path}",
        f"observations: {observed_i.size} days",
        f"population N = {processor.population:.0f}",
        f"column mapping: {len(processor.field_mappings)} of 4 standard fields matched",
    ]
    write_estimation_report(os.path.join(project.RESULTS_DIR, "parameter_estimation.txt"),
                            results, meta)

    days = observed_i.size - 1
    sir_params = estimator.fitted["SIR"]
    sir = SIRModel({
        "N": int(processor.population),
        "beta": sir_params["beta"],
        "gamma": sir_params["gamma"],
        "I0": float(observed_i[0]),
        "R0": float(observed_r[0]),
        "days": days,
        "dt": 1.0,
    })
    sir_result = sir.run_simulation()

    seir_params = estimator.fitted["SEIR"]
    seir = SEIRModel({
        "N": int(processor.population),
        "beta": seir_params["beta"],
        "sigma": seir_params["sigma"],
        "gamma": seir_params["gamma"],
        "r": 1.0,  # fitted beta already includes the contact rate
        "E0": float(comp["E"][0]),
        "I0": float(observed_i[0]),
        "R0": float(observed_r[0]),
        "days": days,
        "dt": 1.0,
    })
    seir_result = seir.run_simulation()

    predictions = {
        "SIR": (sir_result["I"], sir_result["R"]),
        "SEIR": (seir_result["I"], seir_result["R"]),
    }
    metrics = evaluate_predictions(
        observed_i, observed_r, predictions,
        os.path.join(project.RESULTS_DIR, "model_comparison.txt"),
    )
    plot_fit_to_data(observed_i, observed_r, predictions,
                     os.path.join(project.IMAGES_DIR, "model_fit_comparison.png"))

    context["estimates"] = results
    context["fit_lines"] = (fit_assessment_lines("SIR", observed_i, sir_result["I"])
                            + fit_assessment_lines("SEIR", observed_i, seir_result["I"]))
    context["metrics"] = metrics
    return metrics


def run_sensitivity(overrides, context):
    """Run the SEIR sensitivity analysis."""
    frame = run_sensitivity_analysis(
        base_config=overrides.get("SEIR"),
        output_path=os.path.join(project.RESULTS_DIR, "sensitivity_analysis.csv"),
    )
    lines = summarize_sensitivity(
        frame, output_path=os.path.join(project.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )
    context["sensitivity_lines"] = lines
    return frame


def run_latent_period(overrides, context):
    """Compare SEIR runs with and without infectiousness during incubation."""
    comparisons = latent_period_comparison(
        base_config=overrides.get("SEIR"),
        output_path=os.path.join(project.RESULTS_DIR, "latent_period_comparison.txt"),
    )
    context["latent"] = comparisons
    return comparisons


def run_isolation_model(overrides, context):
    """Run the seven-state isolation model with and without isolation measures."""
    params = dict(ISOLATION_DEFAULTS)
    params.update(overrides.get("ISOLATION") or {})
    model = IsolationSEIRModel(params)
    model.solve_ode()

    baseline_params = dict(params)
    baseline_params.update({"q": 0.0, "lambda_val": 0.0})
    baseline = IsolationSEIRModel(baseline_params)
    baseline.solve_ode()

    plot_isolation_comparison(baseline.to_dict(), model.to_dict(),
                              os.path.join(project.IMAGES_DIR, "isolation_comparison.png"))
    baseline_peak = float(baseline.I.max())
    isolated_peak = float(model.I.max())
    reduction = 1.0 - isolated_peak / baseline_peak if baseline_peak > 0 else float("nan")
    context["isolation"] = {
        "baseline_peak": baseline_peak,
        "isolated_peak": isolated_peak,
        "peak_reduction": reduction,
        "baseline_final_removed": float(baseline.R[-1]),
        "isolated_final_removed": float(model.R[-1]),
    }
    return context["isolation"]


def run_spatial_model(overrides, context):
    """Run the spatial Brownian model, save frames and the time series figure."""
    spatial_config = dict(overrides.get("SPATIAL") or {})
    model = SpatialBrownianModel(spatial_config)

    def frame_callback(day, individuals):
        path = os.path.join(project.SPATIAL_FRAMES_DIR, f"frame_{day}.png")
        save_spatial_frame(individuals, day, model.grid_size, path)

    history = model.run_simulation(frame_callback=frame_callback, frame_interval=10)
    plot_spatial_timeseries(history, os.path.join(project.IMAGES_DIR,
                                                  "spatial_brownian_timeseries.png"))
    context["spatial_peak"] = float(history["I"].max())
    context["spatial_final_fraction"] = float(history["R"][-1] / model.num_individuals)

    effect = run_spatial_isolation_comparison(
        base_config=spatial_config,
        output_path=os.path.join(project.RESULTS_DIR, "spatial_isolation_effect.txt"),
    )
    context["spatial_effect"] = effect
    return history


def build_report(context):
    """Assemble and write the analysis summary."""
    sections = []
    sections.append(("1. Model fit assessment",
                     context.get("fit_lines") or ["Real data unavailable; no fit assessment."]))

    estimates = context.get("estimates") or []
    estimate_lines = []
    for item in estimates:
        if item.method.startswith("least_squares"):
            estimate_lines.append(
                f"{item.model} {item.parameterName} = {item.fittedValue:.6g} "
                f"(standard error {item.estimationError:.4g})"
            )
    sections.append(("2. Parameter estimation results",
                     estimate_lines or ["Parameter estimation unavailable."]))

    metrics = context.get("metrics") or {}
    accuracy_lines = []
    for name, values in metrics.items():
        accuracy_lines.append(
            f"{name}: combined MSE = {values['combined'].mse:.2f}, "
            f"combined MAE = {values['combined'].mae:.2f}"
        )
    if metrics:
        best = min(metrics, key=lambda model: metrics[model]["combined"].mse)
        accuracy_lines.append(f"Best model by combined MSE: {best}")
    sections.append(("3. Prediction accuracy analysis",
                     accuracy_lines or ["Prediction metrics unavailable."]))

    sections.append(("4. Sensitivity analysis results",
                     context.get("sensitivity_lines") or ["Sensitivity analysis unavailable."]))

    conclusions = []
    latent = context.get("latent")
    if latent and len(latent) >= 2:
        conclusions.append(
            f"Latent infectiousness raises the peak infectious count from "
            f"{latent[0].peakInfectious:.1f} to {latent[-1].peakInfectious:.1f}."
        )
    isolation = context.get("isolation")
    if isolation:
        conclusions.append(
            f"Isolation measures reduce the peak infectious count by "
            f"{isolation['peak_reduction']:.2%}."
        )
    effect = context.get("spatial_effect")
    if effect:
        conclusions.append(
            f"In the spatial model, isolation reduces the mean peak by "
            f"{effect['peak_inhibition']:.2%}."
        )
    sections.append(("5. Model comparison conclusions",
                     conclusions or ["No conclusions available."]))

    write_analysis_summary(os.path.join(project.REPORTS_DIR, "analysis_summary.txt"), sections)


def main():
    """Execute the complete pipeline."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    project.ensure_directories()
    if not os.path.exists(project.MODEL_PARAMETERS_FILE):
        project.save_json(MODEL_PARAMETER_TEMPLATE, project.MODEL_PARAMETERS_FILE)
    overrides = project.load_model_overrides()

    context = {}
    _run_stage("classic models (SI, SIR, SEIR)", run_classic_models, overrides)

    processor = _run_stage("real data pipeline", run_real_data_pipeline)
    if processor is not None:
        _run_stage("parameter estimation and prediction evaluation",
                   run_data_estimation_and_evaluation, processor, context)

    _run_stage("sensitivity analysis", run_sensitivity, overrides, context)
    _run_stage("latent period comparison", run_latent_period, overrides, context)
    _run_stage("isolation SEIR model", run_isolation_model, overrides, context)
    _run_stage("spatial Brownian model", run_spatial_model, overrides, context)
    _run_stage("analysis report", build_report, context)
    logger.info("pipeline finished; outputs are in %s", project.OUTPUT_DIR)


if __name__ == "__main__":
    main()
