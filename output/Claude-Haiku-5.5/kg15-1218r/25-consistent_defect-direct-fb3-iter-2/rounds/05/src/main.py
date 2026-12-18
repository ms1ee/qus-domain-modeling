"""Main entry point: runs all models, the real-data pipeline, the spatial study and the
evaluation, then writes figures, data files, results and the analysis report.

Run from the project root with:  python src/main.py
"""

import logging
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (  # noqa: E402
    CONFIG_DIR,
    DATA_DIR,
    EPIDEMIC_DATA_PATH,
    HUBEI_POPULATION,
    IMAGES_DIR,
    ISOLATION_CONFIG,
    OUTPUT_DATA_DIR,
    REPORTS_DIR,
    RESULTS_DIR,
    SI_CONFIG,
    SIR_CONFIG,
    SEIR_CONFIG,
    SPATIAL_CONFIG,
    SPATIAL_FRAMES_DIR,
    default_parameters,
    ensure_directories,
    save_json,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    check_consistency,
    compare_predictions,
    latent_period_comparison,
    run_sensitivity_analysis,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import fit_seir, fit_sir, write_estimation_report  # noqa: E402
from reporting import write_analysis_summary, write_lines  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_frame,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")
SIR_SENSITIVITY_PERTURBATION = 0.1


def _stage(name, func, *args):
    """Run one pipeline stage; log and swallow errors so the other stages still run."""
    try:
        logger.info("=== %s ===", name)
        return func(*args)
    except Exception:  # noqa: BLE001 - report and continue with the remaining stages
        logger.exception("stage '%s' failed", name)
        return None


def run_basic_models():
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(SI_CONFIG).run_simulation()
    plot_si_model(si_result, os.path.join(IMAGES_DIR, "SI_model_result.png"))

    sir = SIRModel(SIR_CONFIG)
    for message in sir.warnings:
        logger.warning(message)
    sir_result = sir.run_simulation()
    plot_sir_model(sir_result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %.4f", sir.basic_reproduction_number)

    seir = SEIRModel(SEIR_CONFIG)
    seir_result = seir.run_simulation()
    plot_seir_model(seir_result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    write_seir_summary(os.path.join(OUTPUT_DATA_DIR, "seir_summary.txt"), seir_result, seir)
    return {"SI": si_result, "SIR": sir_result, "SIR_R0": sir.basic_reproduction_number,
            "SEIR": seir_result, "SEIR_model": seir}


def write_seir_summary(path, result, model):
    """Summary of the SEIR run written to output/data/seir_summary.txt."""
    peak = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        f"Total population N = {model.N}",
        f"Simulation length = {model.days} days, dt = {model.dt}",
        f"Basic reproduction number R0 = beta*r/gamma = {model.R0_basic:.4f}",
        f"Peak infectious count = {result['I'][peak]:.2f} on day {peak}",
        f"Final recovered count = {result['R'][-1]:.2f}",
        f"Final susceptible count = {result['S'][-1]:.2f}",
    ]
    return write_lines(path, lines)


def run_real_data_pipeline():
    """Load the Hubei data, save raw CSV, compute S/E/I/R and write the txt data files."""
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_DATA_PATH):
        logger.error("real data unavailable at '%s'; data-driven stages are skipped",
                     EPIDEMIC_DATA_PATH)
        return None
    logger.info("column mapping accuracy = %.0f%%", 100 * processor.mapping_accuracy)
    processor.save_raw_csv(os.path.join(DATA_DIR, "raw_data.csv"))
    processor.compute_compartments(HUBEI_POPULATION)
    processor.save_compartments(DATA_DIR)
    processor.save_compartments(OUTPUT_DATA_DIR)
    return processor


def run_parameter_estimation(processor):
    """Fit SIR and SEIR parameters to the real data and write the estimation report."""
    comps = processor.compartments
    sir_fit = fit_sir(comps["I"], comps["R"], HUBEI_POPULATION)
    seir_fit = fit_seir(comps["E"], comps["I"], comps["R"], HUBEI_POPULATION)
    write_estimation_report(sir_fit, seir_fit, os.path.join(RESULTS_DIR, "parameter_estimation.txt"))
    return {"SIR": sir_fit, "SEIR": seir_fit}


def run_data_model_comparison(processor, fits):
    """Compare fitted model predictions with observations and a naive baseline."""
    observed = processor.compartments["I"]
    persistence = np.concatenate([[observed[0]], observed[:-1]])
    predictions = {
        "SIR fit": fits["SIR"]["fitted"]["I"],
        "SEIR fit": fits["SEIR"]["fitted"]["I"],
        "Persistence baseline": persistence,
    }
    df = compare_predictions(observed, predictions)
    write_model_comparison(df, "Hubei active infected cases (I)",
                           os.path.join(RESULTS_DIR, "model_comparison.txt"))
    return df


def _isolation_arrays(model):
    return {
        "time": model.time, "S": model.S, "E": model.E, "I": model.I,
        "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
    }


def run_isolation_study():
    """Seven-state isolation SEIR with and without isolation (q = 0)."""
    with_iso = IsolationSEIRModel(ISOLATION_CONFIG)
    with_iso.solve_ode()
    no_cfg = dict(ISOLATION_CONFIG)
    no_cfg["q"] = 0.0
    without = IsolationSEIRModel(no_cfg)
    without.solve_ode()
    res_with = _isolation_arrays(with_iso)
    res_without = _isolation_arrays(without)
    plot_isolation_comparison(res_with, res_without,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    return {
        "peak_I_with": float(np.max(with_iso.I)),
        "peak_I_without": float(np.max(without.I)),
        "final_R_with": float(with_iso.R[-1]),
        "final_R_without": float(without.R[-1]),
        "max_population_error": max(with_iso.population_error, without.population_error),
        "results": (res_with, res_without),
    }


def run_spatial_study():
    """Spatial Brownian SEIR with isolation strategy and without isolation."""
    model_iso = SpatialBrownianModel(dict(SPATIAL_CONFIG))
    res_iso = model_iso.run_simulation(snapshot_interval=5)
    for snap in model_iso.snapshots:
        day = int(snap["day"])
        plot_spatial_frame(snap, model_iso.grid_size,
                           os.path.join(SPATIAL_FRAMES_DIR, f"frame_{day}.png"))

    no_iso_cfg = dict(SPATIAL_CONFIG)
    no_iso_cfg["v1"] = 0.0
    no_iso_cfg["v2"] = 0.0
    model_none = SpatialBrownianModel(no_iso_cfg)
    res_none = model_none.run_simulation(snapshot_interval=5)

    n_pop = float(model_iso.num_individuals)
    res_iso["_population"] = n_pop
    res_none["_population"] = n_pop
    plot_spatial_timeseries(res_iso, res_none,
                            os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))

    peak_iso = float(np.max(res_iso["I"]))
    peak_none = float(np.max(res_none["I"]))
    ever_iso = n_pop - float(res_iso["S"][-1])
    ever_none = n_pop - float(res_none["S"][-1])
    return {
        "peak_I_isolation": peak_iso,
        "peak_I_no_isolation": peak_none,
        "ever_infected_isolation": ever_iso,
        "ever_infected_no_isolation": ever_none,
        "frames": len(model_iso.snapshots),
        "isolated_final": float(res_iso["isolated"][-1]),
    }


def run_evaluation_studies():
    """Sensitivity analysis and latent-period (incubation infectiousness) comparison."""
    df, indices = run_sensitivity_analysis(dict(SEIR_CONFIG),
                                           perturbation=SIR_SENSITIVITY_PERTURBATION)
    write_sensitivity_outputs(df, indices, SIR_SENSITIVITY_PERTURBATION,
                              os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
                              os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    latent = latent_period_comparison(dict(SEIR_CONFIG), levels=(0.0, 0.5, 1.0))
    write_latent_comparison(latent, os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    return {"sensitivity": indices, "latent": latent}


def check_results(basic, isolation, spatial_ok):
    """Result data consistency checks across the simulation models."""
    issues = []
    if basic:
        issues += check_consistency(basic["SI"], SI_CONFIG["N"], ("S", "I"))
        issues += check_consistency(basic["SIR"], SIR_CONFIG["N"], ("S", "I", "R"))
        issues += check_consistency(basic["SEIR"], SEIR_CONFIG["N"], ("S", "E", "I", "R"))
    if isolation:
        if isolation["max_population_error"] > 1e-3 * ISOLATION_CONFIG["N"]:
            issues.append("isolation model does not conserve population")
    if not spatial_ok:
        issues.append("spatial study did not complete")
    for issue in issues:
        logger.warning("consistency: %s", issue)
    return issues


def build_report(context):
    """Assemble the sections of the analysis summary report."""
    sections = []
    basic = context.get("basic")
    if basic:
        sections.append(("Model fit assessment", [
            f"SIR basic reproduction number R0 = beta/gamma = {basic['SIR_R0']:.4f}",
            f"SEIR peak infectious count = {np.max(basic['SEIR']['I']):.2f}",
            "SI, SIR and SEIR simulations completed; figures saved to output/images.",
        ]))
    fits = context.get("fits")
    if fits:
        lines = []
        for name in ("SIR", "SEIR"):
            fit = fits[name]
            params = ", ".join(f"{k}={v:.4f}" for k, v in fit["parameters"].items())
            lines.append(f"{name}: {params}; R0 = {fit['basic_reproduction_number']:.4f}")
            lines.append(f"  RMSE_I = {fit['errors']['RMSE_I']:.2f}, "
                         f"RMSE_R = {fit['errors']['RMSE_R']:.2f}")
        sections.append(("Parameter estimation results", lines))
    comparison = context.get("comparison")
    if comparison is not None:
        sections.append(("Prediction accuracy analysis", [
            comparison.to_string(index=False, float_format=lambda v: f"{v:.2f}")
        ]))
    evaluation = context.get("evaluation")
    if evaluation:
        ranked = sorted(evaluation["sensitivity"].items(),
                        key=lambda item: abs(item[1]["final_recovered"])
                        if np.isfinite(item[1]["final_recovered"]) else -1.0,
                        reverse=True)
        lines = [f"{name}: final size index = {vals['final_recovered']:.4f}" for name, vals in ranked]
        sections.append(("Sensitivity analysis results", lines))
        sections.append(("Latent period comparison", [
            evaluation["latent"].to_string(index=False, float_format=lambda v: f"{v:.2f}")
        ]))
    isolation = context.get("isolation")
    if isolation:
        sections.append(("Isolation effect", [
            f"Peak infectious: with isolation {isolation['peak_I_with']:.2f}, "
            f"without {isolation['peak_I_without']:.2f}",
            f"Final recovered: with isolation {isolation['final_R_with']:.2f}, "
            f"without {isolation['final_R_without']:.2f}",
        ]))
    spatial = context.get("spatial")
    if spatial:
        sections.append(("Spatial Brownian model with isolation strategies", [
            f"Peak infectious: with isolation {spatial['peak_I_isolation']:.1f}, "
            f"without {spatial['peak_I_no_isolation']:.1f}",
            f"Ever infected: with isolation {spatial['ever_infected_isolation']:.1f}, "
            f"without {spatial['ever_infected_no_isolation']:.1f}",
            f"Animation frames written: {spatial['frames']}",
        ]))
    issues = context.get("issues", [])
    sections.append(("Model comparison conclusions", [
        "Consistency checks: " + ("all passed" if not issues else "; ".join(issues)),
        "Isolation reduces the infectious peak when the isolation rate is sufficient.",
    ]))
    return sections


def main():
    """Run the complete project pipeline."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_directories()
    save_json(default_parameters(), os.path.join(CONFIG_DIR, "model_parameters.json"))

    context = {}
    context["basic"] = _stage("basic SI/SIR/SEIR models", run_basic_models)
    processor = _stage("real data pipeline", run_real_data_pipeline)
    if processor is not None:
        context["fits"] = _stage("parameter estimation", run_parameter_estimation, processor)
        if context["fits"]:
            context["comparison"] = _stage("data model comparison", run_data_model_comparison,
                                           processor, context["fits"])
    context["isolation"] = _stage("isolation SEIR study", run_isolation_study)
    context["spatial"] = _stage("spatial Brownian study", run_spatial_study)
    context["evaluation"] = _stage("evaluation studies", run_evaluation_studies)

    spatial_ok = context["spatial"] is not None
    if context["isolation"] is not None and context["isolation"].get("results"):
        context["isolation"].pop("results")
    issues = check_results(context["basic"], context["isolation"], spatial_ok)
    context["issues"] = issues

    write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"),
                           "Analysis summary: Markov chains and Brownian motion in epidemic models",
                           build_report(context))
    logger.info("pipeline finished; outputs written to the output directory")


if __name__ == "__main__":
    main()
