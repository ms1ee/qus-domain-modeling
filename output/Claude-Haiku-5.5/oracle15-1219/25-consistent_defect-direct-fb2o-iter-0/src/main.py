"""Program entry point.

Runs the classic SI/SIR/SEIR models, the Hubei data pipeline with parameter
estimation, the isolation SEIR model, the spatial Brownian-motion model and the
evaluation/reporting step.
"""

import argparse
import logging
import os
import sys
import traceback

import analysis
import config
import parameter_estimation as pe
import visualization as viz
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

LOGGER = logging.getLogger("epidemic")


def _safe(step_name, func, *args, **kwargs):
    """Run one pipeline step; log failures and return None instead of crashing."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # keep the remaining steps running
        LOGGER.error("Step '%s' failed: %s", step_name, exc)
        LOGGER.debug("%s", traceback.format_exc())
        return None


def _write_text(path, lines):
    """Write a list of lines to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def _model_dict(model):
    """Collect the trajectory attributes of an IsolationSEIRModel."""
    return {
        "time": model.time, "S": model.S, "E": model.E, "I": model.I,
        "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
    }


def run_classic_models(params):
    """Run SI, SIR and SEIR models and save their figures."""
    images = config.IMAGES_DIR

    si_result = SIModel(params["si"]).run_simulation()
    viz.plot_si_result(si_result, os.path.join(images, "SI_model_result.png"))
    LOGGER.info("SI model finished: final infectious = %.2f", si_result["I"][-1])

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    viz.plot_sir_result(sir_result, os.path.join(images, "SIR_model_result.png"),
                        R0=sir_model.basic_reproduction_number)
    LOGGER.info("SIR model finished: R0 = %s", sir_model.basic_reproduction_number)

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    viz.plot_seir_result(seir_result, os.path.join(images, "SEIR_model_result.png"))
    summary = [
        "SEIR MODEL SUMMARY",
        f"N = {seir_model.N}",
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Peak infectious = {seir_result['I'].max():.4f} at day {int(seir_result['I'].argmax())}",
        f"Final recovered = {seir_result['R'][-1]:.4f}",
        f"Final susceptible = {seir_result['S'][-1]:.4f}",
    ]
    _write_text(os.path.join(config.DATA_OUT_DIR, "seir_summary.txt"), summary)
    return {"SIR_R0": sir_model.basic_reproduction_number, "SEIR_R0": seir_result["R0_basic"]}


def run_data_pipeline():
    """Load Hubei data, preprocess, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(config.EPIDEMIC_DATA_FILE):
        LOGGER.error("Hubei data could not be loaded from %s", config.EPIDEMIC_DATA_FILE)
        return None
    LOGGER.info("Column mapping accuracy: %.1f%%", processor.mapping_accuracy)

    processor.save_raw_csv(os.path.join(config.DATA_OUT_DIR, "raw_epidemic_data.csv"))
    _write_text(os.path.join(config.RESULTS_DIR, "column_matching_log.txt"),
                ["COLUMN MATCHING LOG"] + processor.match_log)

    comp = processor.compute_compartments(config.HUBEI_POPULATION, config.LATENT_PERIOD_DAYS)
    for key, filename in (("S", "s.txt"), ("I", "i.txt"), ("R", "r.txt"), ("E", "e.txt")):
        processor.save_series(comp[key], os.path.join(config.DATA_OUT_DIR, filename))

    issues = processor.check_integrity()
    sir_fit = pe.fit_sir(comp["S"], comp["I"], comp["R"])
    seir_fit = pe.fit_seir(comp["S"], comp["E"], comp["I"], comp["R"])
    pe.write_estimation_report(
        os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"),
        sir_fit, seir_fit,
        {
            "rows": len(comp["I"]),
            "mapping": processor.column_mapping,
            "mapping_accuracy": processor.mapping_accuracy,
            "issues": issues,
        },
    )

    comparison = analysis.compare_models(
        comp, sir_fit, seir_fit, os.path.join(config.RESULTS_DIR, "model_comparison.txt")
    )
    predictions = {}
    if "SIR" in comparison:
        predictions["SIR"] = sir_fit["fitted"]["I"]
    if "SEIR" in comparison:
        predictions["SEIR"] = seir_fit["fitted"]["I"]
    viz.plot_data_fit(sir_fit["t"], comp["I"], predictions,
                      os.path.join(config.IMAGES_DIR, "data_fit.png"))
    return {"sir_fit": sir_fit, "seir_fit": seir_fit, "comparison": comparison,
            "compartments": comp}


def run_isolation(params):
    """Compare the seven-state isolation model with and without isolation."""
    iso_cfg = dict(params["isolation"])
    with_iso = IsolationSEIRModel(iso_cfg)
    with_iso.solve_ode()
    without_cfg = dict(iso_cfg, q=0.0, alpha=0.0, lambda_val=0.0)
    without = IsolationSEIRModel(without_cfg)
    without.solve_ode()

    viz.plot_isolation_comparison(_model_dict(without), _model_dict(with_iso),
                                  os.path.join(config.IMAGES_DIR, "isolation_comparison.png"))
    result = {
        "peak_I_without": float(without.I.max()),
        "peak_I_with": float(with_iso.I.max()),
        "final_R_without": float(without.R[-1]),
        "final_R_with": float(with_iso.R[-1]),
        "consistency_error": with_iso.check_consistency(),
    }
    LOGGER.info("Isolation: peak I %.2f -> %.2f",
                result["peak_I_without"], result["peak_I_with"])
    return result


def run_spatial(params, render_frames=True):
    """Run the spatial Brownian-motion model with and without isolation."""
    cfg = dict(params["spatial"])
    model = SpatialBrownianModel(cfg)
    result = model.run_simulation()
    frames = []
    if render_frames:
        frames = viz.save_spatial_frames(model.snapshots, config.SPATIAL_FRAMES_DIR,
                                         cfg["grid_size"])

    baseline = SpatialBrownianModel(dict(cfg, v1=0.0, v2=0.0)).run_simulation()
    viz.plot_spatial_timeseries(
        result, os.path.join(config.IMAGES_DIR, "spatial_brownian_timeseries.png"),
        baseline=baseline,
    )
    summary = {
        "peak_I_isolation": float(result["I"].max()),
        "peak_I_no_isolation": float(baseline["I"].max()),
        "final_R_isolation": float(result["R"][-1]),
        "final_R_no_isolation": float(baseline["R"][-1]),
        "frames": len(frames),
    }
    LOGGER.info("Spatial: peak I %.1f (isolation) vs %.1f (no isolation)",
                summary["peak_I_isolation"], summary["peak_I_no_isolation"])
    return summary


def run_evaluation(data, iso, spatial, classic):
    """Run sensitivity and latent-period analyses and write the summary report."""
    sens_text = analysis.run_sensitivity_analysis(
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )
    latent = analysis.latent_period_comparison(
        os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt")
    )

    if data is not None:
        comp = data["comparison"]
        fit_text = "\n".join([
            f"SIR  : beta={data['sir_fit']['beta']:.6g}, gamma={data['sir_fit']['gamma']:.6g}, "
            f"R0={data['sir_fit']['R0']:.4g}",
            f"SEIR : beta*r={data['seir_fit']['beta_times_r']:.6g}, sigma={data['seir_fit']['sigma']:.6g}, "
            f"gamma={data['seir_fit']['gamma']:.6g}, R0={data['seir_fit']['R0']:.4g}",
            "Model fit: the fitted trajectories were compared with the observed"
            " active cases (see images/data_fit.png).",
        ])
        accuracy_text = comp.get("text", "not available")
        best_text = f"Best model for active cases: {comp.get('best', 'n/a')}"
    else:
        fit_text = "Data pipeline unavailable: parameter estimation not performed."
        accuracy_text = "Data pipeline unavailable."
        best_text = "n/a"

    iso_text = (
        "n/a" if iso is None else
        f"Peak infectious without isolation: {iso['peak_I_without']:.2f}; "
        f"with isolation: {iso['peak_I_with']:.2f}. Isolation is effective when the "
        f"second value is lower."
    )
    spatial_text = (
        "n/a" if spatial is None else
        f"Spatial peak infectious with isolation: {spatial['peak_I_isolation']:.1f}; "
        f"without isolation: {spatial['peak_I_no_isolation']:.1f}."
    )
    classic_text = (
        "n/a" if classic is None else
        f"SIR R0 = {classic['SIR_R0']}; SEIR R0 = {classic['SEIR_R0']:.4f}."
    )
    sections = [
        ("Model fit assessment", fit_text),
        ("Parameter estimation results", fit_text),
        ("Prediction accuracy analysis", accuracy_text),
        ("Sensitivity analysis results", sens_text),
        ("Model comparison conclusions",
         "\n".join([best_text, classic_text, iso_text, spatial_text,
                    latent.get("text", "").strip()])),
    ]
    analysis.write_analysis_summary(
        os.path.join(config.REPORTS_DIR, "analysis_summary.txt"), sections
    )


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--no-frames", action="store_true",
                        help="skip rendering the spatial animation frames")
    parser.add_argument("--log-level", default="INFO", help="logging level (default INFO)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=args.log_level.upper(),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config.ensure_directories()
    params = config.load_parameters()

    classic = _safe("classic models", run_classic_models, params)
    data = _safe("data pipeline", run_data_pipeline)
    iso = _safe("isolation model", run_isolation, params)
    spatial = _safe("spatial model", run_spatial, params, not args.no_frames)
    _safe("evaluation", run_evaluation, data, iso, spatial, classic)

    LOGGER.info("Program finished. Outputs are in %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
